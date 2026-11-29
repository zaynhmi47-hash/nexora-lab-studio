from django.contrib import admin

from .models import (
    CareerExperience,
    CareerProject,
    CareerProjectShareEvent,
    CareerProjectShareGrant,
)


@admin.register(CareerExperience)
class CareerExperienceAdmin(admin.ModelAdmin):
    list_display = ("role_title", "organization_name", "employment_type", "user", "start_date", "is_current")
    list_filter = ("employment_type", "is_current")
    search_fields = ("role_title", "organization_name", "user__email")


@admin.register(CareerProject)
class CareerProjectAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "status", "visibility", "updated_at")
    list_filter = ("status", "visibility")
    search_fields = ("title", "summary", "user__email")


@admin.register(CareerProjectShareGrant)
class CareerProjectShareGrantAdmin(admin.ModelAdmin):
    list_display = ("project", "owner", "organization", "granted_by", "revoked_at", "created_at")
    list_filter = ("revoked_at",)
    search_fields = ("project__title", "owner__email", "organization__name")
    readonly_fields = ("project", "owner", "organization", "granted_by", "revoked_at", "revoked_by", "created_at", "updated_at")


@admin.register(CareerProjectShareEvent)
class CareerProjectShareEventAdmin(admin.ModelAdmin):
    list_display = ("action", "project", "owner", "organization", "actor", "occurred_at")
    list_filter = ("action",)
    search_fields = ("project__title", "owner__email", "organization__name", "actor__email")
    readonly_fields = ("grant", "project", "owner", "organization", "actor", "action", "occurred_at", "created_at", "updated_at")
