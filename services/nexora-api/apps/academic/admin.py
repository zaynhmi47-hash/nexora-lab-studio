from django.contrib import admin

from apps.academic.models import AcademicCourseOutcomeMapping, AcademicCurriculumCourse, AcademicCurriculumVersion


@admin.register(AcademicCourseOutcomeMapping)
class AcademicCourseOutcomeMappingAdmin(admin.ModelAdmin):
    list_display = ("course", "outcome", "contribution_type", "is_active")
    list_filter = ("contribution_type", "is_active", "course__organization")
    search_fields = ("course__code", "course__name", "outcome__key", "outcome__title")


class AcademicCurriculumCourseInline(admin.TabularInline):
    model = AcademicCurriculumCourse
    extra = 0


@admin.register(AcademicCurriculumVersion)
class AcademicCurriculumVersionAdmin(admin.ModelAdmin):
    list_display = ("program", "code", "title", "status", "effective_from", "published_at")
    list_filter = ("status", "organization")
    search_fields = ("program__code", "program__name", "code", "title")
    readonly_fields = ("created_by", "published_by", "published_at", "retired_at")
    inlines = (AcademicCurriculumCourseInline,)
