from django.core.exceptions import ValidationError
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.identity.authentication import FirebaseIdentityAuthentication

from apps.organizations.models import Organization

from .models import (
    CareerExperience, CareerProject, CareerProjectShareEvent, CareerProjectShareGrant,
)
from .services import CareerService


class CareerExperienceSerializer(serializers.ModelSerializer):
    class Meta:
        model = CareerExperience
        fields = ("id", "role_title", "organization_name", "employment_type", "location", "description", "start_date", "end_date", "is_current", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")


class CareerProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = CareerProject
        fields = ("id", "title", "summary", "role", "skills", "artifact_url", "started_at", "completed_at", "status", "visibility", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_skills(self, value):
        if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
            raise serializers.ValidationError("skills must be a list of non-empty strings.")
        return value


class CareerExperienceListView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(CareerExperienceSerializer(CareerService.list_experiences(user=request.user), many=True).data)

    def post(self, request):
        serializer = CareerExperienceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            item = CareerService.create_experience(user=request.user, **serializer.validated_data)
        except ValidationError as exc:
            return Response({"detail": exc.message_dict if hasattr(exc, "message_dict") else exc.messages}, status=400)
        return Response(CareerExperienceSerializer(item).data, status=status.HTTP_201_CREATED)


class CareerExperienceDetailView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def patch(self, request, experience_id):
        serializer = CareerExperienceSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            item = CareerService.update_experience(user=request.user, experience_id=experience_id, **serializer.validated_data)
        except CareerExperience.DoesNotExist:
            return Response({"detail": "Experience not found."}, status=404)
        except ValidationError as exc:
            return Response({"detail": exc.message_dict if hasattr(exc, "message_dict") else exc.messages}, status=400)
        return Response(CareerExperienceSerializer(item).data)

    def delete(self, request, experience_id):
        try:
            CareerService.delete_experience(user=request.user, experience_id=experience_id)
        except CareerExperience.DoesNotExist:
            return Response({"detail": "Experience not found."}, status=404)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CareerProjectListView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(CareerProjectSerializer(CareerService.list_projects(user=request.user), many=True).data)

    def post(self, request):
        serializer = CareerProjectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            item = CareerService.create_project(user=request.user, **serializer.validated_data)
        except ValidationError as exc:
            return Response({"detail": exc.message_dict if hasattr(exc, "message_dict") else exc.messages}, status=400)
        return Response(CareerProjectSerializer(item).data, status=status.HTTP_201_CREATED)


class CareerProjectDetailView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def patch(self, request, project_id):
        serializer = CareerProjectSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            item = CareerService.update_project(user=request.user, project_id=project_id, **serializer.validated_data)
        except CareerProject.DoesNotExist:
            return Response({"detail": "Project not found."}, status=404)
        except ValidationError as exc:
            return Response({"detail": exc.message_dict if hasattr(exc, "message_dict") else exc.messages}, status=400)
        return Response(CareerProjectSerializer(item).data)

    def delete(self, request, project_id):
        try:
            CareerService.delete_project(user=request.user, project_id=project_id)
        except CareerProject.DoesNotExist:
            return Response({"detail": "Project not found."}, status=404)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CareerProjectShareCreateSerializer(serializers.Serializer):
    organization_id = serializers.UUIDField()


class CareerProjectShareEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = CareerProjectShareEvent
        fields = ("action", "actor_id", "occurred_at")


class CareerProjectShareGrantSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    events = CareerProjectShareEventSerializer(many=True, read_only=True)

    class Meta:
        model = CareerProjectShareGrant
        fields = ("id", "project_id", "organization_id", "organization_name", "revoked_at", "created_at", "events")


class CareerProjectShareView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, project_id):
        try:
            CareerService.list_projects(user=request.user).get(id=project_id)
        except CareerProject.DoesNotExist:
            return Response({"detail": "Project not found."}, status=404)
        grants = CareerService.list_project_shares(user=request.user, project_id=project_id)
        return Response(CareerProjectShareGrantSerializer(grants, many=True).data)

    def post(self, request, project_id):
        serializer = CareerProjectShareCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        organization_id = serializer.validated_data["organization_id"]
        try:
            grant, created = CareerService.share_project(
                user=request.user, project_id=project_id, organization_id=organization_id
            )
        except CareerProject.DoesNotExist:
            return Response({"detail": "Project not found."}, status=404)
        except Organization.DoesNotExist:
            return Response({"detail": "Active organization not found."}, status=404)
        except PermissionError as exc:
            return Response({"detail": str(exc)}, status=403)
        return Response(
            CareerProjectShareGrantSerializer(grant).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class CareerProjectShareRevokeView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def delete(self, request, project_id, grant_id):
        try:
            CareerService.list_projects(user=request.user).get(id=project_id)
        except CareerProject.DoesNotExist:
            return Response({"detail": "Project not found."}, status=404)
        grant = CareerService.revoke_project_share(
            user=request.user, project_id=project_id, grant_id=grant_id
        )
        if not grant:
            return Response({"detail": "Active share grant not found."}, status=404)
        return Response(CareerProjectShareGrantSerializer(grant).data)


class OrganizationCareerSharedProjectsView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, organization_id):
        grants = CareerService.list_organization_shared_projects(
            user=request.user, organization_id=organization_id
        )
        if grants is None:
            return Response({"detail": "Organization not found or active membership required."}, status=404)
        data = [{
            "grant_id": str(grant.id),
            "project_id": str(grant.project_id),
            "owner_id": str(grant.owner_id),
            "owner_display_name": grant.owner.display_name,
            "title": grant.project.title,
            "summary": grant.project.summary,
            "role": grant.project.role,
            "skills": grant.project.skills,
            "artifact_url": grant.project.artifact_url,
            "status": grant.project.status,
            "started_at": grant.project.started_at,
            "completed_at": grant.project.completed_at,
            "shared_at": grant.created_at,
        } for grant in grants]
        return Response(data)
