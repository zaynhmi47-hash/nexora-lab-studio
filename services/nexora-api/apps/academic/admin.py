from django.contrib import admin

from apps.academic.models import AcademicCourseOutcomeMapping, AcademicCurriculumCourse, AcademicCurriculumVersion


@admin.register(AcademicCourseOutcomeMapping)
class AcademicCourseOutcomeMappingAdmin(admin.ModelAdmin):
    list_display = ("course", "outcome", "contribution_type", "is_active")
    list_filter = ("contribution_type", "is_active", "course__organization")
    search_fields = ("course__code", "course__name", "outcome__key", "outcome__title")


@admin.register(AcademicCurriculumCourse)
class AcademicCurriculumCourseAdmin(admin.ModelAdmin):
    list_display = ("program", "course", "curriculum_version", "recommended_term", "credit_units", "requirement", "is_active")
    list_filter = ("organization", "curriculum_version", "requirement", "is_active")
    search_fields = ("program__code", "course__code", "course__name")


@admin.register(AcademicCurriculumVersion)
class AcademicCurriculumVersionAdmin(admin.ModelAdmin):
    list_display = ("program", "code", "title", "status", "effective_from", "published_at")
    list_filter = ("status", "organization")
    search_fields = ("program__code", "program__name", "code", "title")
    readonly_fields = ("created_by", "published_by", "published_at", "retired_at")
