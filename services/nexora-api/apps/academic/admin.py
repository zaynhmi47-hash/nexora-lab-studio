from django.contrib import admin

from apps.academic.models import AcademicCurriculumCourse, AcademicCurriculumVersion, AcademicGraduationPolicy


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


@admin.register(AcademicGraduationPolicy)
class AcademicGraduationPolicyAdmin(admin.ModelAdmin):
    list_display = ("cohort", "minimum_total_credit_units", "minimum_elective_credit_units", "require_all_required_courses", "is_active")
    list_filter = ("organization", "is_active")
    search_fields = ("cohort__code", "cohort__program__name")
