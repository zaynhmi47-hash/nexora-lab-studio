import datetime

import pytest

from apps.dating_social_professional.models import DatingBlock, DatingProfile, DatingSwipe
from apps.dating_social_professional.services import DatingSwipeService, ranked_discovery_for
from apps.dating_social_professional.api import DatingProfileSerializer
from apps.identity.models import NexoraUser


@pytest.mark.django_db
def test_like_is_idempotent_for_same_actor_and_target():
    actor = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Actor")
    target_user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Target")
    target = DatingProfile.objects.create(
        user=target_user,
        display_name="Target",
        birth_date=datetime.date(2000, 1, 1),
    )

    first, first_match = DatingSwipeService.record(
        actor=actor, target_profile=target, action=DatingSwipe.Action.LIKE
    )
    second, second_match = DatingSwipeService.record(
        actor=actor, target_profile=target, action=DatingSwipe.Action.LIKE
    )

    assert first.id == second.id
    assert first_match is None
    assert second_match is None
    assert DatingSwipe.objects.filter(actor=actor, target=target).count() == 1


@pytest.mark.django_db
def test_reciprocal_likes_create_one_match():
    user_a = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="A")
    user_b = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="B")
    profile_a = DatingProfile.objects.create(user=user_a, display_name="A")
    profile_b = DatingProfile.objects.create(user=user_b, display_name="B")

    _, first_match = DatingSwipeService.record(
        actor=user_a, target_profile=profile_b, action=DatingSwipe.Action.LIKE
    )
    _, second_match = DatingSwipeService.record(
        actor=user_b, target_profile=profile_a, action=DatingSwipe.Action.LIKE
    )

    assert first_match is None
    assert second_match is not None
    assert second_match.user_a_id == min(user_a.id, user_b.id)
    assert second_match.user_b_id == max(user_a.id, user_b.id)


@pytest.mark.django_db
def test_user_cannot_swipe_on_own_profile():
    actor = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Actor")
    profile = DatingProfile.objects.create(user=actor, display_name="Actor")

    with pytest.raises(ValueError, match="own profile"):
        DatingSwipeService.record(
            actor=actor, target_profile=profile, action=DatingSwipe.Action.LIKE
        )

@pytest.mark.django_db
def test_block_can_be_listed_and_removed_without_reactivating_old_match():
    from apps.dating_social_professional.models import DatingBlock, DatingMatch
    from apps.dating_social_professional.services import DatingSafetyService

    actor = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Actor")
    target = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Target")
    first, second = sorted((actor.id, target.id), key=str)
    match = DatingMatch.objects.create(user_a_id=first, user_b_id=second, active=True)

    DatingSafetyService.block(actor=actor, target=target)
    match.refresh_from_db()
    assert match.active is False
    assert DatingBlock.objects.filter(blocker=actor, blocked=target).exists()

    removed = DatingSafetyService.unblock(actor=actor, target_id=target.id)
    assert removed is True
    assert not DatingBlock.objects.filter(blocker=actor, blocked=target).exists()
    match.refresh_from_db()
    assert match.active is False

    assert DatingSafetyService.unblock(actor=actor, target_id=target.id) is False


@pytest.mark.django_db
def test_discovery_excludes_profiles_already_swiped_blocked_or_disabled():
    actor = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Actor")
    DatingProfile.objects.create(
        user=actor,
        display_name="Actor",
        birth_date=datetime.date(1995, 6, 1),
    )

    def make_profile(name, *, discovery_enabled=True):
        user = NexoraUser.objects.create(
            status=NexoraUser.Status.ACTIVE,
            display_name=name,
        )
        profile = DatingProfile.objects.create(
            user=user,
            display_name=name,
            birth_date=datetime.date(1998, 6, 1),
            discovery_enabled=discovery_enabled,
        )
        return user, profile

    eligible_user, eligible = make_profile("Eligible")
    _, already_swiped = make_profile("Already swiped")
    blocked_user, blocked = make_profile("Blocked")
    _, disabled = make_profile("Disabled", discovery_enabled=False)

    DatingSwipe.objects.create(
        actor=actor,
        target=already_swiped,
        action=DatingSwipe.Action.PASS,
    )
    DatingBlock.objects.create(blocker=actor, blocked=blocked_user)

    ranked = ranked_discovery_for(actor)

    assert [profile.id for _, profile in ranked] == [eligible.id]
    assert eligible_user.status == NexoraUser.Status.ACTIVE
    assert disabled.id not in {profile.id for _, profile in ranked}


@pytest.mark.django_db
def test_discovery_enforces_both_participants_age_preferences():
    actor = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Actor")
    DatingProfile.objects.create(
        user=actor,
        display_name="Actor",
        birth_date=datetime.date(1995, 6, 1),
        preferred_min_age=25,
        preferred_max_age=35,
    )

    def make_profile(name, birth_date, minimum=18, maximum=99):
        user = NexoraUser.objects.create(
            status=NexoraUser.Status.ACTIVE,
            display_name=name,
        )
        return DatingProfile.objects.create(
            user=user,
            display_name=name,
            birth_date=birth_date,
            preferred_min_age=minimum,
            preferred_max_age=maximum,
        )

    mutual_fit = make_profile("Mutual fit", datetime.date(1998, 6, 1), 25, 40)
    outside_actor_range = make_profile("Outside actor range", datetime.date(1980, 6, 1))
    excludes_actor = make_profile("Excludes actor", datetime.date(1998, 6, 1), 18, 24)

    ranked_ids = {profile.id for _, profile in ranked_discovery_for(actor)}

    assert mutual_fit.id in ranked_ids
    assert outside_actor_range.id not in ranked_ids
    assert excludes_actor.id not in ranked_ids


@pytest.mark.django_db
def test_discovery_does_not_bypass_radius_for_profiles_without_usable_location():
    actor = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Actor")
    DatingProfile.objects.create(
        user=actor, display_name="Actor", birth_date=datetime.date(1995, 6, 1),
        location_city="Kendari", location_latitude="-3.9985",
        location_longitude="122.5129", max_distance_km=50,
    )

    def make_profile(name, *, city="", latitude=None, longitude=None):
        user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name=name)
        return DatingProfile.objects.create(
            user=user, display_name=name, birth_date=datetime.date(1998, 6, 1),
            location_city=city, location_latitude=latitude, location_longitude=longitude,
        )

    same_city_without_coordinates = make_profile("Same city", city=" kendari ")
    unknown_other_city = make_profile("Unknown other city", city="Jakarta")
    outside_radius = make_profile("Outside radius", city="Makassar", latitude="-5.1477", longitude="119.4327")
    ranked_ids = {profile.id for _, profile in ranked_discovery_for(actor)}
    assert same_city_without_coordinates.id in ranked_ids
    assert unknown_other_city.id not in ranked_ids
    assert outside_radius.id not in ranked_ids


@pytest.mark.django_db
def test_profile_serializer_rejects_invalid_distance_preferences():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Profile owner")
    profile = DatingProfile.objects.create(user=user, display_name="Profile owner")
    for distance in (0, -1, 501):
        serializer = DatingProfileSerializer(profile, data={"max_distance_km": distance}, partial=True)
        assert not serializer.is_valid()
        assert "max_distance_km" in serializer.errors
    serializer = DatingProfileSerializer(profile, data={"max_distance_km": 500}, partial=True)
    assert serializer.is_valid(), serializer.errors
