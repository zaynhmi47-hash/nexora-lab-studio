from datetime import date

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from apps.identity.models import NexoraUser
from apps.dating_social_professional.models import DatingProfile, DatingProfileMedia
from apps.dating_social_professional.services import ranked_discovery_for


class DatingDiscoveryEligibilityTests(TestCase):
    def setUp(self):
        self.actor = NexoraUser.objects.create(
            email="discovery-actor@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.actor_profile = DatingProfile.objects.create(
            user=self.actor,
            display_name="Actor",
            birth_date=date(1995, 1, 1),
            bio="A complete profile for discovery.",
            relationship_intent="dating",
            location_city="Jakarta",
            preferred_min_age=18,
            preferred_max_age=99,
            max_distance_km=100,
        )
        DatingProfileMedia.objects.create(
            profile=self.actor_profile,
            url="https://images.example.test/actor.jpg",
            is_primary=True,
        )

    def make_profile(self, email, **overrides):
        user = NexoraUser.objects.create(
            email=email,
            status=NexoraUser.Status.ACTIVE,
        )
        values = {
            "display_name": email.split("@")[0],
            "birth_date": date(1994, 5, 1),
            "bio": "A complete profile for discovery.",
            "relationship_intent": "dating",
            "location_city": "Jakarta",
        }
        with_photo = overrides.pop("with_photo", True)
        values.update(overrides)
        profile = DatingProfile.objects.create(user=user, **values)
        if with_photo:
            DatingProfileMedia.objects.create(
                profile=profile,
                url=f"https://images.example.test/{user.id}.jpg",
                is_primary=True,
            )
        return profile

    def test_discovery_excludes_incomplete_minor_and_missing_birth_date_profiles(self):
        eligible = self.make_profile("eligible@example.test")
        self.make_profile("no-bio@example.test", bio="", with_photo=True)
        self.make_profile("no-photo@example.test", with_photo=False)
        self.make_profile("minor@example.test", birth_date=date(2010, 1, 1))
        self.make_profile("no-birthdate@example.test", birth_date=None)

        results = ranked_discovery_for(self.actor)

        self.assertEqual([profile.id for _, profile in results], [eligible.id])

    def test_missing_coordinates_use_same_city_fallback_without_widening_radius(self):
        same_city = self.make_profile("same-city@example.test", location_city="Jakarta")
        self.make_profile("other-city@example.test", location_city="Bandung")
        self.make_profile("unknown-city@example.test", location_city="")

        results = ranked_discovery_for(self.actor, max_distance_km=5)

        self.assertEqual([profile.id for _, profile in results], [same_city.id])

    def test_underage_identity_cannot_access_day_date_rest_but_can_read_identity_status(self):
        self.actor.birth_date = date(2010, 1, 1)
        self.actor.save(update_fields=["birth_date", "updated_at"])
        self.actor_profile.delete()
        client = APIClient()
        client.force_authenticate(user=self.actor)

        own_profile = client.get("/api/v1/dating/profile/me/")
        discovery_response = client.get("/api/v1/dating/discovery/")
        identity_response = client.get("/api/v1/identity/birth-date/")
        mirrored_profile = DatingProfile.objects.get(user=self.actor)

        self.assertEqual(own_profile.status_code, 200)
        self.assertEqual(own_profile.data["age"], 16)
        self.assertEqual(mirrored_profile.birth_date, date(2010, 1, 1))
        self.assertFalse(mirrored_profile.discovery_enabled)
        self.assertEqual(discovery_response.status_code, 403)
        self.assertIn("18 or older", discovery_response.data["detail"])
        self.assertEqual(identity_response.status_code, 200)

    def test_actor_without_minimum_complete_profile_cannot_browse_discovery(self):
        DatingProfileMedia.objects.filter(profile=self.actor_profile).delete()

        self.assertEqual(ranked_discovery_for(self.actor), [])

    def test_profile_media_rejects_mime_header_that_does_not_match_file_bytes(self):
        client = APIClient()
        client.force_authenticate(user=self.actor)
        upload = SimpleUploadedFile(
            "not-an-image.jpg",
            b"this is not a JPEG image",
            content_type="image/jpeg",
        )

        response = client.post(
            f"/api/v1/dating/profile/{self.actor_profile.id}/media/",
            {"file": upload},
            format="multipart",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("not a valid image", response.data["detail"])

    def test_ineligible_profile_is_hidden_from_detail_and_cannot_be_swiped(self):
        incomplete = self.make_profile("incomplete-detail@example.test", bio="", with_photo=False)
        client = APIClient()
        client.force_authenticate(user=self.actor)

        detail = client.get(f"/api/v1/dating/profile/{incomplete.id}/")
        swipe = client.post(
            "/api/v1/dating/swipes/",
            {"target_profile_id": str(incomplete.id), "action": "like"},
            format="json",
        )

        self.assertEqual(detail.status_code, 404)
        self.assertEqual(swipe.status_code, 404)

    def test_api_cannot_enable_discovery_for_incomplete_profile(self):
        client = APIClient()
        client.force_authenticate(user=self.actor)
        DatingProfileMedia.objects.filter(profile=self.actor_profile).delete()

        response = client.patch(
            "/api/v1/dating/profile/me/",
            {"discovery_enabled": True},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("discovery_enabled", response.data)

    def test_api_allows_discovery_after_profile_meets_minimum_requirements(self):
        client = APIClient()
        client.force_authenticate(user=self.actor)

        response = client.patch(
            "/api/v1/dating/profile/me/",
            {"discovery_enabled": True},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["discovery_enabled"])

    def test_discovery_api_returns_only_eligible_candidates(self):
        eligible = self.make_profile("api-eligible@example.test")
        self.make_profile("api-incomplete@example.test", bio="", with_photo=False)
        client = APIClient()
        client.force_authenticate(user=self.actor)

        response = client.get("/api/v1/dating/discovery/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["id"] for item in response.data["items"]],
            [str(eligible.id)],
        )
        self.assertIsNone(response.data["items"][0]["birth_date"])

    def test_discovery_api_rejects_out_of_range_distance_filter(self):
        client = APIClient()
        client.force_authenticate(user=self.actor)

        response = client.get("/api/v1/dating/discovery/?max_distance_km=501")

        self.assertEqual(response.status_code, 400)
        self.assertIn("max_distance_km", response.data)

    def test_candidate_preferences_must_also_accept_browsing_users_age(self):
        mutually_compatible = self.make_profile(
            "mutually-compatible@example.test",
            preferred_min_age=18,
            preferred_max_age=40,
        )
        rejects_actor = self.make_profile(
            "rejects-actor@example.test",
            preferred_min_age=40,
            preferred_max_age=55,
        )

        results = ranked_discovery_for(self.actor)

        self.assertEqual(
            [profile.id for _, profile in results],
            [mutually_compatible.id],
        )

    def test_distance_filter_uses_coordinates_when_both_profiles_have_them(self):
        from decimal import Decimal

        self.actor_profile.location_latitude = Decimal("0.000000")
        self.actor_profile.location_longitude = Decimal("0.000000")
        self.actor_profile.save(update_fields=["location_latitude", "location_longitude"])
        nearby = self.make_profile(
            "nearby-coordinates@example.test",
            location_latitude=Decimal("0.000000"),
            location_longitude=Decimal("0.020000"),
        )
        self.make_profile(
            "far-coordinates@example.test",
            location_latitude=Decimal("0.000000"),
            location_longitude=Decimal("1.000000"),
        )

        results = ranked_discovery_for(self.actor, max_distance_km=5)

        self.assertEqual([profile.id for _, profile in results], [nearby.id])

    def test_profile_serializer_uses_primary_managed_media_url(self):
        self.actor_profile.photo_url = ""
        self.actor_profile.save(update_fields=["photo_url", "updated_at"])
        DatingProfileMedia.objects.filter(profile=self.actor_profile).delete()
        DatingProfileMedia.objects.create(
            profile=self.actor_profile,
            url="https://images.example.test/non-primary.jpg",
            is_primary=False,
            sort_order=0,
        )
        DatingProfileMedia.objects.create(
            profile=self.actor_profile,
            url="https://images.example.test/primary.jpg",
            is_primary=True,
            sort_order=1,
        )
        client = APIClient()
        client.force_authenticate(user=self.actor)

        response = client.get("/api/v1/dating/profile/me/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["photo_url"],
            "https://images.example.test/primary.jpg",
        )

    def test_profile_api_rejects_unverified_birth_date_change(self):
        client = APIClient()
        client.force_authenticate(user=self.actor)

        response = client.patch(
            "/api/v1/dating/profile/me/",
            {"birth_date": "1996-02-02"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("birth_date", response.data)

    def test_profile_api_accepts_unchanged_birth_date(self):
        client = APIClient()
        client.force_authenticate(user=self.actor)

        response = client.patch(
            "/api/v1/dating/profile/me/",
            {"birth_date": "1995-01-01"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["birth_date"], "1995-01-01")

    def test_public_profile_detail_does_not_expose_exact_birth_date(self):
        candidate = self.make_profile("private-birth-date@example.test")
        client = APIClient()
        client.force_authenticate(user=self.actor)

        response = client.get(f"/api/v1/dating/profile/{candidate.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["birth_date"])
        self.assertIsNotNone(response.data["age"])
