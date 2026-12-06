from datetime import date, timedelta
from uuid import uuid4
import hashlib
import json
import logging

from django.utils import timezone
from django.core import signing
from django.db import transaction
from django.db.models import Count, OuterRef, Prefetch, Q, Subquery

from PIL import Image, UnidentifiedImageError

from rest_framework import serializers, status
from rest_framework.parsers import FormParser, MultiPartParser, JSONParser
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.core.permissions import AuthenticatedNexoraUserPermission
from infrastructure.common.types import ObjectReference
from infrastructure.firebase.registry import FirebaseProviderRegistry
from infrastructure.storage.ports.object_storage import UploadRequest

from apps.identity.models import NexoraUser

from .models import DatingBlock, DatingConversation, DatingConversationPresence, DatingMatch, DatingMessage, DatingNotification, DatingNotificationPreference, DatingProfile, DatingProfileMedia, DatingPushToken, DatingSwipe
from .models.safety import DatingReport
from .conversation_service import DatingConversationService
from .services import DatingSafetyService, DatingSwipeService, _compatibility_score, _distance_km, _is_discovery_eligible, ranked_discovery_for


logger = logging.getLogger(__name__)


class DatingActionThrottle(UserRateThrottle):
    rate = "30/min"


class DatingMessageThrottle(UserRateThrottle):
    rate = "20/min"


class DatingPushThrottle(UserRateThrottle):
    rate = "10/min"


class DatingActiveUserPermission(AuthenticatedNexoraUserPermission):
    message = "An active Nexora account is required."
    adult_message = "Day-Date is available only to people aged 18 or older."

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        if getattr(request.user, "status", None) != NexoraUser.Status.ACTIVE:
            return False
        birth_date = getattr(request.user, "birth_date", None)
        if birth_date:
            today = timezone.localdate()
            age = today.year - birth_date.year - (
                (today.month, today.day) < (birth_date.month, birth_date.day)
            )
            if age < 18:
                if request.method == "GET" and getattr(view, "allow_underage_identity_recovery", False):
                    return True
                self.message = self.adult_message
                return False
        self.message = "An active Nexora account is required."
        return True


class DatingProfileSerializer(serializers.ModelSerializer):
    photo_url = serializers.SerializerMethodField()
    age = serializers.SerializerMethodField()
    preferred_min_age = serializers.IntegerField(min_value=18, max_value=99)
    preferred_max_age = serializers.IntegerField(min_value=18, max_value=99)
    max_distance_km = serializers.IntegerField(min_value=1, max_value=500)

    class Meta:
        model = DatingProfile
        fields = ("id", "display_name", "birth_date", "age", "bio", "photo_url", "relationship_intent", "discovery_enabled", "preferred_min_age", "preferred_max_age", "interests", "education", "occupation", "location_city", "location_country", "max_distance_km", "profile_completion")

    def validate(self, attrs):
        birth_date = attrs.get("birth_date", getattr(self.instance, "birth_date", None))
        existing_birth_date = getattr(self.instance, "birth_date", None)
        if existing_birth_date and "birth_date" in attrs and attrs["birth_date"] != existing_birth_date:
            raise serializers.ValidationError({
                "birth_date": "Birth date cannot be changed from Day-Date. Submit a correction request through the Nexora Identity section of your profile."
            })
        if birth_date:
            today = timezone.localdate()
            age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
            if birth_date > today:
                raise serializers.ValidationError({"birth_date": "Birth date cannot be in the future."})
            if age < 18:
                # Preserve the accurate canonical date, but never make a minor discoverable.
                attrs["discovery_enabled"] = False

        minimum = attrs.get("preferred_min_age", getattr(self.instance, "preferred_min_age", 18))
        maximum = attrs.get("preferred_max_age", getattr(self.instance, "preferred_max_age", 99))
        if minimum < 18 or maximum > 99 or minimum > maximum:
            raise serializers.ValidationError({"preferred_min_age": "Preferred age range must be between 18 and 99, with minimum no greater than maximum."})

        if attrs.get("discovery_enabled", getattr(self.instance, "discovery_enabled", False)):
            profile_data = {
                "birth_date": birth_date,
                "display_name": attrs.get("display_name", getattr(self.instance, "display_name", "")),
                "bio": attrs.get("bio", getattr(self.instance, "bio", "")),
                "relationship_intent": attrs.get("relationship_intent", getattr(self.instance, "relationship_intent", "")),
                "photo_url": attrs.get("photo_url", getattr(self.instance, "photo_url", "")),
            }
            age = None
            if profile_data["birth_date"]:
                age = today.year - profile_data["birth_date"].year - (
                    (today.month, today.day) < (profile_data["birth_date"].month, profile_data["birth_date"].day)
                )
            has_managed_photo = (
                DatingProfileMedia.objects.filter(profile=self.instance, active=True).exists()
                if self.instance and self.instance.pk
                else False
            )
            if (
                age is None or age < 18
                or not profile_data["display_name"].strip()
                or not profile_data["bio"].strip()
                or profile_data["relationship_intent"] not in DatingProfile.RelationshipIntent.values
                or not profile_data["photo_url"].strip() and not has_managed_photo
            ):
                raise serializers.ValidationError({
                    "discovery_enabled": "Complete the adult birth date, display name, bio, relationship intent, and at least one active photo before enabling Discovery."
                })
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        actor = getattr(request, "user", None)
        if actor is None or not getattr(actor, "is_authenticated", False) or actor.id != instance.user_id:
            data["birth_date"] = None
        return data

    def get_photo_url(self, obj):
        active_media = getattr(obj, "_active_media", None)
        if active_media is None:
            primary = DatingProfileMedia.objects.filter(
                profile=obj, active=True
            ).order_by("-is_primary", "sort_order", "created_at").first()
        else:
            ordered = sorted(
                active_media,
                key=lambda media: (not media.is_primary, media.sort_order, media.created_at),
            )
            primary = ordered[0] if ordered else None
        if primary is not None:
            return ProfileMediaView._access_url(primary)
        return obj.photo_url or None

    def get_profile_completion(self, obj):
        active_media = getattr(obj, "_active_media", None)
        has_photo = bool(obj.photo_url.strip()) or (active_media is not None and bool(active_media)) or (active_media is None and DatingProfileMedia.objects.filter(profile=obj, active=True).exists())
        checks = [bool(obj.display_name.strip()), bool(obj.birth_date), bool(obj.bio.strip()), has_photo, bool(obj.relationship_intent), bool(obj.interests), bool(obj.education.strip()), bool(obj.occupation.strip()), bool(obj.location_city.strip())]
        return round(sum(checks) / len(checks) * 100)

    def get_age(self, obj):
        if not obj.birth_date:
            return None
        today = timezone.localdate()
        return today.year - obj.birth_date.year - ((today.month, today.day) < (obj.birth_date.month, obj.birth_date.day))


class DiscoveryView(APIView):
    permission_classes = [DatingActiveUserPermission]

    def get(self, request):
        filters = {key: request.query_params.get(key) for key in ("intent", "education", "occupation", "city", "interest", "max_distance_km") if request.query_params.get(key)}
        try:
            limit = min(50, max(1, int(request.query_params.get("limit", "20"))))
        except (TypeError, ValueError):
            return Response(
                {"detail": "limit must be a valid integer."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if "max_distance_km" in filters:
            try:
                filters["max_distance_km"] = int(filters["max_distance_km"])
                if not 1 <= filters["max_distance_km"] <= 500:
                    raise ValueError("out of range")
            except (TypeError, ValueError):
                return Response(
                    {"detail": "max_distance_km must be an integer between 1 and 500."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        filter_hash = hashlib.sha256(
            json.dumps(filters, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        cursor_token = request.query_params.get("cursor")
        cursor_key = None
        if cursor_token:
            try:
                payload = signing.loads(cursor_token, salt="dating-discovery-v1", max_age=86400)
                if payload.get("filter_hash") != filter_hash:
                    raise signing.BadSignature("filter mismatch")
                cursor_key = (float(payload["score"]), str(payload["updated_at"]), str(payload["id"]))
            except (signing.BadSignature, signing.SignatureExpired, KeyError, TypeError, ValueError):
                return Response({"detail": "cursor is invalid or expired."}, status=status.HTTP_400_BAD_REQUEST)

        ranked = ranked_discovery_for(request.user, **filters)
        if cursor_key:
            from django.utils.dateparse import parse_datetime
            cursor_updated_at = parse_datetime(cursor_key[1])
            if cursor_updated_at is None:
                return Response({"detail": "cursor is invalid or expired."}, status=status.HTTP_400_BAD_REQUEST)
            cursor_sort_key = (-cursor_key[0], -cursor_updated_at.timestamp(), cursor_key[2])
            ranked = [
                pair for pair in ranked
                if (-pair[0], -pair[1].updated_at.timestamp(), str(pair[1].id)) > cursor_sort_key
            ]
        page_ranked = ranked[:limit + 1]
        page = [profile for _, profile in page_ranked[:limit]]
        has_more = len(page_ranked) > limit
        next_cursor = None
        if has_more and page_ranked:
            last_score, last_profile = page_ranked[limit - 1]
            next_cursor = signing.dumps(
                {
                    "v": 1,
                    "score": last_score,
                    "updated_at": last_profile.updated_at.isoformat(),
                    "id": str(last_profile.id),
                    "filter_hash": filter_hash,
                },
                salt="dating-discovery-v1",
            )
        actor_profile = DatingProfile.objects.filter(user=request.user).first()
        serialized = DatingProfileSerializer(page, many=True).data
        items = []
        for profile, item in zip(page, serialized):
            if actor_profile:
                distance = _distance_km(actor_profile, profile)
                actor_interests = {str(value).strip().casefold() for value in (actor_profile.interests or []) if str(value).strip()}
                candidate_interests = {str(value).strip().casefold() for value in (profile.interests or []) if str(value).strip()}
                shared_interests = sorted(
                    {str(value).strip() for value in (profile.interests or []) if str(value).strip() and str(value).strip().casefold() in actor_interests},
                    key=str.casefold,
                )
                item["compatibility_score"] = _compatibility_score(actor_profile, profile, timezone.localdate())
                item["distance_km"] = round(distance, 1) if distance is not None else None
                item["shared_interests"] = shared_interests
            else:
                item["compatibility_score"] = 0
                item["distance_km"] = None
                item["shared_interests"] = []
            items.append(item)
        return Response({"items": items, "next_cursor": next_cursor})


class ProfileDetailView(APIView):
    permission_classes = [DatingActiveUserPermission]

    def get(self, request, profile_id):
        profile = DatingProfile.objects.filter(
            id=profile_id,
            user__status=NexoraUser.Status.ACTIVE,
        ).first()
        if not profile or (profile.user_id != request.user.id and (not profile.discovery_enabled or not _is_discovery_eligible(profile, timezone.localdate()))):
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        if profile.user_id == request.user.id:
            return Response(DatingProfileSerializer(profile).data)
        blocked = DatingBlock.objects.filter(
            Q(blocker=request.user, blocked=profile.user) | Q(blocker=profile.user, blocked=request.user)
        ).exists()
        if blocked:
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(DatingProfileSerializer(profile).data)


class ProfileMediaInputSerializer(serializers.Serializer):
    url = serializers.URLField(max_length=2048, required=False, allow_blank=True)
    media_type = serializers.ChoiceField(choices=["image"], required=False, default="image")
    sort_order = serializers.IntegerField(min_value=0, max_value=20, required=False, default=0)
    is_primary = serializers.BooleanField(required=False, default=False)


class ProfileMediaView(APIView):
    permission_classes = [DatingActiveUserPermission]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    max_upload_size = 10 * 1024 * 1024
    access_ttl = timedelta(hours=1)

    @staticmethod
    def _serialize(item, *, access_url=None):
        return {
            "id": str(item.id),
            "url": access_url or item.url,
            "mediaType": item.media_type,
            "sortOrder": item.sort_order,
            "isPrimary": item.is_primary,
        }

    @classmethod
    def _access_url(cls, item):
        if not item.storage_key:
            return item.url
        reference = ObjectReference(namespace="dating/profile-media", key=item.storage_key)
        access = FirebaseProviderRegistry().storage().create_access_reference(
            reference,
            expires_at=timezone.now() + cls.access_ttl,
        )
        return access.url or item.url

    def get(self, request, profile_id):
        profile = DatingProfile.objects.filter(
            id=profile_id,
            user__status=NexoraUser.Status.ACTIVE,
        ).first()
        if not profile or (profile.user_id != request.user.id and (not profile.discovery_enabled or not _is_discovery_eligible(profile, timezone.localdate()))):
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        if profile.user_id != request.user.id and DatingBlock.objects.filter(
            Q(blocker=request.user, blocked=profile.user) | Q(blocker=profile.user, blocked=request.user)
        ).exists():
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        items = DatingProfileMedia.objects.filter(profile=profile, active=True).order_by("sort_order", "created_at")
        return Response({"items": [self._serialize(item, access_url=self._access_url(item)) for item in items]})

    def post(self, request, profile_id):
        profile = DatingProfile.objects.filter(id=profile_id, user=request.user).first()
        if not profile:
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        upload = request.FILES.get("file")
        if upload is not None:
            allowed_types = {
                "image/jpeg": ("jpg", "JPEG"),
                "image/png": ("png", "PNG"),
                "image/webp": ("webp", "WEBP"),
            }
            expected = allowed_types.get(upload.content_type)
            if not expected:
                return Response({"detail": "Only JPEG, PNG, and WebP images are supported."}, status=status.HTTP_400_BAD_REQUEST)
            if upload.size > self.max_upload_size:
                return Response({"detail": "Image uploads must be 10 MB or smaller."}, status=status.HTTP_400_BAD_REQUEST)
            extension, expected_format = expected
            try:
                upload.seek(0)
                with Image.open(upload) as image:
                    actual_format = image.format
                    width, height = image.size
                    image.verify()
                upload.seek(0)
            except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
                return Response({"detail": "The uploaded file is not a valid image."}, status=status.HTTP_400_BAD_REQUEST)
            if actual_format != expected_format:
                return Response({"detail": "Image content does not match the declared file type."}, status=status.HTTP_400_BAD_REQUEST)
            if width < 1 or height < 1 or width * height > 40_000_000:
                return Response({"detail": "Image dimensions exceed the supported limit."}, status=status.HTTP_400_BAD_REQUEST)
            upload.seek(0)
            media_id = uuid4()
            storage_key = f"{profile.id}/{media_id}.{extension}"
            reference = ObjectReference(namespace="dating/profile-media", key=storage_key)
            with transaction.atomic():
                locked_profile = DatingProfile.objects.select_for_update().get(pk=profile.pk)
                active_media = DatingProfileMedia.objects.filter(profile=locked_profile, active=True)
                if active_media.count() >= 6:
                    return Response({"detail": "A profile can have at most 6 media items."}, status=status.HTTP_400_BAD_REQUEST)
                sort_order = active_media.count()
                is_primary = not active_media.exists()
                FirebaseProviderRegistry().storage().upload(
                    UploadRequest(
                        reference=reference,
                        content=upload.file,
                        content_type=upload.content_type,
                        metadata={"profile_id": str(profile.id), "media_id": str(media_id), "media_type": "image"},
                    )
                )
                try:
                    item = DatingProfileMedia.objects.create(
                        id=media_id,
                        profile=locked_profile,
                        url="",
                        storage_key=storage_key,
                        media_type="image",
                        sort_order=sort_order,
                        is_primary=is_primary,
                    )
                except Exception:
                    try:
                        FirebaseProviderRegistry().storage().delete(reference)
                    except Exception:
                        logger.warning("Failed to clean up dating profile media object after DB failure: %s", storage_key, exc_info=True)
                    raise
        else:
            serializer = ProfileMediaInputSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            if not serializer.validated_data["url"]:
                return Response({"detail": "url or file is required."}, status=status.HTTP_400_BAD_REQUEST)
            with transaction.atomic():
                locked_profile = DatingProfile.objects.select_for_update().get(pk=profile.pk)
                active_media = DatingProfileMedia.objects.filter(profile=locked_profile, active=True)
                if active_media.count() >= 6:
                    return Response({"detail": "A profile can have at most 6 media items."}, status=status.HTTP_400_BAD_REQUEST)
                item = DatingProfileMedia.objects.create(
                    profile=locked_profile,
                    url=serializer.validated_data["url"],
                    media_type=serializer.validated_data["media_type"],
                    sort_order=active_media.count(),
                    is_primary=(not active_media.exists()) or serializer.validated_data["is_primary"],
                )

        if item.is_primary:
            DatingProfileMedia.objects.filter(profile=profile).exclude(id=item.id).update(is_primary=False)
            profile.photo_url = item.url
            if item.storage_key:
                profile.photo_url = ""
            profile.save(update_fields=["photo_url", "updated_at"])
        return Response(self._serialize(item, access_url=self._access_url(item)), status=status.HTTP_201_CREATED)

    def patch(self, request, profile_id):
        profile = DatingProfile.objects.filter(id=profile_id, user=request.user).first()
        if not profile:
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        media_id = request.data.get("media_id")
        with transaction.atomic():
            locked_profile = DatingProfile.objects.select_for_update().get(pk=profile.pk)
            item = DatingProfileMedia.objects.select_for_update().filter(
                id=media_id, profile=locked_profile, active=True
            ).first()
            if not item:
                return Response({"detail": "Media not found."}, status=status.HTTP_404_NOT_FOUND)
            sort_order = request.data.get("sort_order")
            if sort_order is not None:
                try:
                    sort_order = int(sort_order)
                except (TypeError, ValueError):
                    return Response({"detail": "sort_order must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
                ordered = list(
                    DatingProfileMedia.objects.filter(profile=locked_profile, active=True)
                    .order_by("sort_order", "created_at")
                )
                target_index = max(0, min(sort_order, len(ordered) - 1))
                ordered.remove(item)
                ordered.insert(target_index, item)
                now = timezone.now()
                for index, media in enumerate(ordered):
                    if media.sort_order != index:
                        media.sort_order = index
                        media.updated_at = now
                        media.save(update_fields=["sort_order", "updated_at"])
            replacement = None
            if "is_primary" in request.data:
                requested_primary = serializers.BooleanField().run_validation(request.data["is_primary"])
                if requested_primary:
                    item.is_primary = True
                elif item.is_primary:
                    replacement = DatingProfileMedia.objects.select_for_update().filter(
                        profile=locked_profile, active=True
                    ).exclude(id=item.id).order_by("sort_order", "created_at").first()
                    # Keep exactly one primary item whenever the gallery is non-empty.
                    item.is_primary = replacement is None
                    if replacement:
                        replacement.is_primary = True
                        replacement.save(update_fields=["is_primary", "updated_at"])
            item.save(update_fields=["is_primary", "updated_at"])
            if item.is_primary:
                DatingProfileMedia.objects.filter(profile=locked_profile, active=True).exclude(id=item.id).update(is_primary=False)
                primary = item
            else:
                primary = DatingProfileMedia.objects.filter(
                    profile=locked_profile, active=True, is_primary=True
                ).order_by("sort_order", "created_at").first()
                if not primary:
                    primary = DatingProfileMedia.objects.select_for_update().filter(
                        profile=locked_profile, active=True
                    ).order_by("sort_order", "created_at").first()
                    if primary:
                        primary.is_primary = True
                        primary.save(update_fields=["is_primary", "updated_at"])
            locked_profile.photo_url = primary.url if primary and not primary.storage_key else ""
            locked_profile.save(update_fields=["photo_url", "updated_at"])
        return Response(self._serialize(item, access_url=self._access_url(item)))

    def delete(self, request, profile_id):
        profile = DatingProfile.objects.filter(id=profile_id, user=request.user).first()
        media_id = request.query_params.get("media_id")
        if not profile:
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        with transaction.atomic():
            locked_profile = DatingProfile.objects.select_for_update().get(pk=profile.pk)
            item = DatingProfileMedia.objects.select_for_update().filter(
                id=media_id, profile=locked_profile, active=True
            ).first()
            if not item:
                return Response({"detail": "Media not found."}, status=status.HTTP_404_NOT_FOUND)
            was_primary = item.is_primary
            storage_key = item.storage_key
            item.active = False
            item.is_primary = False
            item.save(update_fields=["active", "is_primary", "updated_at"])
            remaining = list(DatingProfileMedia.objects.select_for_update().filter(
                profile=locked_profile, active=True
            ).order_by("sort_order", "created_at"))
            for index, media in enumerate(remaining):
                if media.sort_order != index:
                    media.sort_order = index
                    media.save(update_fields=["sort_order", "updated_at"])
            primary = remaining[0] if was_primary and remaining else next((media for media in remaining if media.is_primary), None)
            if not primary and remaining:
                primary = remaining[0]
                primary.is_primary = True
                primary.save(update_fields=["is_primary", "updated_at"])
            # If the deleted item was primary, the first remaining item is promoted.
            if primary:
                DatingProfileMedia.objects.filter(
                    profile=locked_profile, active=True
                ).exclude(id=primary.id).update(is_primary=False)
            locked_profile.photo_url = primary.url if primary and not primary.storage_key else ""
            locked_profile.save(update_fields=["photo_url", "updated_at"])
        if storage_key:
            try:
                FirebaseProviderRegistry().storage().delete(
                    ObjectReference(namespace="dating/profile-media", key=storage_key)
                )
            except Exception:
                logger.warning("Failed to delete dating profile media object: %s", storage_key, exc_info=True)
        return Response({"status": "deleted"})



class MeProfileView(APIView):
    permission_classes = [DatingActiveUserPermission]
    allow_underage_identity_recovery = True

    def get(self, request):
        canonical_birth_date = getattr(request.user, "birth_date", None)
        today = timezone.localdate()
        is_minor = False
        if canonical_birth_date:
            age = today.year - canonical_birth_date.year - (
                (today.month, today.day) < (canonical_birth_date.month, canonical_birth_date.day)
            )
            is_minor = age < 18
        profile, _ = DatingProfile.objects.get_or_create(
            user=request.user,
            defaults={
                "display_name": getattr(request.user, "display_name", "") or "Nexora User",
                "birth_date": canonical_birth_date,
                "discovery_enabled": bool(canonical_birth_date) and not is_minor,
            },
        )
        update_fields = []
        if canonical_birth_date and profile.birth_date != canonical_birth_date:
            profile.birth_date = canonical_birth_date
            update_fields.append("birth_date")
        if (is_minor or not canonical_birth_date) and profile.discovery_enabled:
            profile.discovery_enabled = False
            update_fields.append("discovery_enabled")
        if update_fields:
            profile.save(update_fields=[*update_fields, "updated_at"])
        return Response(DatingProfileSerializer(profile, context={"request": request}).data)

    @transaction.atomic
    def patch(self, request):
        identity_user = NexoraUser.objects.select_for_update().get(pk=request.user.pk)
        profile, _ = DatingProfile.objects.get_or_create(
            user=identity_user,
            defaults={"display_name": getattr(identity_user, "display_name", "") or "Nexora User"},
        )
        serializer = DatingProfileSerializer(profile, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        submitted_birth_date = serializer.validated_data.get("birth_date")
        if submitted_birth_date:
            if identity_user.birth_date and identity_user.birth_date != submitted_birth_date:
                return Response(
                    {"birth_date": "Birth date is managed by Nexora Identity and cannot be changed in Day-Date."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if identity_user.birth_date is None:
                identity_user.birth_date = submitted_birth_date
                identity_user.birth_date_source = NexoraUser.BirthDateSource.SELF_DECLARED
                identity_user.birth_date_recorded_at = timezone.now()
                identity_user.save(update_fields=[
                    "birth_date", "birth_date_source", "birth_date_recorded_at", "updated_at",
                ])
        return Response(DatingProfileSerializer(serializer.save(), context={"request": request}).data)


class SwipeInputSerializer(serializers.Serializer):
    target_profile_id = serializers.UUIDField()
    action = serializers.ChoiceField(choices=DatingSwipe.Action.values)


class SwipeView(APIView):
    permission_classes = [DatingActiveUserPermission]
    throttle_classes = [DatingActionThrottle]

    def post(self, request):
        serializer = SwipeInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            target = DatingProfile.objects.get(
                id=serializer.validated_data["target_profile_id"],
                discovery_enabled=True,
                user__status=NexoraUser.Status.ACTIVE,
            )
            if not _is_discovery_eligible(target, timezone.localdate()):
                raise DatingProfile.DoesNotExist
            swipe, match = DatingSwipeService.record(actor=request.user, target_profile=target, action=serializer.validated_data["action"])
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except DatingProfile.DoesNotExist:
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"status": "accepted", "swipe_id": str(swipe.id), "matched": match is not None, "match_id": str(match.id) if match else None}, status=status.HTTP_201_CREATED)


class MatchesView(APIView):
    permission_classes = [DatingActiveUserPermission]

    def get(self, request):
        matches = DatingMatch.objects.filter(
            active=True,
            user_a__status=NexoraUser.Status.ACTIVE,
            user_b__status=NexoraUser.Status.ACTIVE,
        ).filter(Q(user_a=request.user) | Q(user_b=request.user)).select_related("user_a", "user_b").order_by("-matched_at")
        blocked_pairs = DatingBlock.objects.filter(
            Q(blocker=request.user) | Q(blocked=request.user)
        ).values_list("blocker_id", "blocked_id")
        blocked_ids = {user_id for pair in blocked_pairs for user_id in pair} - {request.user.id}
        if blocked_ids:
            matches = matches.exclude(
                Q(user_a=request.user, user_b_id__in=blocked_ids)
                | Q(user_b=request.user, user_a_id__in=blocked_ids)
            )
        counterpart_ids = [
            m.user_b_id if m.user_a_id == request.user.id else m.user_a_id
            for m in matches
        ]
        active_media = Prefetch(
            "media",
            queryset=DatingProfileMedia.objects.filter(active=True).order_by("sort_order", "created_at"),
            to_attr="_active_media",
        )
        profiles = {
            p.user_id: p
            for p in DatingProfile.objects.filter(user_id__in=counterpart_ids).prefetch_related(active_media)
        }
        match_ids = [m.id for m in matches]
        latest_message = DatingMessage.objects.filter(
            conversation=OuterRef("pk"),
        ).order_by("-created_at").values("id")[:1]
        conversations = {
            conversation.match_id: conversation
            for conversation in DatingConversation.objects.filter(
                match_id__in=match_ids,
                active=True,
            ).annotate(
                unread_count=Count(
                    "messages",
                    filter=~Q(messages__sender_id=request.user.id) & Q(messages__read_at__isnull=True),
                ),
                latest_message_id=Subquery(latest_message),
            )
        }
        message_ids = {
            conversation.latest_message_id
            for conversation in conversations.values()
            if conversation.latest_message_id
        }
        last_messages = {
            message.id: message
            for message in DatingMessage.objects.filter(id__in=message_ids)
        }
        items = []
        for match in matches:
            counterpart_id = match.user_b_id if match.user_a_id == request.user.id else match.user_a_id
            profile = profiles.get(counterpart_id)
            conversation = conversations.get(match.id)
            last_message = last_messages.get(conversation.latest_message_id) if conversation and conversation.latest_message_id else None
            items.append({
                "id": str(match.id),
                "userA": str(match.user_a_id),
                "userB": str(match.user_b_id),
                "matchedAt": match.matched_at.isoformat(),
                "counterpart": DatingProfileSerializer(profile).data if profile else None,
                "conversationId": str(conversation.id) if conversation else None,
                "lastMessage": {
                    "body": last_message.body,
                    "createdAt": last_message.created_at.isoformat(),
                    "senderId": str(last_message.sender_id),
                } if last_message else None,
                "unreadCount": conversation.unread_count if conversation else 0,
            })
        return Response({"items": items})

class BlockInputSerializer(serializers.Serializer):
    target_user_id = serializers.UUIDField()


class BlockView(APIView):
    permission_classes = [DatingActiveUserPermission]

    def get(self, request):
        blocks = DatingBlock.objects.filter(blocker=request.user).select_related("blocked").order_by("-created_at")
        profile_by_user = {
            profile.user_id: profile
            for profile in DatingProfile.objects.filter(user_id__in=[item.blocked_id for item in blocks])
        }
        return Response({
            "items": [
                {
                    "user_id": str(item.blocked_id),
                    "display_name": profile_by_user[item.blocked_id].display_name if item.blocked_id in profile_by_user else item.blocked.display_name,
                    "photo_url": profile_by_user[item.blocked_id].photo_url if item.blocked_id in profile_by_user else "",
                    "blocked_at": item.created_at.isoformat(),
                }
                for item in blocks
            ]
        })

    def delete(self, request):
        serializer = BlockInputSerializer(data={"target_user_id": request.query_params.get("target_user_id")})
        serializer.is_valid(raise_exception=True)
        try:
            DatingSafetyService.unblock(actor=request.user, target_id=serializer.validated_data["target_user_id"])
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"status": "unblocked"})

    def post(self, request):
        serializer = BlockInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target = NexoraUser.objects.filter(
            id=serializer.validated_data["target_user_id"],
            status=NexoraUser.Status.ACTIVE,
        ).first()
        if not target:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            DatingSafetyService.block(actor=request.user, target=target)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"status": "blocked"})


class ReportInputSerializer(serializers.Serializer):
    target_user_id = serializers.UUIDField()
    reason = serializers.ChoiceField(choices=DatingReport.Reason.choices)
    details = serializers.CharField(max_length=2000, required=False, allow_blank=True)


class ReportView(APIView):
    permission_classes = [DatingActiveUserPermission]

    def post(self, request):
        serializer = ReportInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target = NexoraUser.objects.filter(
            id=serializer.validated_data["target_user_id"],
            status=NexoraUser.Status.ACTIVE,
        ).first()
        if not target:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            report = DatingSafetyService.report(actor=request.user, target=target, reason=serializer.validated_data["reason"], details=serializer.validated_data.get("details", ""))
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"status": "reported", "report_id": str(report.id)}, status=status.HTTP_201_CREATED)


class MatchLifecycleView(APIView):
    permission_classes = [DatingActiveUserPermission]

    def post(self, request, match_id):
        try:
            DatingSafetyService.unmatch(actor=request.user, match_id=match_id)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        return Response({"status": "unmatched"})


class ConversationInputSerializer(serializers.Serializer):
    match_id = serializers.UUIDField()


class ConversationView(APIView):
    permission_classes = [DatingActiveUserPermission]

    def get(self, request):
        # Keep inbox membership server-authoritative: only active, visible matches
        # with an active conversation are returned. Reuse the same block,
        # account-status, counterpart, preview, and unread rules as MatchesView.
        response = MatchesView().get(request)
        if response.status_code != status.HTTP_200_OK:
            return response
        items = response.data.get("items", [])
        return Response({"items": [item for item in items if item.get("conversationId")]})

    def post(self, request):
        serializer = ConversationInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            conversation = DatingConversationService.get_or_create_for_user(actor=request.user, match_id=serializer.validated_data["match_id"])
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"id": str(conversation.id), "matchId": str(conversation.match_id), "active": conversation.active}, status=status.HTTP_201_CREATED)


class ConversationDetailView(APIView):
    permission_classes = [DatingActiveUserPermission]

    def get(self, request, conversation_id):
        conversation = DatingConversation.objects.select_related("match", "match__user_a", "match__user_b").filter(
            id=conversation_id,
            active=True,
            match__active=True,
            match__user_a__status=NexoraUser.Status.ACTIVE,
            match__user_b__status=NexoraUser.Status.ACTIVE,
        ).first()
        if not conversation or request.user.id not in {conversation.match.user_a_id, conversation.match.user_b_id}:
            return Response({"detail": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)
        counterpart = conversation.match.user_b if conversation.match.user_a_id == request.user.id else conversation.match.user_a
        if DatingBlock.objects.filter(
            Q(blocker=request.user, blocked=counterpart) | Q(blocker=counterpart, blocked=request.user)
        ).exists():
            return Response({"detail": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)
        profile = DatingProfile.objects.filter(user=counterpart).first()
        return Response({"id": str(conversation.id), "matchId": str(conversation.match_id), "active": conversation.active, "counterpartUserId": str(counterpart.id), "counterpart": DatingProfileSerializer(profile).data if profile else None})


class MessageInputSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=4000, trim_whitespace=True)
    client_message_id = serializers.UUIDField(required=False)


class ConversationMessagesView(APIView):
    permission_classes = [DatingActiveUserPermission]
    throttle_classes = [DatingMessageThrottle]

    def get(self, request, conversation_id):
        conversation = DatingConversation.objects.select_related("match").filter(
            id=conversation_id,
            active=True,
            match__active=True,
            match__user_a__status=NexoraUser.Status.ACTIVE,
            match__user_b__status=NexoraUser.Status.ACTIVE,
        ).first()
        if not conversation or request.user.id not in {conversation.match.user_a_id, conversation.match.user_b_id}:
            return Response({"detail": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)
        counterpart_id = conversation.match.user_b_id if conversation.match.user_a_id == request.user.id else conversation.match.user_a_id
        if DatingBlock.objects.filter(
            Q(blocker_id=request.user.id, blocked_id=counterpart_id) | Q(blocker_id=counterpart_id, blocked_id=request.user.id)
        ).exists():
            return Response({"detail": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            limit = min(100, max(1, int(request.query_params.get("limit", "50"))))
        except (TypeError, ValueError):
            return Response({"detail": "limit must be a valid integer."}, status=status.HTTP_400_BAD_REQUEST)
        before = request.query_params.get("before")
        queryset = DatingMessage.objects.filter(conversation=conversation)
        if before:
            try:
                before_message = DatingMessage.objects.get(id=before, conversation=conversation)
            except (DatingMessage.DoesNotExist, ValueError, TypeError):
                return Response({"detail": "before must reference a valid message in this conversation."}, status=status.HTTP_400_BAD_REQUEST)
            # Stable compound cursor: equal timestamps cannot be skipped.
            queryset = queryset.filter(
                Q(created_at__lt=before_message.created_at)
                | Q(created_at=before_message.created_at, id__lt=before_message.id)
            )
        messages = list(queryset.order_by("-created_at", "-id")[:limit])
        messages.reverse()
        next_before = str(messages[0].id) if len(messages) == limit else None
        return Response({"items": [{"id": str(m.id), "senderId": str(m.sender_id), "body": m.body, "createdAt": m.created_at.isoformat(), "readAt": m.read_at.isoformat() if m.read_at else None} for m in messages], "next_before": next_before})

    def post(self, request, conversation_id):
        serializer = MessageInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            message = DatingConversationService.send(
                actor=request.user,
                conversation_id=conversation_id,
                body=serializer.validated_data["body"],
                client_message_id=serializer.validated_data.get("client_message_id"),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"id": str(message.id), "senderId": str(message.sender_id), "body": message.body, "createdAt": message.created_at.isoformat(), "readAt": message.read_at.isoformat() if message.read_at else None, "clientMessageId": str(message.client_message_id) if message.client_message_id else None}, status=status.HTTP_201_CREATED)


class ConversationReadView(APIView):
    permission_classes = [DatingActiveUserPermission]

    def post(self, request, conversation_id):
        try:
            updated = DatingConversationService.mark_read(actor=request.user, conversation_id=conversation_id)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"status": "read", "updated": updated})


class ConversationBlockView(APIView):
    permission_classes = [DatingActiveUserPermission]

    def post(self, request, conversation_id):
        conversation = DatingConversation.objects.select_related("match").filter(id=conversation_id, active=True).first()
        if not conversation or request.user.id not in {conversation.match.user_a_id, conversation.match.user_b_id}:
            return Response({"detail": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)
        if conversation.match.user_a.status != NexoraUser.Status.ACTIVE or conversation.match.user_b.status != NexoraUser.Status.ACTIVE:
            return Response({"detail": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)
        target_id = conversation.match.user_b_id if conversation.match.user_a_id == request.user.id else conversation.match.user_a_id
        try:
            DatingSafetyService.block(actor=request.user, target=NexoraUser.objects.get(id=target_id, status=NexoraUser.Status.ACTIVE))
        except (ValueError, NexoraUser.DoesNotExist) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"status": "blocked"})


class ConversationReportView(APIView):
    permission_classes = [DatingActiveUserPermission]

    def post(self, request, conversation_id):
        conversation = DatingConversation.objects.select_related("match").filter(id=conversation_id, active=True, match__active=True).first()
        if not conversation or request.user.id not in {conversation.match.user_a_id, conversation.match.user_b_id}:
            return Response({"detail": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)
        if conversation.match.user_a.status != NexoraUser.Status.ACTIVE or conversation.match.user_b.status != NexoraUser.Status.ACTIVE:
            return Response({"detail": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)
        target_id = conversation.match.user_b_id if conversation.match.user_a_id == request.user.id else conversation.match.user_a_id
        report_serializer = ReportInputSerializer(data={
            "target_user_id": target_id,
            "reason": request.data.get("reason", "other"),
            "details": request.data.get("details", ""),
        })
        report_serializer.is_valid(raise_exception=True)
        try:
            report = DatingSafetyService.report(
                actor=request.user,
                target=NexoraUser.objects.get(id=target_id, status=NexoraUser.Status.ACTIVE),
                reason=report_serializer.validated_data["reason"],
                details=report_serializer.validated_data.get("details", ""),
            )
        except (ValueError, NexoraUser.DoesNotExist) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"status": "reported", "report_id": str(report.id)}, status=status.HTTP_201_CREATED)


class NotificationView(APIView):
    permission_classes = [DatingActiveUserPermission]

    def get(self, request):
        items = DatingNotification.objects.filter(recipient=request.user).order_by("-created_at")[:50]
        unread = DatingNotification.objects.filter(recipient=request.user, read_at__isnull=True).count()
        return Response({"items": [{"id": str(n.id), "type": n.type, "title": n.title, "body": n.body, "data": n.data, "createdAt": n.created_at.isoformat(), "readAt": n.read_at.isoformat() if n.read_at else None} for n in items], "unreadCount": unread})

    def post(self, request):
        notification_id = request.data.get("notification_id")
        if notification_id:
            serializer = serializers.UUIDField()
            try:
                notification_id = serializer.run_validation(notification_id)
            except serializers.ValidationError:
                return Response({"detail": "notification_id must be a valid UUID."}, status=status.HTTP_400_BAD_REQUEST)
            notification = DatingNotification.objects.filter(
                id=notification_id, recipient=request.user
            ).first()
            if not notification:
                return Response({"detail": "Notification not found."}, status=status.HTTP_404_NOT_FOUND)
            if notification.read_at is None:
                notification.read_at = timezone.now()
                notification.save(update_fields=["read_at", "updated_at"])
            return Response({"status": "read", "id": str(notification.id)})

        updated = DatingNotification.objects.filter(
            recipient=request.user, read_at__isnull=True
        ).update(read_at=timezone.now())
        return Response({"status": "read", "updated": updated})


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = DatingNotificationPreference
        fields = ("push_enabled", "match_push_enabled", "message_push_enabled", "safety_push_enabled", "date_plan_push_enabled")


class NotificationPreferencesView(APIView):
    permission_classes = [DatingActiveUserPermission]

    def get(self, request):
        preference, _ = DatingNotificationPreference.objects.get_or_create(user=request.user)
        return Response(NotificationPreferenceSerializer(preference).data)

    def patch(self, request):
        preference, _ = DatingNotificationPreference.objects.get_or_create(user=request.user)
        serializer = NotificationPreferenceSerializer(preference, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        return Response(NotificationPreferenceSerializer(serializer.save()).data)


class PushTokenView(APIView):
    permission_classes = [DatingActiveUserPermission]
    throttle_classes = [DatingPushThrottle]

    def post(self, request):
        token = str(request.data.get("token", "")).strip()
        platform = str(request.data.get("platform", "")).strip().casefold()
        if not token or not platform:
            return Response({"detail": "token and platform are required."}, status=status.HTTP_400_BAD_REQUEST)
        if len(token) > 512:
            return Response({"detail": "token is too long."}, status=status.HTTP_400_BAD_REQUEST)
        if platform not in {"ios", "android", "web"}:
            return Response({"detail": "platform must be ios, android, or web."}, status=status.HTTP_400_BAD_REQUEST)
        push_token, _ = DatingPushToken.objects.update_or_create(
            token=token,
            defaults={"user": request.user, "platform": platform, "active": True},
        )
        return Response({"id": str(push_token.id), "status": "registered"}, status=status.HTTP_201_CREATED)

    def delete(self, request):
        token = str(request.data.get("token", "")).strip()
        if not token:
            return Response({"detail": "token is required."}, status=status.HTTP_400_BAD_REQUEST)
        DatingPushToken.objects.filter(user=request.user, token=token).update(active=False)
        return Response({"status": "unregistered"})


class ConversationPresenceView(APIView):
    permission_classes = [DatingActiveUserPermission]

    @staticmethod
    def _device_id(request):
        value = str(request.data.get("device_id", "legacy")).strip()
        return value if value and len(value) <= 128 else None

    def post(self, request, conversation_id):
        device_id = self._device_id(request)
        if device_id is None:
            return Response({"detail": "device_id must contain 1 to 128 characters."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            DatingConversationService.set_presence(
                actor=request.user, conversation_id=conversation_id, device_id=device_id
            )
        except ValueError:
            return Response({"detail": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"status": "active", "device_id": device_id})

    def delete(self, request, conversation_id):
        device_id = self._device_id(request)
        if device_id is None:
            return Response({"detail": "device_id must contain 1 to 128 characters."}, status=status.HTTP_400_BAD_REQUEST)
        still_online = DatingConversationService.clear_presence(
            actor=request.user, conversation_id=conversation_id, device_id=device_id
        )
        return Response({"status": "active" if still_online else "inactive"})
