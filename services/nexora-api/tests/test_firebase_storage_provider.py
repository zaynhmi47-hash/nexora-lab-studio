from unittest import TestCase
from unittest.mock import Mock

from google.api_core.exceptions import NotFound

from infrastructure.common.exceptions import ObjectStorageError
from infrastructure.common.types import ObjectReference
from infrastructure.firebase.providers.storage import FirebaseObjectStorageProvider


class FirebaseObjectStorageDeleteTests(TestCase):
    def setUp(self):
        self.reference = ObjectReference(namespace="dating/moments", key="user/photo.jpg")
        self.blob = Mock()
        self.bucket = Mock()
        self.bucket.blob.return_value = self.blob
        self.provider = FirebaseObjectStorageProvider(bucket=self.bucket)

    def test_delete_existing_object(self):
        self.provider.delete(self.reference)

        self.bucket.blob.assert_called_once_with("dating/moments/user/photo.jpg")
        self.blob.delete.assert_called_once_with()

    def test_delete_already_missing_object_is_idempotent(self):
        self.blob.delete.side_effect = NotFound("object does not exist")

        # A retry after storage deletion but before DB acknowledgement is success.
        self.provider.delete(self.reference)

        self.blob.delete.assert_called_once_with()

    def test_delete_transient_provider_error_remains_retryable(self):
        self.blob.delete.side_effect = RuntimeError("storage unavailable")

        with self.assertRaises(ObjectStorageError):
            self.provider.delete(self.reference)
