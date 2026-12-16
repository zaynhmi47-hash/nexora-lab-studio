from django.urls import resolve

import pytest


@pytest.mark.parametrize(
    ("path", "expected_name"),
    [
        ("/api/v1/health/live/", "health-live"),
        ("/api/v1/identity/session/", "identity-session"),
        ("/api/v1/account/", "account-control"),
        ("/api/v1/account/plans/", "subscription-plan-catalog"),
        ("/api/v1/account/subscription/", "account-subscription"),
        ("/api/v1/account/applications/dignity/link/", "account-application-link"),
        ("/api/v1/learning/courses/", "learning-courses"),
        ("/api/v1/nexverse/works/", "nexverse-catalog"),
        ("/api/v1/organizations/00000000-0000-0000-0000-000000000001/finance/transactions/", "finance-transaction-list"),
        ("/api/v1/organizations/00000000-0000-0000-0000-000000000001/finance/budgets/", "finance-budget-list"),
    ],
)
def test_versioned_api_routes_resolve_to_expected_domain_views(path, expected_name):
    assert resolve(path).url_name == expected_name
