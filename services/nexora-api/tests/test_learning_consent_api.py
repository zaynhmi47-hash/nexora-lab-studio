import pytest
from rest_framework.test import APIClient

from apps.identity.models import NexoraUser
from apps.organizations.services import OrganizationService
from apps.learning.models import (
    LearningCompetency,
    LearningEvidence,
    LearningEvidenceShareEvent,
    LearningOutcome,
)


@pytest.mark.django_db
def test_owner_can_review_and_revoke_share_history_without_exposing_other_users():
    owner = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="consent-owner@example.com")
    other = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="consent-other@example.com")
    organization = OrganizationService.create_organization(name="Consent History Org", created_by=owner)
    competency = LearningCompetency.objects.create(
        key="consent-competency", title="Consent", domain="professional", is_published=True
    )
    outcome = LearningOutcome.objects.create(
        key="consent-outcome", competency=competency, title="Consent outcome", is_published=True
    )
    evidence = LearningEvidence.objects.create(
        user=owner, outcome=outcome, evidence_type=LearningEvidence.EvidenceType.PROJECT, title="Private evidence"
    )
    client = APIClient()
    client.force_authenticate(user=owner)
    endpoint = "/api/v1/learning/evidence/shares/"
    body = {"evidenceId": str(evidence.id), "organizationId": str(organization.id)}

    shared = client.post(endpoint, body, format="json")
    assert shared.status_code == 201
    share_id = shared.json()["shareId"] if "shareId" in shared.json() else None

    active_history = client.get(endpoint)
    assert active_history.status_code == 200
    assert len(active_history.json()) == 1
    assert active_history.json()[0]["status"] == "active"
    assert [event["action"] for event in active_history.json()[0]["events"]] == ["shared"]

    revoked = client.delete(endpoint, body, format="json")
    assert revoked.status_code == 204
    history = client.get(endpoint)
    assert history.status_code == 200
    assert history.json()[0]["status"] == "revoked"
    assert [event["action"] for event in history.json()[0]["events"]] == ["shared", "revoked"]
    assert LearningEvidenceShareEvent.objects.count() == 2

    client.force_authenticate(user=other)
    assert client.get(endpoint).json() == []
