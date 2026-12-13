from apps.academic.models.classroom import AcademicClassroom
from apps.academic.models.cohort import AcademicCohort
from apps.academic.models.course import AcademicCourse
from apps.academic.models.curriculum import AcademicCurriculumCourse
from apps.academic.models.curriculum_version import AcademicCurriculumVersion
from apps.academic.models.enrollment import AcademicEnrollment
from apps.academic.models.gradebook import (
    AcademicAssessmentComponent, AcademicFinalGrade, AcademicGradeEntry,
    AcademicGradeRevision, AcademicGradingPolicy,
)
from apps.academic.models.grade_scale import AcademicGradeScale, AcademicGradeScaleBand
from apps.academic.models.issued_document import AcademicIssuedDocument
from apps.academic.models.offering import AcademicCourseOffering
from apps.academic.models.prerequisite import AcademicCourseCompletion, AcademicCoursePrerequisite
from apps.academic.models.program import AcademicProgram
from apps.academic.models.graduation import AcademicGraduationPolicy
from apps.academic.models.graduation_decision import AcademicGraduationDecision
from apps.academic.models.graduation_requirements import (
    AcademicGraduationRequirement, AcademicGraduationRequirementEvidence,
)
from apps.academic.models.schedule import AcademicOfferingSchedule
from apps.academic.models.study_plan import AcademicStudyPlan, AcademicStudyPlanItem
from apps.academic.models.term import AcademicTerm
from apps.academic.models.yudisium import AcademicYudisiumCommitteeMember, AcademicYudisiumSession

__all__ = [
    "AcademicClassroom", "AcademicCohort", "AcademicCourse", "AcademicCourseCompletion",
    "AcademicCourseOffering", "AcademicCoursePrerequisite", "AcademicOfferingSchedule",
    "AcademicCurriculumCourse", "AcademicCurriculumVersion", "AcademicEnrollment", "AcademicProgram",
    "AcademicStudyPlan", "AcademicStudyPlanItem", "AcademicTerm",
    "AcademicGradingPolicy", "AcademicAssessmentComponent", "AcademicGradeEntry",
    "AcademicFinalGrade", "AcademicGradeRevision", "AcademicGraduationPolicy", "AcademicGraduationDecision",
    "AcademicGraduationRequirement", "AcademicGraduationRequirementEvidence",
    "AcademicGradeScale", "AcademicGradeScaleBand", "AcademicIssuedDocument",
    "AcademicYudisiumSession", "AcademicYudisiumCommitteeMember",
]
