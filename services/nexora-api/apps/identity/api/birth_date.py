from datetime import date

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.control_plane.audit import ControlPlaneAuditEventType, record_control_plane_audit
from apps.identity.models import IdentityBirthDateCorrectionRequest, IdentityProviderAccount, NexoraUser
from apps.control_plane.permissions import CanManageSecurity, control_plane_principal
from apps.dating_social_professional.models import DatingProfile
from apps.dating_social_professional.services import suspend_dating_access_for_user


class BirthDateCorrectionInputSerializer(serializers.Serializer):
    requested_birth_date = serializers.DateField()
    reason = serializers.CharField(min_length=20, max_length=1000, trim_whitespace=True)

    def validate_requested_birth_date(self, value):
        today = timezone.localdate()
        if value >= today:
            raise serializers.ValidationError("Birth date must be in the past.")
        if value < date(today.year - 120, 1, 1):
            raise serializers.ValidationError("Birth date is outside the supported range.")
        return value


class IdentityBirthDateView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        user = request.user
        latest_correction = IdentityBirthDateCorrectionRequest.objects.filter(
            user=user, deleted_at__isnull=True,
        ).order_by("-created_at").first()
        pending = (
            latest_correction
            if latest_correction and latest_correction.status == IdentityBirthDateCorrectionRequest.Status.PENDING
            else None
        )
        correction_summary = {
            "id": str(latest_correction.id),
            "status": latest_correction.status,
            "requested_birth_date": latest_correction.requested_birth_date.isoformat(),
            "created_at": latest_correction.created_at.isoformat(),
            "reviewed_at": latest_correction.reviewed_at.isoformat() if latest_correction.reviewed_at else None,
        } if latest_correction else None
        return Response({
            "birth_date": user.birth_date.isoformat() if user.birth_date else None,
            "source": user.birth_date_source or None,
            "verified": user.birth_date_verified_at is not None,
            "verified_at": user.birth_date_verified_at.isoformat() if user.birth_date_verified_at else None,
            "pending_correction": {
                "id": str(pending.id),
                "requested_birth_date": pending.requested_birth_date.isoformat(),
                "created_at": pending.created_at.isoformat(),
            } if pending else None,
            "latest_correction": correction_summary,
        })

    @transaction.atomic
    def post(self, request):
        user = NexoraUser.objects.select_for_update().get(pk=request.user.pk)
        if not user.birth_date:
            return Response(
                {"detail": "Set the initial birth date during account onboarding before requesting a correction."},
                status=status.HTTP_409_CONFLICT,
            )
        provider_account = IdentityProviderAccount.objects.filter(
            user=user, provider="firebase", deleted_at__isnull=True
        ).first()
        auth_time = (provider_account.claims or {}).get("auth_time") if provider_account else None
        try:
            auth_age = timezone.now().timestamp() - float(auth_time)
        except (TypeError, ValueError):
            auth_age = None
        if auth_age is None or auth_age < -60 or auth_age > 600:
            return Response(
                {"detail": "Recent reauthentication is required before requesting a birth-date correction."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = BirthDateCorrectionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        requested_date = serializer.validated_data["requested_birth_date"]
        if requested_date == user.birth_date:
            return Response({"detail": "The requested birth date is unchanged."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            with transaction.atomic():
                correction = IdentityBirthDateCorrectionRequest.objects.create(
                    user=user,
                    previous_birth_date=user.birth_date,
                    requested_birth_date=requested_date,
                    reason=serializer.validated_data["reason"],
                )
        except IntegrityError:
            if IdentityBirthDateCorrectionRequest.objects.filter(
                user=user, status=IdentityBirthDateCorrectionRequest.Status.PENDING,
                deleted_at__isnull=True,
            ).exists():
                return Response(
                    {"detail": "A birth-date correction request is already pending."},
                    status=status.HTTP_409_CONFLICT,
                )
            raise
        record_control_plane_audit(
            event_type=ControlPlaneAuditEventType.BIRTH_DATE_CORRECTION_SUBMITTED,
            actor=user,
            target=user,
            success=True,
            metadata={"request_id": str(correction.id)},
        )
        return Response({
            "id": str(correction.id),
            "status": correction.status,
            "requested_birth_date": correction.requested_birth_date.isoformat(),
        }, status=status.HTTP_201_CREATED)


class IdentityBirthDateCorrectionReviewView(APIView):
    permission_classes = (CanManageSecurity,)

    def get(self, request):
        requests = IdentityBirthDateCorrectionRequest.objects.filter(
            status=IdentityBirthDateCorrectionRequest.Status.PENDING,
            deleted_at__isnull=True,
        ).select_related("user").order_by("created_at")[:100]
        return Response({"items": [{
            "id": str(item.id),
            "user_id": str(item.user_id),
            "email": item.user.email,
            "current_birth_date": item.previous_birth_date.isoformat() if item.previous_birth_date else None,
            "requested_birth_date": item.requested_birth_date.isoformat(),
            "reason": item.reason,
            "created_at": item.created_at.isoformat(),
        } for item in requests]})

    @method_decorator(csrf_protect)
    @transaction.atomic
    def post(self, request, request_id):
        principal = control_plane_principal(request)
        if principal is None:
            return Response({"detail": "Control-plane authorization is required."}, status=status.HTTP_403_FORBIDDEN)
        try:
            item = IdentityBirthDateCorrectionRequest.objects.select_for_update().select_related("user").get(
                id=request_id, status=IdentityBirthDateCorrectionRequest.Status.PENDING,
                deleted_at__isnull=True,
            )
        except IdentityBirthDateCorrectionRequest.DoesNotExist:
            return Response({"detail": "Pending correction request not found."}, status=status.HTTP_404_NOT_FOUND)

        decision = str(request.data.get("decision", "")).strip().lower()
        note = str(request.data.get("review_note", "")).strip()
        if decision not in {"approve", "reject"}:
            return Response({"detail": "decision must be approve or reject."}, status=status.HTTP_400_BAD_REQUEST)
        if len(note) < 10 or len(note) > 1000:
            return Response({"detail": "review_note must contain 10 to 1000 characters."}, status=status.HTTP_400_BAD_REQUEST)

        if principal.user_id == item.user_id:
            return Response({"detail": "A security reviewer cannot review their own birth-date correction."}, status=status.HTTP_403_FORBIDDEN)

        user = NexoraUser.objects.select_for_update().get(pk=item.user_id)
        if user.birth_date != item.previous_birth_date:
            return Response(
                {"detail": "The account birth date changed after this request was submitted. Review is stale."},
                status=status.HTTP_409_CONFLICT,
            )
        now = timezone.now()
        if decision == "approve":
            user.birth_date = item.requested_birth_date
            user.birth_date_source = NexoraUser.BirthDateSource.REVIEWED_CORRECTION
            user.birth_date_recorded_at = now
            user.save(update_fields=[
                "birth_date", "birth_date_source", "birth_date_recorded_at",
                "birth_date_verified_at", "updated_at",
            ])
            profile = DatingProfile.objects.filter(user=user).first()
            if profile is not None:
                profile.birth_date = item.requested_birth_date
                today = timezone.localdate()
                age = today.year - item.requested_birth_date.year - (
                    (today.month, today.day)
                    < (item.requested_birth_date.month, item.requested_birth_date.day)
                )
                if age < 18:
                    profile.discovery_enabled = False
                profile.save(update_fields=["birth_date", "discovery_enabled", "updated_at"])
                if age < 18:
                    suspend_dating_access_for_user(user=user)
            item.status = IdentityBirthDateCorrectionRequest.Status.APPROVED
        else:
            item.status = IdentityBirthDateCorrectionRequest.Status.REJECTED
        item.reviewer = principal.user
        item.review_note = note
        item.reviewed_at = now
        item.save(update_fields=["status", "reviewer", "review_note", "reviewed_at", "updated_at"])
        record_control_plane_audit(
            event_type=ControlPlaneAuditEventType.BIRTH_DATE_CORRECTION_REVIEWED,
            actor=principal.user,
            target=user,
            success=True,
            metadata={"request_id": str(item.id), "decision": decision, "status": item.status},
        )
        return Response({
            "id": str(item.id),
            "status": item.status,
            "reviewed_at": item.reviewed_at.isoformat(),
        })
