from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access.api.permissions import NexoraPermission
from apps.academic.models import AcademicCourse, AcademicCurriculumCourse, AcademicCurriculumVersion, AcademicProgram
from apps.control_plane.audit import record_control_plane_audit
from apps.core.api.response import success_response
from apps.organizations.models import Organization


class CurriculumVersionInputSerializer(serializers.Serializer):
    program_id = serializers.UUIDField()
    code = serializers.RegexField(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")
    title = serializers.CharField(max_length=120)
    effective_from = serializers.DateField(required=False, allow_null=True)
    effective_until = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class CurriculumCourseInputSerializer(serializers.Serializer):
    course_id = serializers.UUIDField()
    recommended_term = serializers.IntegerField(min_value=1, max_value=16)
    credit_units = serializers.IntegerField(min_value=1, max_value=12)
    requirement = serializers.ChoiceField(choices=AcademicCurriculumCourse.Requirement.choices, default="required")


def _organization(organization_id):
    organization = Organization.objects.active().filter(
        id=organization_id, status=Organization.Status.ACTIVE,
    ).first()
    if organization is None:
        raise NotFound("Organization not found.")
    return organization


def _version(organization, version_id, *, lock=False):
    queryset = AcademicCurriculumVersion.objects.active().filter(organization=organization)
    if lock:
        queryset = queryset.select_for_update()
    version = queryset.select_related("program").filter(pk=version_id).first()
    if version is None:
        raise NotFound("Curriculum version not found.")
    return version


def _audit(*, actor, organization, action, version, extra=None):
    metadata = {
        "organization_id": str(organization.pk),
        "action": action,
        "resource": "academic_curriculum_version",
        "resource_id": str(version.pk),
        "program_id": str(version.program_id),
        "version_code": version.code,
        "status": version.status,
    }
    if extra:
        metadata.update(extra)
    record_control_plane_audit(event_type="ACADEMIC_RESOURCE_CHANGED", actor=actor, metadata=metadata)


def _version_payload(version):
    return {
        "id": str(version.pk),
        "organization_id": str(version.organization_id),
        "program_id": str(version.program_id),
        "program_code": version.program.code,
        "program_name": version.program.name,
        "code": version.code,
        "title": version.title,
        "status": version.status,
        "effective_from": version.effective_from.isoformat() if version.effective_from else None,
        "effective_until": version.effective_until.isoformat() if version.effective_until else None,
        "notes": version.notes,
        "course_count": AcademicCurriculumCourse.objects.active().filter(
            organization=version.organization, program=version.program,
            curriculum_version=version.code, is_active=True,
        ).count(),
        "created_at": version.created_at.isoformat(),
        "published_at": version.published_at.isoformat() if version.published_at else None,
        "retired_at": version.retired_at.isoformat() if version.retired_at else None,
    }


def _course_payload(entry):
    return {
        "id": str(entry.pk),
        "course_id": str(entry.course_id),
        "course_code": entry.course.code,
        "course_name": entry.course.name,
        "course_credit_units": entry.course.credit_units,
        "recommended_term": entry.recommended_term,
        "credit_units": entry.credit_units,
        "requirement": entry.requirement,
    }


def _curriculum_validation_payload(version):
    entries = list(
        AcademicCurriculumCourse.objects.active().filter(
            organization=version.organization,
            program=version.program,
            curriculum_version=version.code,
            is_active=True,
        ).select_related("course").order_by("recommended_term", "course__code")
    )
    total_credits = sum(item.credit_units for item in entries)
    required = [item for item in entries if item.requirement == AcademicCurriculumCourse.Requirement.REQUIRED]
    elective = [item for item in entries if item.requirement == AcademicCurriculumCourse.Requirement.ELECTIVE]
    semesters = {}
    for item in entries:
        bucket = semesters.setdefault(item.recommended_term, {
            "term": item.recommended_term,
            "course_count": 0,
            "total_credit_units": 0,
            "required_credit_units": 0,
            "elective_credit_units": 0,
        })
        bucket["course_count"] += 1
        bucket["total_credit_units"] += item.credit_units
        key = "required_credit_units" if item.requirement == AcademicCurriculumCourse.Requirement.REQUIRED else "elective_credit_units"
        bucket[key] += item.credit_units

    warnings = []
    if not version.effective_from:
        warnings.append({"code": "EFFECTIVE_START_MISSING", "message": "Tanggal mulai berlaku belum ditentukan."})
    if not version.effective_until:
        warnings.append({"code": "EFFECTIVE_END_MISSING", "message": "Tanggal akhir berlaku belum ditentukan; versi dapat berlaku sampai digantikan."})
    if entries and not required:
        warnings.append({"code": "REQUIRED_COURSES_MISSING", "message": "Belum ada mata kuliah wajib pada versi ini."})
    if entries and not elective:
        warnings.append({"code": "ELECTIVE_COURSES_MISSING", "message": "Belum ada mata kuliah pilihan pada versi ini."})
    terms = sorted(semesters)
    if len(terms) > 1:
        gaps = [term for term in range(terms[0], terms[-1] + 1) if term not in semesters]
        if gaps:
            warnings.append({
                "code": "SEMESTER_GAPS",
                "message": "Ada semester tanpa mata kuliah terpetakan.",
                "semesters": gaps,
            })

    errors = []
    if not entries:
        errors.append({"code": "CURRICULUM_EMPTY", "message": "Tambahkan minimal satu mata kuliah sebelum publikasi."})

    return {
        "version_id": str(version.pk),
        "version_code": version.code,
        "status": version.status,
        "is_publishable": version.status == AcademicCurriculumVersion.Status.DRAFT and not errors,
        "summary": {
            "course_count": len(entries),
            "total_credit_units": total_credits,
            "required_course_count": len(required),
            "required_credit_units": sum(item.credit_units for item in required),
            "elective_course_count": len(elective),
            "elective_credit_units": sum(item.credit_units for item in elective),
            "semester_count": len(semesters),
        },
        "semester_distribution": list(semesters.values()),
        "warnings": warnings,
        "errors": errors,
    }


class AcademicCurriculumVersionValidationView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.read"

    def get(self, request, organization_id, version_id):
        organization = _organization(organization_id)
        version = _version(organization, version_id)
        return success_response(_curriculum_validation_payload(version))


class AcademicCurriculumVersionListCreateView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]

    def get_permissions(self):
        self.required_permission = "academic.manage" if self.request.method == "POST" else "academic.read"
        return super().get_permissions()

    def get(self, request, organization_id):
        organization = _organization(organization_id)
        queryset = AcademicCurriculumVersion.objects.active().filter(
            organization=organization,
        ).select_related("program")
        program_id = request.query_params.get("program_id")
        if program_id:
            queryset = queryset.filter(program_id=program_id)
        return success_response([_version_payload(item) for item in queryset.order_by("program__code", "-created_at")])

    @transaction.atomic
    def post(self, request, organization_id):
        organization = _organization(organization_id)
        serializer = CurriculumVersionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        program = AcademicProgram.objects.active().filter(
            id=data["program_id"], organization=organization, is_active=True,
        ).first()
        if program is None:
            raise NotFound("Active academic program not found.")
        version = AcademicCurriculumVersion(
            organization=organization, program=program, code=data["code"].strip(),
            title=data["title"].strip(), effective_from=data.get("effective_from"),
            effective_until=data.get("effective_until"), notes=data.get("notes", "").strip(),
            created_by=request.user,
        )
        try:
            version.full_clean()
            with transaction.atomic():
                version.save()
        except DjangoValidationError as exc:
            raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}) from exc
        except IntegrityError as exc:
            raise ValidationError({"code": "A version with this code already exists for the program."}) from exc
        _audit(actor=request.user, organization=organization, action="curriculum_version_created", version=version)
        return success_response(_version_payload(version), status=201)


class AcademicCurriculumVersionLifecycleView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.manage"

    @transaction.atomic
    def post(self, request, organization_id, version_id, action):
        organization = _organization(organization_id)
        version = _version(organization, version_id, lock=True)
        if action == "publish":
            if version.status != AcademicCurriculumVersion.Status.DRAFT:
                raise ValidationError({"status": "Only a draft curriculum version can be published."})
            entries = AcademicCurriculumCourse.objects.active().filter(
                organization=organization, program=version.program,
                curriculum_version=version.code, is_active=True,
            )
            if not entries.exists():
                raise ValidationError({"courses": "Add at least one active course before publishing."})
            version.status = AcademicCurriculumVersion.Status.PUBLISHED
            version.published_at = timezone.now()
            version.published_by = request.user
            try:
                version.full_clean()
                version.save(update_fields=("status", "published_at", "published_by", "updated_at"))
            except DjangoValidationError as exc:
                raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}) from exc
            _audit(actor=request.user, organization=organization, action="curriculum_version_published", version=version, extra={"course_count": entries.count()})
        elif action == "retire":
            if version.status != AcademicCurriculumVersion.Status.PUBLISHED:
                raise ValidationError({"status": "Only a published curriculum version can be retired."})
            version.status = AcademicCurriculumVersion.Status.RETIRED
            version.retired_at = timezone.now()
            version.save(update_fields=("status", "retired_at", "updated_at"))
            _audit(actor=request.user, organization=organization, action="curriculum_version_retired", version=version)
        else:
            raise NotFound("Curriculum lifecycle action not found.")
        return success_response(_version_payload(version))


class AcademicCurriculumVersionCoursesView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]

    def get_permissions(self):
        self.required_permission = "academic.manage" if self.request.method == "POST" else "academic.read"
        return super().get_permissions()

    def get(self, request, organization_id, version_id):
        organization = _organization(organization_id)
        version = _version(organization, version_id)
        entries = AcademicCurriculumCourse.objects.active().filter(
            organization=organization, program=version.program,
            curriculum_version=version.code, is_active=True,
        ).select_related("course").order_by("recommended_term", "course__code")
        return success_response([_course_payload(entry) for entry in entries])

    @transaction.atomic
    def post(self, request, organization_id, version_id):
        organization = _organization(organization_id)
        version = _version(organization, version_id, lock=True)
        if version.status != AcademicCurriculumVersion.Status.DRAFT:
            raise ValidationError({"status": "Courses can only be added to a draft curriculum version."})
        serializer = CurriculumCourseInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        course = AcademicCourse.objects.active().filter(
            id=data["course_id"], organization=organization, is_active=True,
        ).first()
        if course is None:
            raise NotFound("Active course not found.")
        entry = AcademicCurriculumCourse(
            organization=organization, program=version.program, course=course,
            curriculum_version=version.code, recommended_term=data["recommended_term"],
            credit_units=data["credit_units"], requirement=data["requirement"],
        )
        try:
            entry.full_clean()
            with transaction.atomic():
                entry.save()
        except DjangoValidationError as exc:
            raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}) from exc
        except IntegrityError as exc:
            raise ValidationError({"course_id": "This course is already included in the curriculum."}) from exc
        _audit(actor=request.user, organization=organization, action="curriculum_course_added", version=version, extra={"course_id": str(course.pk), "curriculum_course_id": str(entry.pk)})
        return success_response(_course_payload(entry), status=201)


class AcademicCurriculumVersionCourseDetailView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]

    def get_permissions(self):
        self.required_permission = "academic.manage" if self.request.method in {"PATCH", "DELETE"} else "academic.read"
        return super().get_permissions()

    def _entry(self, organization, version, entry_id, *, lock=False):
        queryset = AcademicCurriculumCourse.objects.active().filter(
            organization=organization, program=version.program,
            curriculum_version=version.code, is_active=True,
        )
        if lock:
            queryset = queryset.select_for_update()
        entry = queryset.select_related("course").filter(pk=entry_id).first()
        if entry is None:
            raise NotFound("Curriculum course not found.")
        return entry

    def get(self, request, organization_id, version_id, entry_id):
        organization = _organization(organization_id)
        version = _version(organization, version_id)
        return success_response(_course_payload(self._entry(organization, version, entry_id)))

    @transaction.atomic
    def patch(self, request, organization_id, version_id, entry_id):
        organization = _organization(organization_id)
        version = _version(organization, version_id, lock=True)
        if version.status != AcademicCurriculumVersion.Status.DRAFT:
            raise ValidationError({"status": "Published curriculum courses are immutable."})
        entry = self._entry(organization, version, entry_id, lock=True)
        serializer = CurriculumCourseInputSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            if field == "course_id":
                course = AcademicCourse.objects.active().filter(
                    id=value, organization=organization, is_active=True,
                ).first()
                if course is None:
                    raise NotFound("Active course not found.")
                entry.course = course
            else:
                setattr(entry, field, value)
        try:
            entry.full_clean()
            entry.save()
        except DjangoValidationError as exc:
            raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}) from exc
        _audit(actor=request.user, organization=organization, action="curriculum_course_updated", version=version, extra={"curriculum_course_id": str(entry.pk)})
        return success_response(_course_payload(entry))

    @transaction.atomic
    def delete(self, request, organization_id, version_id, entry_id):
        organization = _organization(organization_id)
        version = _version(organization, version_id, lock=True)
        if version.status != AcademicCurriculumVersion.Status.DRAFT:
            raise ValidationError({"status": "Published curriculum courses are immutable."})
        entry = self._entry(organization, version, entry_id, lock=True)
        entry.soft_delete()
        _audit(actor=request.user, organization=organization, action="curriculum_course_removed", version=version, extra={"curriculum_course_id": str(entry.pk)})
        return success_response({"removed": True, "id": str(entry.pk)})
