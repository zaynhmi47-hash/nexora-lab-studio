import pytest
from uuid import uuid4

from apps.organizations.models import Organization


@pytest.fixture
def organization(db):
    suffix = uuid4().hex[:8]
    return Organization.objects.create(
        name="Finance Planning " + suffix,
        slug="finance-planning-" + suffix,
    )
