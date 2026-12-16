from django.urls import path

from apps.finance.api.budget_summary_views import FinanceBudgetSummaryView
from apps.finance.api.budget_views import FinanceBudgetDetailView, FinanceBudgetListView
from apps.finance.api.cash_flow_views import FinanceCashFlowView
from apps.finance.api.comparison_views import FinancePeriodComparisonView
from apps.finance.api.goal_views import (
    FinanceGoalContributionDetailView,
    FinanceGoalContributionListView,
    FinanceGoalDetailView,
    FinanceGoalListView,
    FinanceGoalSummaryView,
)
from apps.finance.api.insights_views import FinanceInsightsView
from apps.finance.api.planning_views import FinancePlanningSummaryView
from apps.finance.api.profit_loss_views import FinanceProfitLossView
from apps.finance.api.reporting_views import FinanceCategoryBreakdownView
from apps.finance.api.summary_views import FinanceSummaryView
from apps.finance.api.trend_views import FinanceTrendView

urlpatterns = [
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
    path("organizations/<uuid:organization_id>/finance/transactions/", __import__("apps.finance.api.urls", fromlist=["urlpatterns"]).__dict__["urlpatterns"][0].callback, name="finance-transaction-list-compat"),
]
