from datetime import date, timedelta
from django.utils import timezone
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from math import asin, cos, radians, sin, sqrt

from django.db import IntegrityError, transaction
from django.db.models import Q, Prefetch

from apps.identity.models import NexoraUser

from .models import DatingBlock, DatingConversation, DatingConversationPresence, DatingDatePlan, DatingDatePlanReminder, DatingDevicePresence, DatingMatch, DatingProfile, DatingProfileMedia, DatingReport, DatingSafetyAuditEvent, DatingSwipe
from .notifications.service import DatingNotificationService



def _schedule_conversation_access_revocation(conversation_ids, user_ids):
    """Close realtime access after the safety transaction commits."""
    channel_layer = get_channel_layer()
    if not channel_layer:
        return
    for conversation_id in conversation_ids:
        group_name = f"dating_conversation_{str(conversation_id).replace('-', '')}"
        payload = {"type": "access.revoked", "user_ids": [str(value) for value in user_ids]}
        transaction.on_commit(
            lambda group=group_name, event=payload: async_to_sync(channel_layer.group_send)(group, event)
        )


def suspend_dating_access_for_user(*, user: NexoraUser) -> dict[str, int]:
    """Deactivate active dating relationships when Identity confirms the account is under 18."""
    matches = DatingMatch.objects.filter(active=True).filter(
        Q(user_a=user) | Q(user_b=user)
    )
    participant_ids = set()
    for user_a_id, user_b_id in matches.values_list("user_a_id", "user_b_id"):
        participant_ids.update((user_a_id, user_b_id))
    conversation_ids = list(
        DatingConversation.objects.filter(match__in=matches, active=True).values_list("id", flat=True)
    )
    plan_ids = list(
        DatingDatePlan.objects.filter(match__in=matches)
        .exclude(status__in=[DatingDatePlan.Status.CANCELLED, DatingDatePlan.Status.COMPLETED])
        .values_list("id", flat=True)
    )
    now = timezone.now()
    if plan_ids:
        DatingDatePlan.objects.filter(id__in=plan_ids).update(
            status=DatingDatePlan.Status.CANCELLED,
            cancelled_by=user,
            cancelled_at=now,
            updated_at=now,
        )
        DatingDatePlanReminder.objects.filter(
            date_plan_id__in=plan_ids,
            status__in=[
                DatingDatePlanReminder.Status.PENDING,
                DatingDatePlanReminder.Status.PROCESSING,
                DatingDatePlanReminder.Status.FAILED,
            ],
        ).update(status=DatingDatePlanReminder.Status.CANCELLED, updated_at=now)
    if conversation_ids:
        DatingConversation.objects.filter(id__in=conversation_ids).update(
            active=False, updated_at=now
        )
        DatingConversationPresence.objects.filter(
            conversation_id__in=conversation_ids, active=True
        ).update(active=False, last_seen_at=now, updated_at=now)
        DatingDevicePresence.objects.filter(
            conversation_id__in=conversation_ids, active=True
        ).update(active=False, last_seen_at=now, updated_at=now)
        _schedule_conversation_access_revocation(conversation_ids, participant_ids)
    match_count = matches.update(active=False, updated_at=now)
    return {
        "matches_deactivated": match_count,
        "conversations_deactivated": len(conversation_ids),
        "date_plans_cancelled": len(plan_ids),
    }


class DatingSafetyService:
    @staticmethod
    @transaction.atomic
    def block(*, actor: NexoraUser, target: NexoraUser) -> DatingBlock:
        if actor.id == target.id:
            raise ValueError("A user cannot block themselves.")
        if actor.status != NexoraUser.Status.ACTIVE:
            raise ValueError("This account is unavailable.")
        if target.status != NexoraUser.Status.ACTIVE:
            raise ValueError("This profile is unavailable.")
        block, created = DatingBlock.objects.get_or_create(blocker=actor, blocked=target)
        # Serialize block against message sends and unmatch by taking the same
        # match-row lock before deactivating conversations.
        matches = list(
            DatingMatch.objects.select_for_update()
            .filter(Q(user_a=actor, user_b=target) | Q(user_a=target, user_b=actor))
            .order_by("id")
        )
        match_ids = [match.id for match in matches]
        if match_ids:
            DatingMatch.objects.filter(id__in=match_ids).update(active=False)
        conversations = DatingConversation.objects.filter(match_id__in=match_ids)
        conversation_ids = list(conversations.values_list("id", flat=True))
        conversations.update(active=False)
        _schedule_conversation_access_revocation(conversation_ids, [actor.id, target.id])
        DatingDevicePresence.objects.filter(conversation__in=conversations, active=True).update(active=False, last_seen_at=timezone.now(), updated_at=timezone.now())
        DatingConversationPresence.objects.filter(conversation__in=conversations, active=True).update(active=False)
        if created:
            DatingSafetyAuditEvent.objects.create(
                actor=actor,
                action="user_blocked",
                new_state="blocked",
                metadata={
                    "target_user_id": str(target.id),
                    "match_ids": [str(value) for value in match_ids],
                    "conversation_ids": [str(value) for value in conversation_ids],
                },
            )
        return block

    @staticmethod
    @transaction.atomic
    def unblock(*, actor: NexoraUser, target_id) -> bool:
        if actor.status != NexoraUser.Status.ACTIVE:
            raise ValueError("This account is unavailable.")
        deleted, _ = DatingBlock.objects.filter(blocker=actor, blocked_id=target_id).delete()
        return deleted > 0

    @staticmethod
    @transaction.atomic
    def report(*, actor: NexoraUser, target: NexoraUser, reason: str, details: str = "") -> DatingReport:
        if actor.id == target.id:
            raise ValueError("A user cannot report themselves.")
        if actor.status != NexoraUser.Status.ACTIVE:
            raise ValueError("This account is unavailable.")
        if target.status != NexoraUser.Status.ACTIVE:
            raise ValueError("This profile is unavailable.")
        report = DatingReport.objects.create(reporter=actor, reported=target, reason=reason, details=details)
        DatingSafetyAuditEvent.objects.create(
            actor=actor, report=report, action="report_created",
            new_state=DatingReport.Status.OPEN,
            metadata={"reason": reason},
        )
        return report

    @staticmethod
    @transaction.atomic
    def unmatch(*, actor: NexoraUser, match_id) -> DatingMatch:
        match = DatingMatch.objects.select_for_update().filter(id=match_id).first()
        if not match or actor.id not in {match.user_a_id, match.user_b_id}:
            raise ValueError("Match not found.")
        if actor.status != NexoraUser.Status.ACTIVE:
            raise ValueError("This account is unavailable.")
        was_active = match.active
        conversations = DatingConversation.objects.filter(match=match)
        conversation_ids = list(conversations.values_list("id", flat=True))
        match.active = False
        match.save(update_fields=["active", "updated_at"])
        conversations.update(active=False)
        _schedule_conversation_access_revocation(conversation_ids, [match.user_a_id, match.user_b_id])
        DatingDevicePresence.objects.filter(conversation__in=conversations, active=True).update(active=False, last_seen_at=timezone.now(), updated_at=timezone.now())
        DatingConversationPresence.objects.filter(conversation__in=conversations, active=True).update(active=False)
        if was_active:
            counterpart_id = match.user_b_id if actor.id == match.user_a_id else match.user_a_id
            DatingSafetyAuditEvent.objects.create(
                actor=actor,
                action="match_unmatched",
                previous_state="active",
                new_state="inactive",
                metadata={
                    "match_id": str(match.id),
                    "counterpart_user_id": str(counterpart_id),
                    "conversation_ids": [str(value) for value in conversation_ids],
                },
            )
        return match



class DatingPresenceLifecycleService:
    """Expire stale runtime-scoped sessions and reconcile aggregate presence."""

    @staticmethod
    def expire_stale_sessions(*, now=None, ttl_seconds: int = 55) -> int:
        now = now or timezone.now()
        cutoff = now - timedelta(seconds=ttl_seconds)
        stale = DatingDevicePresence.objects.filter(active=True).filter(
            Q(last_seen_at__lt=cutoff) | Q(last_seen_at__isnull=True)
        )
        affected = list(stale.values_list("user_id", "conversation_id").distinct())
        updated = stale.update(active=False, updated_at=now)
        for user_id, conversation_id in affected:
            still_online = DatingDevicePresence.objects.filter(
                user_id=user_id, conversation_id=conversation_id, active=True,
                last_seen_at__gte=cutoff,
            ).exists()
            DatingConversationPresence.objects.filter(
                user_id=user_id, conversation_id=conversation_id
            ).update(active=still_online, last_seen_at=now, updated_at=now)
        return updated


class DatingSwipeService:
    @staticmethod
    @transaction.atomic
    def record(*, actor: NexoraUser, target_profile: DatingProfile, action: str) -> tuple[DatingSwipe, DatingMatch | None]:
        if actor.status != NexoraUser.Status.ACTIVE:
            raise ValueError("This account is unavailable.")
        if target_profile.user_id == actor.id:
            raise ValueError("A user cannot swipe on their own profile.")
        if target_profile.user.status != NexoraUser.Status.ACTIVE:
            raise ValueError("This profile is unavailable.")
        if not target_profile.discovery_enabled:
            raise ValueError("This profile is unavailable.")
        if DatingBlock.objects.filter(Q(blocker=actor, blocked=target_profile.user) | Q(blocker=target_profile.user, blocked=actor)).exists():
            raise ValueError("This profile is unavailable.")

        swipe, _ = DatingSwipe.objects.get_or_create(
            actor=actor,
            target=target_profile,
            defaults={"action": action},
        )
        if swipe.action != action:
            swipe.action = action
            swipe.save(update_fields=["action", "updated_at"])

        if action != DatingSwipe.Action.LIKE:
            return swipe, None

        reciprocal = DatingSwipe.objects.filter(
            actor=target_profile.user,
            target__user=actor,
            action=DatingSwipe.Action.LIKE,
        ).exists()
        if not reciprocal:
            return swipe, None

        first, second = sorted((actor.id, target_profile.user_id), key=str)
        try:
            with transaction.atomic():
                match, created = DatingMatch.objects.get_or_create(user_a_id=first, user_b_id=second)
                match = DatingMatch.objects.select_for_update().get(pk=match.pk)
                # Re-check safety after acquiring the match lock so a concurrent block
                # cannot be followed by a stale rematch that reactivates the match.
                if DatingBlock.objects.filter(
                    Q(blocker_id=first, blocked_id=second)
                    | Q(blocker_id=second, blocked_id=first)
                ).exists():
                    raise ValueError("This profile is unavailable.")
                reactivated = False
                if not match.active:
                    match.active = True
                    match.save(update_fields=["active", "updated_at"])
                    reactivated = True
                if created or reactivated:
                    DatingNotificationService.create_and_dispatch(
                        recipient_id=actor.id,
                        notification_type="match",
                        title="New match",
                        body="You have a new match.",
                        data={"match_id": str(match.id)},
                    )
                    DatingNotificationService.create_and_dispatch(
                        recipient_id=target_profile.user_id,
                        notification_type="match",
                        title="New match",
                        body="You have a new match.",
                        data={"match_id": str(match.id)},
                    )
        except IntegrityError:
            match = DatingMatch.objects.select_for_update().get(user_a_id=first, user_b_id=second)
        return swipe, match


def _age_on_date(birth_date: date | None, today: date) -> int | None:
    if not birth_date:
        return None
    return today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))


def _age_matches_preference(age: int | None, minimum: int, maximum: int) -> bool:
    return age is None or minimum <= age <= maximum


def _distance_km(first: DatingProfile, second: DatingProfile) -> float | None:
    if first.location_latitude is None or first.location_longitude is None:
        return None
    if second.location_latitude is None or second.location_longitude is None:
        return None
    lat1, lon1 = radians(float(first.location_latitude)), radians(float(first.location_longitude))
    lat2, lon2 = radians(float(second.location_latitude)), radians(float(second.location_longitude))
    dlat, dlon = lat2 - lat1, lon2 - lon1
    haversine = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 6371.0 * 2 * asin(sqrt(haversine))


def _compatibility_score(actor: DatingProfile, candidate: DatingProfile, today: date) -> float:
    score = 0.0

    if actor.relationship_intent and candidate.relationship_intent == actor.relationship_intent:
        score += 30.0

    actor_age = _age_on_date(actor.birth_date, today)
    candidate_age = _age_on_date(candidate.birth_date, today)
    if candidate_age is not None and _age_matches_preference(candidate_age, actor.preferred_min_age, actor.preferred_max_age):
        score += 20.0
    if actor_age is not None and _age_matches_preference(actor_age, candidate.preferred_min_age, candidate.preferred_max_age):
        score += 10.0

    actor_interests = {str(value).strip().casefold() for value in (actor.interests or []) if str(value).strip()}
    candidate_interests = {str(value).strip().casefold() for value in (candidate.interests or []) if str(value).strip()}
    if actor_interests and candidate_interests:
        overlap = len(actor_interests & candidate_interests) / max(1, len(actor_interests | candidate_interests))
        score += 20.0 * overlap

    distance = _distance_km(actor, candidate)
    if distance is not None:
        if distance <= actor.max_distance_km:
            score += 10.0
            if distance <= min(actor.max_distance_km, candidate.max_distance_km):
                score += 5.0
    elif actor.location_city and candidate.location_city and actor.location_city.casefold() == candidate.location_city.casefold():
        score += 15.0

    if actor.education and candidate.education and actor.education.casefold() == candidate.education.casefold():
        score += 2.5
    if actor.occupation and candidate.occupation and actor.occupation.casefold() == candidate.occupation.casefold():
        score += 2.5

    return round(min(score, 100.0), 2)


def _is_discovery_eligible(profile: DatingProfile, today: date) -> bool:
    """Require a minimally complete, adult profile before it can enter Discovery.

    Education, occupation, interests and precise coordinates remain optional.
    A profile photo may be stored as a legacy URL or active managed media.
    """
    age = _age_on_date(profile.birth_date, today)
    if age is None or age < 18:
        return False
    if not profile.display_name.strip() or not profile.bio.strip():
        return False
    if profile.relationship_intent not in DatingProfile.RelationshipIntent.values:
        return False
    active_media = getattr(profile, "_active_media", None)
    has_managed_photo = (
        bool(active_media)
        if active_media is not None
        else DatingProfileMedia.objects.filter(profile=profile, active=True).exists()
    )
    return bool(profile.photo_url.strip()) or has_managed_photo


def _ranked_candidates_for(
    actor: NexoraUser,
    *,
    intent: str | None = None,
    education: str | None = None,
    occupation: str | None = None,
    city: str | None = None,
    interest: str | None = None,
    max_distance_km: int | None = None,
):
    actor_profile = DatingProfile.objects.filter(user=actor).first()
    today = timezone.localdate()
    # Do not expose candidates to accounts that have not established the
    # minimum adult, complete dating profile required by the product.
    if not actor_profile or not _is_discovery_eligible(actor_profile, today):
        return []
    excluded = DatingSwipe.objects.filter(actor=actor).values_list("target_id", flat=True)
    blocked_pairs = DatingBlock.objects.filter(Q(blocker=actor) | Q(blocked=actor)).values_list("blocker_id", "blocked_id")
    blocked_user_ids = {user_id for pair in blocked_pairs for user_id in pair}
    queryset = (
        DatingProfile.objects.filter(discovery_enabled=True)
        .exclude(user=actor)
        .exclude(user_id__in=blocked_user_ids)
        .exclude(id__in=excluded)
        .filter(user__status=NexoraUser.Status.ACTIVE)
    )
    effective_intent = intent or actor_profile.relationship_intent
    if effective_intent:
        queryset = queryset.filter(relationship_intent=effective_intent)
    queryset = queryset.filter(birth_date__isnull=False)
    if education:
        queryset = queryset.filter(education__icontains=education)
    if occupation:
        queryset = queryset.filter(occupation__icontains=occupation)
    if city:
        queryset = queryset.filter(location_city__icontains=city)
    if interest:
        queryset = queryset.filter(interests__icontains=interest)

    candidates = list(
        queryset.select_related("user")
        .prefetch_related(
            Prefetch(
                "media",
                queryset=DatingProfileMedia.objects.filter(active=True).only(
                    "id", "profile_id", "active", "is_primary", "sort_order",
                    "created_at", "url", "storage_key",
                ),
                to_attr="_active_media",
            )
        )
        .only(
            "id", "user_id", "display_name", "birth_date", "bio", "photo_url",
            "relationship_intent", "discovery_enabled", "preferred_min_age", "preferred_max_age",
            "interests", "education", "occupation", "location_city", "location_country",
            "location_latitude", "location_longitude", "max_distance_km", "updated_at",
        )
    )
    ranked = []
    actor_age = _age_on_date(actor_profile.birth_date, today)
    effective_max_distance = max_distance_km if max_distance_km is not None else actor_profile.max_distance_km
    for candidate in candidates:
        if not _is_discovery_eligible(candidate, today):
            continue
        candidate_age = _age_on_date(candidate.birth_date, today)
        if candidate_age is None:
            continue
        if not _age_matches_preference(candidate_age, actor_profile.preferred_min_age, actor_profile.preferred_max_age):
            continue
        if not _age_matches_preference(actor_age, candidate.preferred_min_age, candidate.preferred_max_age):
            continue
        distance = _distance_km(actor_profile, candidate)
        if distance is not None:
            if distance > effective_max_distance:
                continue
        else:
            # Never treat missing coordinates as unlimited distance. Use a
            # coarse same-city fallback; if city is unavailable, omit the
            # candidate rather than collecting or inferring precise location.
            actor_city = actor_profile.location_city.strip().casefold()
            candidate_city = candidate.location_city.strip().casefold()
            if not actor_city or not candidate_city or candidate_city != actor_city:
                continue
        ranked.append((_compatibility_score(actor_profile, candidate, today), candidate))
    ranked.sort(key=lambda pair: (-pair[0], -pair[1].updated_at.timestamp(), str(pair[1].id)))
    return ranked


def ranked_discovery_for(
    actor: NexoraUser,
    *,
    intent: str | None = None,
    education: str | None = None,
    occupation: str | None = None,
    city: str | None = None,
    interest: str | None = None,
    max_distance_km: int | None = None,
):
    return _ranked_candidates_for(
        actor,
        intent=intent,
        education=education,
        occupation=occupation,
        city=city,
        interest=interest,
        max_distance_km=max_distance_km,
    )


def discovery_for(
    actor: NexoraUser,
    limit: int = 20,
    *,
    intent: str | None = None,
    education: str | None = None,
    occupation: str | None = None,
    city: str | None = None,
    interest: str | None = None,
    max_distance_km: int | None = None,
):
    ranked = ranked_discovery_for(
        actor,
        intent=intent,
        education=education,
        occupation=occupation,
        city=city,
        interest=interest,
        max_distance_km=max_distance_km,
    )
    return [candidate for _, candidate in ranked[:limit]]
