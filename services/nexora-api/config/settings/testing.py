import os

# Unit/integration tests use an isolated in-memory channel layer; production
# must configure REALTIME_REDIS_URL and never inherits this setting.
os.environ.setdefault("REALTIME_USE_IN_MEMORY", "True")

from .base import *  # noqa: F403

DEBUG = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
