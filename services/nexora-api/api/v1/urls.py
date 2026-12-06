from django.urls import include, path

from api.v1.app_state import CurrentAppStateView
from api.v1.health import HealthView, LivenessView, ReadinessView
from api.v1.identity import CurrentIdentityView
from api.v1.health_profiles import HealthProfileAccessGrantView, HealthProfileDetailView, HealthProfileListCreateView
from api.v1.health_medical_records import MedicalRecordDetailView, MedicalRecordListCreateView, MedicalRecordRevisionListView
from api.v1.health_medical_attachments import HealthMedicalRecordAttachmentListCreateView, HealthMedicalAttachmentDownloadView, HealthMedicalAttachmentDetailView
from api.v1.health_vital_measurements import HealthVitalMeasurementAPIView
from api.v1.health_medications import HealthMedicationAPIView, HealthMedicationDetailAPIView, HealthMedicationDoseAPIView
from apps.finance.api.reporting_views import FinanceCategoryBreakdownView
from apps.finance.api.summary_views import FinanceSummaryView
from apps.finance.api.comparison_views import FinancePeriodComparisonView
from apps.finance.api.profit_loss_views import FinanceProfitLossView
from apps.finance.api.budget_summary_views import FinanceBudgetSummaryView
from apps.finance.api.budget_views import FinanceBudgetDetailView, FinanceBudgetListView
from apps.finance.api.goal_views import (
    FinanceGoalContributionDetailView,
    FinanceGoalContributionListView,
    FinanceGoalDetailView,
    FinanceGoalListView,
    FinanceGoalSummaryView,
)
from apps.finance.api.cash_flow_views import FinanceCashFlowView
from apps.finance.api.insights_views import FinanceInsightsView
from apps.finance.api.planning_views import FinancePlanningSummaryView
from apps.finance.api.trend_views import FinanceTrendView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("health/live/", LivenessView.as_view(), name="health-live"),
    path("health/ready/", ReadinessView.as_view(), name="health-ready"),
    path("health/profiles/", HealthProfileListCreateView.as_view(), name="health-profile-list-create"),
    path("health/profiles/<uuid:profile_id>/", HealthProfileDetailView.as_view(), name="health-profile-detail"),
    path("health/profiles/<uuid:profile_id>/access-grants/", HealthProfileAccessGrantView.as_view(), name="health-profile-access-grants"),
    path("health/profiles/<uuid:profile_id>/records/", MedicalRecordListCreateView.as_view(), name="health-medical-record-list-create"),
    path("health/profiles/<uuid:profile_id>/records/<uuid:record_id>/", MedicalRecordDetailView.as_view(), name="health-medical-record-detail"),
    path("health/profiles/<uuid:profile_id>/records/<uuid:record_id>/revisions/", MedicalRecordRevisionListView.as_view(), name="health-medical-record-revisions"),
    path("health/profiles/<uuid:profile_id>/records/<uuid:record_id>/attachments/", HealthMedicalRecordAttachmentListCreateView.as_view(), name="health-medical-record-attachments"),
    path("health/profiles/<uuid:profile_id>/attachments/<uuid:attachment_id>/", HealthMedicalAttachmentDetailView.as_view(), name="health-medical-attachment-detail"),
    path("health/profiles/<uuid:profile_id>/attachments/<uuid:attachment_id>/download/", HealthMedicalAttachmentDownloadView.as_view(), name="health-medical-attachment-download"),
    path("health/profiles/<uuid:profile_id>/vitals/", HealthVitalMeasurementAPIView.as_view(), name="health-vital-measurement-list-create"),
    path("health/profiles/<uuid:profile_id>/medications/", HealthMedicationAPIView.as_view(), name="health-medication-list-create"),
    path("health/profiles/<uuid:profile_id>/medications/<uuid:medication_id>/", HealthMedicationDetailAPIView.as_view(), name="health-medication-detail"),
    path("health/profiles/<uuid:profile_id>/medications/<uuid:medication_id>/doses/", HealthMedicationDoseAPIView.as_view(), name="health-medication-dose-list-create"),
    path("identity/", include("apps.identity.api.urls")),
    path("identity/me/", CurrentIdentityView.as_view(), name="identity-me"),
    path("app-state/", CurrentAppStateView.as_view(), name="app-state"),
    path("learning/", include("apps.learning.urls")),
    path("nexverse/", include("apps.nexverse.urls")),
    path("gamification/", include("apps.gamification.urls")),
    path("quran/", include("apps.quran.urls")),
    path("dhikr/", include("apps.dhikr.urls")),
    path("umrah/", include("apps.umrah.urls")),
    path("profile/", include("apps.profile.urls")),
    path("knowledge/", include("apps.knowledge.urls")),
    path("tajwid/", include("apps.tajwid.urls")),
    path("arabic/", include("apps.arabic.urls")),
    path("fasting/", include("apps.fasting.urls")),
    path("dua/", include("apps.dua.urls")),
    path("calendar/", include("apps.calendar.urls")),
    path("zakat/", include("apps.zakat.urls")),
    path("prayer/", include("apps.prayer.urls")),
    path("qibla/", include("apps.qibla.urls")),
    path("reminders/", include("apps.reminders.urls")),
    path("places/", include("apps.places.urls")),
    path("ramadan/", include("apps.ramadan.urls")),
    path("dating/", include("apps.dating_social_professional.urls")),
    path("search/", include("api.v1.urls_search")),
    path("organizations/", include("api.v1.urls_organizations")),
    path("products/", include("apps.products.api.urls")),
    path("products/", include("apps.capabilities.api.urls_products")),
    path("capabilities/", include("apps.capabilities.api.urls")),
    path("organizations/<uuid:organization_id>/finance/transactions/", include("apps.finance.api.urls")),
    path("organizations/<uuid:organization_id>/finance/budgets/summary/", FinanceBudgetSummaryView.as_view(), name="finance-budget-summary"),
    path("organizations/<uuid:organization_id>/finance/budgets/", FinanceBudgetListView.as_view(), name="finance-budget-list"),
    path("organizations/<uuid:organization_id>/finance/budgets/<uuid:budget_id>/", FinanceBudgetDetailView.as_view(), name="finance-budget-detail"),
    path("organizations/<uuid:organization_id>/finance/goals/summary/", FinanceGoalSummaryView.as_view(), name="finance-goal-summary"),
    path("organizations/<uuid:organization_id>/finance/goals/", FinanceGoalListView.as_view(), name="finance-goal-list"),
    path("organizations/<uuid:organization_id>/finance/goals/<uuid:goal_id>/", FinanceGoalDetailView.as_view(), name="finance-goal-detail"),
    path("organizations/<uuid:organization_id>/finance/goals/<uuid:goal_id>/contributions/", FinanceGoalContributionListView.as_view(), name="finance-goal-contribution-list"),
    path("organizations/<uuid:organization_id>/finance/goals/<uuid:goal_id>/contributions/<uuid:contribution_id>/", FinanceGoalContributionDetailView.as_view(), name="finance-goal-contribution-detail"),
    path("organizations/<uuid:organization_id>/finance/summary/", FinanceSummaryView.as_view(), name="finance-summary"),
    path("organizations/<uuid:organization_id>/finance/reporting/category-breakdown/", FinanceCategoryBreakdownView.as_view(), name="finance-category-breakdown"),
    path("organizations/<uuid:organization_id>/finance/reporting/trend/", FinanceTrendView.as_view(), name="finance-trend"),
    path("organizations/<uuid:organization_id>/finance/reporting/comparison/", FinancePeriodComparisonView.as_view(), name="finance-period-comparison"),
    path("organizations/<uuid:organization_id>/finance/reporting/profit-loss/", FinanceProfitLossView.as_view(), name="finance-profit-loss"),
    path("organizations/<uuid:organization_id>/finance/reporting/cash-flow/", FinanceCashFlowView.as_view(), name="finance-cash-flow"),
    path("organizations/<uuid:organization_id>/finance/reporting/insights/", FinanceInsightsView.as_view(), name="finance-insights"),
]
