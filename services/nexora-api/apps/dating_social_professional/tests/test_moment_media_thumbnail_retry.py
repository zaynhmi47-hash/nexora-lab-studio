from io import BytesIO
from unittest.mock import patch

from django.db import DatabaseError
from django.test import TestCase
from PIL import Image

from apps.identity.models import NexoraUser
from apps.dating_social_professional.models import DatingMoment, DatingMomentMediaJob
from apps.dating_social_professional.media_processing import DatingMomentMediaProcessor


class RecordingStorage:
    def __init__(self, source):
        self.source = source
        self.uploads = []

    def download(self, _reference):
        return self.source

    def upload(self, request):
        self.uploads.append(request)


class DatingMomentThumbnailRetryTests(TestCase):
    def test_upload_retry_reuses_the_same_deterministic_object_after_database_failure(self):
        user = NexoraUser.objects.create(
            email="moment-thumbnail-retry@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        moment = DatingMoment.objects.create(
            author=user,
            caption="Retry thumbnail safely",
            storage_key="user/retry-source.png",
            media_type=DatingMoment.MediaType.IMAGE,
        )
        job = DatingMomentMediaJob.objects.create(moment=moment)

        source = BytesIO()
        Image.new("RGB", (32, 32), "white").save(source, format="PNG")
        storage = RecordingStorage(source.getvalue())
        processor = DatingMomentMediaProcessor(storage)

        original_save = DatingMoment.save
        failed_once = {"value": False}

        def fail_first_thumbnail_save(instance, *args, **kwargs):
            if instance.pk == moment.pk and not failed_once["value"]:
                failed_once["value"] = True
                raise DatabaseError("simulated database acknowledgement failure")
            return original_save(instance, *args, **kwargs)

        with patch.object(DatingMoment, "save", new=fail_first_thumbnail_save):
            with self.assertRaises(DatabaseError):
                processor.process(job)

            moment.refresh_from_db()
            self.assertEqual(moment.thumbnail_key, "")
            processor.process(job)

        moment.refresh_from_db()
        self.assertEqual(moment.thumbnail_key, f"{moment.pk}.jpg")
        self.assertEqual(len(storage.uploads), 2)
        self.assertEqual(
            storage.uploads[0].reference,
            storage.uploads[1].reference,
        )
        self.assertEqual(
            storage.uploads[0].content,
            storage.uploads[1].content,
        )
        self.assertEqual(
            storage.uploads[0].reference.namespace,
            "dating/moment-thumbnails",
        )
