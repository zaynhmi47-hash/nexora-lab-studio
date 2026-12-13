from django.urls import path

from apps.academic.api import AcademicOverviewView, AcademicResourceDetailView, AcademicResourceListCreateView
from apps.academic.cohort_api import AcademicCohortListCreateView
from apps.academic.curriculum_version_api import (
    AcademicCurriculumVersionCourseDetailView, AcademicCurriculumVersionCoursesView,
    AcademicCurriculumVersionLifecycleView, AcademicCurriculumVersionListCreateView,
    AcademicCurriculumVersionValidationView,
)
from apps.academic.enrollment_api import AcademicEnrollmentDetailView, AcademicEnrollmentListCreateView
from apps.academic.graduation_api import AcademicStudentGraduationReadinessView
from apps.academic.graduation_evidence_dashboard_api import AcademicGraduationEvidenceDashboardView
from apps.academic.graduation_decision_api import AcademicGraduationDecisionView
from apps.academic.student_graduation_evidence_api import (
    AcademicStaffGraduationEvidenceAccessView, AcademicStaffGraduationEvidenceDownloadView,
    AcademicStudentGraduationEvidenceAccessView, AcademicStudentGraduationEvidenceDownloadView,
    AcademicStudentGraduationEvidenceView,
)
from apps.academic.graduation_requirement_api import (
    AcademicGraduationEvidenceReviewView, AcademicGraduationEvidenceView,
    AcademicGraduationRequirementListCreateView,
)
from apps.academic.grade_scale_api import AcademicProgramGradeScaleView
from apps.academic.gradebook_api import (
    AcademicAssessmentComponentListCreateView, AcademicFinalGradeListPublishView,
    AcademicGradeEntryListCreateView, AcademicGradeEntryPublishView,
    AcademicFinalGradeRevisionView, AcademicGradingPolicyView,
)
from apps.academic.progress_api import AcademicStudentProgressView
from apps.academic.transcript_api import AcademicStudentTranscriptView
from apps.academic.yudisium_api import (
    AcademicYudisiumAttendanceView, AcademicYudisiumCommitteeView,
    AcademicYudisiumSessionDetailView, AcademicYudisiumSessionListCreateView,
)
from apps.academic.issued_document_api import (
    AcademicDocumentIssueView, AcademicDocumentRevokeView,
    AcademicStudentDocumentDownloadView, AcademicStudentDocumentsView,
)
from apps.academic.offering_api import AcademicCourseOfferingDetailView, AcademicCourseOfferingListCreateView
from apps.academic.schedule_api import AcademicOfferingScheduleDetailView, AcademicOfferingScheduleListCreateView
from apps.academic.study_plan_api import (
    AcademicStudyPlanDetailView, AcademicStudyPlanItemCreateView,
    AcademicStudyPlanItemDetailView, AcademicStudyPlanListCreateView,
    AcademicStudyPlanSubmitView,
)

urlpatterns = [
    path("overview/", AcademicOverviewView.as_view(), name="academic-overview"),
    path("curriculum-versions/", AcademicCurriculumVersionListCreateView.as_view(), name="academic-curriculum-version-list"),
    path("curriculum-versions/<uuid:version_id>/validation/", AcademicCurriculumVersionValidationView.as_view(), name="academic-curriculum-version-validation"),
    path("curriculum-versions/<uuid:version_id>/courses/", AcademicCurriculumVersionCoursesView.as_view(), name="academic-curriculum-version-courses"),
    path("curriculum-versions/<uuid:version_id>/courses/<uuid:entry_id>/", AcademicCurriculumVersionCourseDetailView.as_view(), name="academic-curriculum-version-course-detail"),
    path("curriculum-versions/<uuid:version_id>/<str:action>/", AcademicCurriculumVersionLifecycleView.as_view(), name="academic-curriculum-version-lifecycle"),
    path("cohorts/", AcademicCohortListCreateView.as_view(), name="academic-cohort-list"),
    path("cohorts/<uuid:cohort_id>/yudisium-sessions/", AcademicYudisiumSessionListCreateView.as_view(), name="academic-yudisium-session-list"),
    path("yudisium-sessions/<uuid:session_id>/", AcademicYudisiumSessionDetailView.as_view(), name="academic-yudisium-session-detail"),
    path("yudisium-sessions/<uuid:session_id>/committee/", AcademicYudisiumCommitteeView.as_view(), name="academic-yudisium-committee"),
    path("yudisium-sessions/<uuid:session_id>/committee/<uuid:committee_member_id>/attendance/", AcademicYudisiumAttendanceView.as_view(), name="academic-yudisium-attendance"),
    path("cohorts/<uuid:cohort_id>/graduation-requirements/", AcademicGraduationRequirementListCreateView.as_view(), name="academic-graduation-requirements"),
    path("cohorts/<uuid:cohort_id>/graduation-evidence-dashboard/", AcademicGraduationEvidenceDashboardView.as_view(), name="academic-graduation-evidence-dashboard"),
    path("memberships/<uuid:membership_id>/graduation-evidence/", AcademicGraduationEvidenceView.as_view(), name="academic-graduation-evidence"),
    path("graduation-evidence/<uuid:evidence_id>/review/", AcademicGraduationEvidenceReviewView.as_view(), name="academic-graduation-evidence-review"),
    path("graduation-evidence/<uuid:evidence_id>/download/", AcademicStaffGraduationEvidenceDownloadView.as_view(), name="academic-graduation-evidence-download"),
    path("graduation-evidence/<uuid:evidence_id>/access/", AcademicStaffGraduationEvidenceAccessView.as_view(), name="academic-graduation-evidence-access"),
    path("student/graduation-evidence/", AcademicStudentGraduationEvidenceView.as_view(), name="academic-student-graduation-evidence"),
    path("student/graduation-evidence/<uuid:evidence_id>/download/", AcademicStudentGraduationEvidenceDownloadView.as_view(), name="academic-student-graduation-evidence-download"),
    path("student/graduation-evidence/<uuid:evidence_id>/access/", AcademicStudentGraduationEvidenceAccessView.as_view(), name="academic-student-graduation-evidence-access"),
    path("student/progress/", AcademicStudentProgressView.as_view(), name="academic-student-progress"),
    path("student/transcript/", AcademicStudentTranscriptView.as_view(), name="academic-student-transcript"),
    path("student/documents/", AcademicStudentDocumentsView.as_view(), name="academic-student-documents"),
    path("student/documents/issue/", AcademicDocumentIssueView.as_view(), name="academic-document-issue"),
    path("student/documents/<uuid:document_id>/download/", AcademicStudentDocumentDownloadView.as_view(), name="academic-student-document-download"),
    path("documents/<uuid:document_id>/revoke/", AcademicDocumentRevokeView.as_view(), name="academic-document-revoke"),
    path("student/graduation-readiness/", AcademicStudentGraduationReadinessView.as_view(), name="academic-student-graduation-readiness"),
    path("memberships/<uuid:membership_id>/graduation-decisions/", AcademicGraduationDecisionView.as_view(), name="academic-graduation-decisions"),
    path("programs/<uuid:program_id>/grade-scale/", AcademicProgramGradeScaleView.as_view(), name="academic-program-grade-scale"),
    path("classrooms/<uuid:classroom_id>/enrollments/", AcademicEnrollmentListCreateView.as_view(), name="academic-classroom-enrollments"),
    path("enrollments/<uuid:enrollment_id>/", AcademicEnrollmentDetailView.as_view(), name="academic-enrollment-detail"),
    path("offerings/", AcademicCourseOfferingListCreateView.as_view(), name="academic-offering-list"),
    path("offerings/<uuid:offering_id>/", AcademicCourseOfferingDetailView.as_view(), name="academic-offering-detail"),
    path("offerings/<uuid:offering_id>/schedules/", AcademicOfferingScheduleListCreateView.as_view(), name="academic-offering-schedules"),
    path("schedules/<uuid:slot_id>/", AcademicOfferingScheduleDetailView.as_view(), name="academic-offering-schedule-detail"),
    path("offerings/<uuid:offering_id>/grading-policy/", AcademicGradingPolicyView.as_view(), name="academic-grading-policy"),
    path("offerings/<uuid:offering_id>/assessment-components/", AcademicAssessmentComponentListCreateView.as_view(), name="academic-assessment-components"),
    path("offerings/<uuid:offering_id>/grade-entries/", AcademicGradeEntryListCreateView.as_view(), name="academic-grade-entries"),
    path("grade-entries/<uuid:entry_id>/publish/", AcademicGradeEntryPublishView.as_view(), name="academic-grade-entry-publish"),
    path("offerings/<uuid:offering_id>/final-grades/", AcademicFinalGradeListPublishView.as_view(), name="academic-final-grades"),
    path("final-grades/<uuid:grade_id>/revise/", AcademicFinalGradeRevisionView.as_view(), name="academic-final-grade-revise"),
    path("study-plans/", AcademicStudyPlanListCreateView.as_view(), name="academic-study-plan-list"),
    path("study-plans/<uuid:plan_id>/", AcademicStudyPlanDetailView.as_view(), name="academic-study-plan-detail"),
    path("study-plans/<uuid:plan_id>/items/", AcademicStudyPlanItemCreateView.as_view(), name="academic-study-plan-items"),
    path("study-plans/<uuid:plan_id>/items/<uuid:item_id>/", AcademicStudyPlanItemDetailView.as_view(), name="academic-study-plan-item-detail"),
    path("study-plans/<uuid:plan_id>/submit/", AcademicStudyPlanSubmitView.as_view(), name="academic-study-plan-submit"),
    path("<str:resource>/", AcademicResourceListCreateView.as_view(), name="academic-resource-list"),
    path("<str:resource>/<uuid:resource_id>/", AcademicResourceDetailView.as_view(), name="academic-resource-detail"),
]
