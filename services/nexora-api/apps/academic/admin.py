from django.contrib import admin

from apps.academic.models import (
    AcademicCurriculumCourse, AcademicCurriculumVersion, AcademicGraduationPolicy,
    AcademicIssuedDocument, AcademicGraduationDecision,
    AcademicGraduationRequirement, AcademicGraduationRequirementEvidence,
)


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


@admin.register(AcademicGraduationRequirement)
class AcademicGraduationRequirementAdmin(admin.ModelAdmin):
    list_display = ("cohort", "key", "requirement_type", "label", "is_mandatory", "is_active")
    list_filter = ("organization", "requirement_type", "is_mandatory", "is_active")
    search_fields = ("cohort__code", "key", "label")


@admin.register(AcademicGraduationRequirementEvidence)
class AcademicGraduationRequirementEvidenceAdmin(admin.ModelAdmin):
    list_display = ("membership", "requirement", "version", "status", "submitted_at", "reviewed_at")
    list_filter = ("organization", "status", "requirement__requirement_type")
    search_fields = ("membership__user__email", "requirement__label", "evidence_reference")
    readonly_fields = (
        "organization", "requirement", "membership", "version", "status",
        "evidence_reference", "storage_provider", "evidence_filename",\n        "evidence_content_type", "evidence_size_bytes", "evidence_checksum",\n        "submission_note", "reviewer_note", "submitted_by",\n        "reviewed_by", "submitted_at", "reviewed_at", "created_at", "updated_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AcademicIssuedDocument)
class AcademicIssuedDocumentAdmin(admin.ModelAdmin):
    list_display = ("serial_number", "organization", "membership", "document_type", "status", "issued_at")
    list_filter = ("organization", "document_type", "status")
    search_fields = ("serial_number", "membership__user__email")
    readonly_fields = (
        "organization", "membership", "document_type", "serial_number", "public_token",
        "document_snapshot", "content_hash", "status", "issued_at", "issued_by",
        "revoked_at", "revoked_by", "revocation_reason", "created_at", "updated_at",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AcademicGraduationDecision)
class AcademicGraduationDecisionAdmin(admin.ModelAdmin):
    list_display = ("reference_number", "organization", "membership", "cohort", "version", "decision", "decided_at")
    list_filter = ("organization", "decision", "cohort")
    search_fields = ("reference_number", "membership__user__email", "cohort__code")
    readonly_fields = (
        "organization", "membership", "cohort", "version", "decision",
        "reference_number", "reason", "readiness_snapshot", "decided_at", "decided_by",
        "created_at", "updated_at",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
