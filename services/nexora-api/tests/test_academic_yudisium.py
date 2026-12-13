import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.academic.models import (
    AcademicCohort, AcademicCurriculumVersion, AcademicProgram,
    AcademicYudisiumCommitteeMember, AcademicYudisiumSession,
)
from apps.academic.yudisium_services import (
    add_yudisium_committee_member, create_yudisium_session,
    serialize_yudisium_session, update_yudisium_attendance,
    update_yudisium_session,
)
from apps.access.models import Role
from apps.identity.models import NexoraUser
from apps.organizations.models import Membership
from apps.organizations.services import OrganizationService


@pytest.fixture
def yudisium_context():
    owner = NexoraUser.objects.create(email="yudisium-owner@school.test", status=NexoraUser.Status.ACTIVE)
    organization = OrganizationService.create_organization(name="Yudisium School", created_by=owner)
    role = Role.objects.get(organization=organization, slug="member")
    committee_users = [
        NexoraUser.objects.create(email=f"yudisium-{index}@school.test", status=NexoraUser.Status.ACTIVE)
        for index in range(3)
    ]
    memberships = [
        Membership.objects.create(organization=organization, user=user, role=role, status=Membership.Status.ACTIVE)
        for user in committee_users
    ]
    program = AcademicProgram.objects.create(organization=organization, code="YUD", name="Yudisium Program")
    now = timezone.now()
    curriculum = AcademicCurriculumVersion.objects.create(
        organization=organization, program=program, code="YUD-2026", title="Yudisium Curriculum",
        status=AcademicCurriculumVersion.Status.PUBLISHED, created_by=owner,
        published_by=owner, published_at=now,
    )
    cohort = AcademicCohort.objects.create(
        organization=organization, program=program, curriculum_version=curriculum,
        code="YUD-2026", admission_year=2026,
    )
    return {"owner": owner, "organization": organization, "cohort": cohort, "memberships": memberships}


@pytest.mark.django_db
def test_yudisium_session_requires_quorum_and_chair_before_completion(yudisium_context):
    ctx = yudisium_context
    session = create_yudisium_session(
        organization=ctx["organization"], cohort_id=ctx["cohort"].pk,
        created_by=ctx["owner"], title="Sidang Yudisium 2026",
        scheduled_at=timezone.now(), quorum_required=2,
    )
    committee = [
        add_yudisium_committee_member(
            session=session, membership_id=ctx["memberships"][index].pk,
            role=role, added_by=ctx["owner"],
        )
        for index, role in enumerate((
            AcademicYudisiumCommitteeMember.Role.CHAIR,
            AcademicYudisiumCommitteeMember.Role.SECRETARY,
            AcademicYudisiumCommitteeMember.Role.MEMBER,
        ))
    ]
    update_yudisium_attendance(
        session=session, committee_member_id=committee[1].pk,
        attendance=AcademicYudisiumCommitteeMember.Attendance.PRESENT,
        note="", updated_by=ctx["owner"],
    )
    with pytest.raises(ValidationError, match="kuorum"):
        update_yudisium_session(
            session=session, actor=ctx["owner"],
            payload={"status": AcademicYudisiumSession.Status.COMPLETED, "minutes": "Berita acara sidang."},
        )

    update_yudisium_attendance(
        session=session, committee_member_id=committee[0].pk,
        attendance=AcademicYudisiumCommitteeMember.Attendance.PRESENT,
        note="Hadir sebagai ketua", updated_by=ctx["owner"],
    )
    completed = update_yudisium_session(
        session=session, actor=ctx["owner"],
        payload={"status": AcademicYudisiumSession.Status.COMPLETED, "minutes": "Berita acara sidang."},
    )
    result = serialize_yudisium_session(completed)
    assert result["status"] == AcademicYudisiumSession.Status.COMPLETED
    assert result["attendance"]["quorum_met"] is True
    assert result["attendance"]["present"] == 2


@pytest.mark.django_db
def test_yudisium_committee_is_organization_scoped(yudisium_context):
    ctx = yudisium_context
    session = create_yudisium_session(
        organization=ctx["organization"], cohort_id=ctx["cohort"].pk,
        created_by=ctx["owner"], title="Sidang Yudisium",
        scheduled_at=timezone.now(), quorum_required=1,
    )
    other_user = NexoraUser.objects.create(email="outsider-yudisium@school.test", status=NexoraUser.Status.ACTIVE)
    other_org = OrganizationService.create_organization(name="Other Yudisium School", created_by=other_user)
    other_role = Role.objects.get(organization=other_org, slug="member")
    outsider = Membership.objects.get(organization=other_org, user=other_user)
    with pytest.raises(ValidationError, match="aktif"):
        add_yudisium_committee_member(
            session=session, membership_id=outsider.pk,
            role=AcademicYudisiumCommitteeMember.Role.MEMBER, added_by=ctx["owner"],
        )
