from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from apps.identity.models import NexoraUser
from apps.nexverse.models import (
    NexverseAuthor,
    NexverseChapter,
    NexverseChapterRevision,
    NexverseWork,
)


@pytest.fixture
def chapter_with_revisions(db):
    creator = NexoraUser.objects.create(
        email="revision-retention@example.test",
        display_name="Revision Retention",
        status=NexoraUser.Status.ACTIVE,
    )
    author = NexverseAuthor.objects.create(
        user=creator, slug="revision-retention-author", pen_name="Retention Author"
    )
    work = NexverseWork.objects.create(
        author=author, slug="revision-retention-work", title="Retention Work"
    )
    chapter = NexverseChapter.objects.create(
        work=work, chapter_number=1, slug="revision-retention-chapter",
        title="Chapter", content="Current chapter",
    )
    now = timezone.now()
    revisions = []
    for index, age_days in enumerate((400, 300, 200, 100, 10)):
        revision = NexverseChapterRevision.objects.create(
            chapter=chapter,
            created_by=creator,
            version_updated_at=now - timedelta(days=age_days),
            title=f"Revision {index}",
            summary="",
            content=f"Revision body {index}",
        )
        NexverseChapterRevision.objects.filter(pk=revision.pk).update(
            created_at=now - timedelta(days=age_days)
        )
        revisions.append(revision)
    return chapter, revisions


@pytest.mark.django_db
def test_revision_retention_defaults_to_dry_run_and_keeps_newest_per_chapter(
    chapter_with_revisions,
):
    chapter, revisions = chapter_with_revisions
    output = StringIO()

    call_command(
        "cleanup_nexverse_chapter_revisions",
        "--retention-days=90",
        "--keep-per-chapter=2",
        stdout=output,
    )

    assert "DRY RUN: 3 chapter revisions" in output.getvalue()
    assert NexverseChapterRevision.objects.active().filter(chapter=chapter).count() == 5
    assert all(revision.deleted_at is None for revision in revisions)


@pytest.mark.django_db
def test_revision_retention_soft_deletes_only_old_revisions_beyond_keep_count(
    chapter_with_revisions,
):
    chapter, revisions = chapter_with_revisions

    call_command(
        "cleanup_nexverse_chapter_revisions",
        "--retention-days=90",
        "--keep-per-chapter=2",
        "--batch-size=2",
        "--execute",
    )

    active_ids = set(
        NexverseChapterRevision.objects.active()
        .filter(chapter=chapter)
        .values_list("id", flat=True)
    )
    deleted_ids = set(
        NexverseChapterRevision.objects.deleted()
        .filter(chapter=chapter)
        .values_list("id", flat=True)
    )
    assert active_ids == {revisions[3].id, revisions[4].id}
    assert deleted_ids == {revisions[0].id, revisions[1].id, revisions[2].id}
    assert NexverseChapterRevision.objects.filter(chapter=chapter).count() == 5


@pytest.mark.django_db
@pytest.mark.parametrize(
    "option",
    ("--retention-days=0", "--keep-per-chapter=0", "--batch-size=0"),
)
def test_revision_retention_rejects_invalid_options(option):
    with pytest.raises(CommandError):
        call_command("cleanup_nexverse_chapter_revisions", option)
