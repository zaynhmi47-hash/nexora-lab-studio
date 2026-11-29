from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.organizations.models import Membership, Organization

from .models import (
    CareerExperience,
    CareerProject,
    CareerProjectShareEvent,
    CareerProjectShareGrant,
)


class CareerService:
    @staticmethod
    def list_experiences(*, user):
        return CareerExperience.objects.filter(user=user, deleted_at__isnull=True)

    @staticmethod
    def create_experience(*, user, **data):
        item = CareerExperience(user=user, **data)
        item.full_clean()
        item.save()
        return item

    @staticmethod
    def update_experience(*, user, experience_id, **data):
        item = CareerExperience.objects.get(id=experience_id, user=user, deleted_at__isnull=True)
        for field, value in data.items():
            setattr(item, field, value)
        item.full_clean()
        item.save(update_fields=[*data.keys(), "updated_at"])
        return item

    @staticmethod
    def delete_experience(*, user, experience_id):
        item = CareerExperience.objects.get(id=experience_id, user=user, deleted_at__isnull=True)
        item.soft_delete()

    @staticmethod
    def list_projects(*, user):
        return CareerProject.objects.filter(user=user, deleted_at__isnull=True)

    @staticmethod
    def create_project(*, user, **data):
        item = CareerProject(user=user, **data)
        item.full_clean()
        item.save()
        return item

    @staticmethod
    def update_project(*, user, project_id, **data):
        item = CareerProject.objects.get(id=project_id, user=user, deleted_at__isnull=True)
        for field, value in data.items():
            setattr(item, field, value)
        item.full_clean()
        item.save(update_fields=[*data.keys(), "updated_at"])
        return item

    @staticmethod
    def delete_project(*, user, project_id):
        item = CareerProject.objects.get(id=project_id, user=user, deleted_at__isnull=True)
        item.soft_delete()

    @staticmethod
    @transaction.atomic
    def share_project(*, user, project_id, organization_id):
        project = CareerProject.objects.select_for_update().get(
            id=project_id, user=user, deleted_at__isnull=True
        )
        organization = Organization.objects.get(
            id=organization_id, status=Organization.Status.ACTIVE, deleted_at__isnull=True
        )
        membership = Membership.objects.filter(
            user=user,
            organization=organization,
            status=Membership.Status.ACTIVE,
            deleted_at__isnull=True,
        ).exists()
        if not membership:
            raise PermissionError("An active organization membership is required to share this project.")

        grant = CareerProjectShareGrant.objects.filter(
            project=project, organization=organization, revoked_at__isnull=True, deleted_at__isnull=True
        ).first()
        if grant:
            return grant, False

        grant = CareerProjectShareGrant.objects.create(
            project=project, owner=user, organization=organization, granted_by=user
        )
        CareerProjectShareEvent.objects.create(
            grant=grant, project=project, owner=user, organization=organization,
            actor=user, action=CareerProjectShareEvent.Action.SHARED,
        )
        return grant, True

    @staticmethod
    @transaction.atomic
    def revoke_project_share(*, user, project_id, grant_id):
        grant = CareerProjectShareGrant.objects.select_for_update().filter(
            id=grant_id,
            project_id=project_id,
            owner=user,
            project__user=user,
            project__deleted_at__isnull=True,
            revoked_at__isnull=True,
            deleted_at__isnull=True,
        ).first()
        if not grant:
            return None
        grant.revoked_at = timezone.now()
        grant.revoked_by = user
        grant.save(update_fields=["revoked_at", "revoked_by", "updated_at"])
        CareerProjectShareEvent.objects.create(
            grant=grant, project=grant.project, owner=user, organization=grant.organization,
            actor=user, action=CareerProjectShareEvent.Action.REVOKED,
        )
        return grant

    @staticmethod
    def list_project_shares(*, user, project_id):
        return CareerProjectShareGrant.objects.filter(
            project_id=project_id, owner=user, project__user=user, project__deleted_at__isnull=True,
            deleted_at__isnull=True,
        ).select_related("organization").prefetch_related("events")

    @staticmethod
    def list_organization_shared_projects(*, user, organization_id):
        organization = Organization.objects.filter(
            id=organization_id, status=Organization.Status.ACTIVE, deleted_at__isnull=True
        ).first()
        if not organization:
            return None
        is_member = Membership.objects.filter(
            user=user, organization=organization, status=Membership.Status.ACTIVE, deleted_at__isnull=True
        ).exists()
        if not is_member:
            return None
        return CareerProjectShareGrant.objects.filter(
            organization=organization,
            revoked_at__isnull=True,
            deleted_at__isnull=True,
            project__deleted_at__isnull=True,
            owner__status="active",
            owner__deleted_at__isnull=True,
        ).select_related("project", "owner").order_by("-created_at")
