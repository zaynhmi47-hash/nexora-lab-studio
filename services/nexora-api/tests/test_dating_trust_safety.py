import pytest
from django.test import override_settings
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.dating_social_professional.models import (
    DatingBlock,
    DatingConversation,
    DatingMatch,
    DatingModerationAppeal,
    DatingMoment,
    DatingReport,
    DatingSafetyAuditEvent,
    DatingProfile,
)
from apps.dating_social_professional.api import BlockView, ReportView
from apps.dating_social_professional.interactions_api import DatingMomentReportView
from apps.dating_social_professional.trust_safety_api import (
    DatingMomentAppealView,
    MyDatingReportsView,
    TrustSafetyAppealsView,
    TrustSafetyReportsView,
)
from apps.identity.models import NexoraUser
from apps.dating_social_professional.conversation_service import DatingConversationService
from apps.dating_social_professional.services import DatingSwipeService, ranked_discovery_for


@pytest.mark.django_db
def test_moderator_can_triage_report_and_every_change_is_audited():
    reporter = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Reporter")
    reported = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Reported")
    moderator = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Moderator")
    report = DatingReport.objects.create(
        reporter=reporter, reported=reported, reason=DatingReport.Reason.SCAM,
        details="Suspicious payment request",
    )
    factory = APIRequestFactory()

    with override_settings(DATING_MOMENT_MODERATOR_USER_IDS=[str(moderator.id)]):
        queue_request = factory.get("/api/v1/dating/moderation/reports/?status=open")
        force_authenticate(queue_request, user=moderator)
        queue = TrustSafetyReportsView.as_view()(queue_request)
        assert queue.status_code == 200
        assert queue.data["items"][0]["id"] == str(report.id)

        update_request = factory.patch(
            f"/api/v1/dating/moderation/reports/{report.id}/",
            {
                "status": "investigating",
                "priority": "high",
                "resolution": "Contacted the reporter",
                "assigned_to_id": str(moderator.id),
            },
            format="json",
        )
        force_authenticate(update_request, user=moderator)
        updated = TrustSafetyReportsView.as_view()(update_request, report_id=report.id)

    assert updated.status_code == 200
    report.refresh_from_db()
    assert report.status == DatingReport.Status.INVESTIGATING
    assert report.priority == DatingReport.Priority.HIGH
    assert report.assigned_to_id == moderator.id
    assert DatingSafetyAuditEvent.objects.filter(
        report=report, actor=moderator, action="report_updated"
    ).exists()


@pytest.mark.django_db
def test_user_can_appeal_rejected_moment_and_moderator_can_accept_appeal():
    author = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Author")
    moderator = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Moderator")
    moment = DatingMoment.objects.create(
        author=author,
        caption="My rejected post",
        moderation_status=DatingMoment.ModerationStatus.REJECTED,
        moderation_reason="Needs context",
    )
    factory = APIRequestFactory()

    appeal_request = factory.post(
        f"/api/v1/dating/moments/{moment.id}/appeal/",
        {"message": "This post does not violate the community rules."},
        format="json",
    )
    force_authenticate(appeal_request, user=author)
    submitted = DatingMomentAppealView.as_view()(appeal_request, moment_id=moment.id)
    assert submitted.status_code == 201
    appeal_id = submitted.data["id"]

    with override_settings(DATING_MOMENT_MODERATOR_USER_IDS=[str(moderator.id)]):
        queue_request = factory.get("/api/v1/dating/moderation/appeals/")
        force_authenticate(queue_request, user=moderator)
        queue = TrustSafetyAppealsView.as_view()(queue_request)
        assert queue.status_code == 200
        assert queue.data["items"][0]["id"] == appeal_id

        review_request = factory.patch(
            f"/api/v1/dating/moderation/appeals/{appeal_id}/",
            {"status": "accepted", "reviewer_note": "Second review confirms the content is allowed."},
            format="json",
        )
        force_authenticate(review_request, user=moderator)
        reviewed = TrustSafetyAppealsView.as_view()(review_request, appeal_id=appeal_id)

    assert reviewed.status_code == 200
    moment.refresh_from_db()
    appeal = DatingModerationAppeal.objects.get(id=appeal_id)
    assert appeal.status == DatingModerationAppeal.Status.ACCEPTED
    assert moment.moderation_status == DatingMoment.ModerationStatus.APPROVED
    assert moment.moderation_reviewed_by_id == moderator.id
    assert DatingSafetyAuditEvent.objects.filter(
        appeal=appeal, actor=moderator, action="appeal_reviewed"
    ).exists()


@pytest.mark.django_db
def test_appeal_is_limited_to_authors_own_rejected_moments():
    author = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Author")
    other = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Other")
    moment = DatingMoment.objects.create(
        author=author, caption="Rejected", moderation_status=DatingMoment.ModerationStatus.REJECTED
    )
    request = APIRequestFactory().post(
        f"/api/v1/dating/moments/{moment.id}/appeal/",
        {"message": "Please review"},
        format="json",
    )
    force_authenticate(request, user=other)
    response = DatingMomentAppealView.as_view()(request, moment_id=moment.id)
    assert response.status_code == 404
    assert DatingModerationAppeal.objects.count() == 0



@pytest.mark.django_db
def test_my_appeals_returns_only_current_users_appeals():
    author = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Appeal author")
    other = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Other author")
    first_moment = DatingMoment.objects.create(
        author=author, caption="Rejected moment",
        moderation_status=DatingMoment.ModerationStatus.REJECTED,
    )
    other_moment = DatingMoment.objects.create(
        author=other, caption="Other rejected moment",
        moderation_status=DatingMoment.ModerationStatus.REJECTED,
    )
    own_appeal = DatingModerationAppeal.objects.create(
        moment=first_moment, appellant=author, message="Please review this decision.",
    )
    DatingModerationAppeal.objects.create(
        moment=other_moment, appellant=other, message="This belongs to another user.",
    )

    request = APIRequestFactory().get("/api/v1/dating/my-appeals/")
    force_authenticate(request, user=author)
    response = DatingMomentAppealView.as_view()(request)

    assert response.status_code == 200
    assert [item["id"] for item in response.data["items"]] == [str(own_appeal.id)]
    assert response.data["items"][0]["moment_id"] == str(first_moment.id)


@pytest.mark.django_db
def test_user_cannot_submit_a_second_appeal_for_same_moment():
    author = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Appeal author")
    moment = DatingMoment.objects.create(
        author=author, caption="Rejected moment",
        moderation_status=DatingMoment.ModerationStatus.REJECTED,
    )
    DatingModerationAppeal.objects.create(
        moment=moment, appellant=author, message="First appeal.",
    )
    request = APIRequestFactory().post(
        f"/api/v1/dating/moments/{moment.id}/appeal/",
        {"message": "A second appeal should be rejected."},
        format="json",
    )
    force_authenticate(request, user=author)
    response = DatingMomentAppealView.as_view()(request, moment_id=moment.id)

    assert response.status_code == 409
    assert DatingModerationAppeal.objects.filter(moment=moment).count() == 1


@pytest.mark.django_db
def test_appeal_rejects_blank_or_overlong_message():
    author = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Appeal author")
    moment = DatingMoment.objects.create(
        author=author, caption="Rejected moment",
        moderation_status=DatingMoment.ModerationStatus.REJECTED,
    )
    for message in ("   ", "short", "x" * 2001):
        request = APIRequestFactory().post(
            f"/api/v1/dating/moments/{moment.id}/appeal/",
            {"message": message},
            format="json",
        )
        force_authenticate(request, user=author)
        response = DatingMomentAppealView.as_view()(request, moment_id=moment.id)
        assert response.status_code == 400
    assert DatingModerationAppeal.objects.count() == 0


@pytest.mark.django_db
def test_member_report_history_is_private_and_excludes_internal_review_notes():
    reporter = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Reporter")
    another_reporter = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Another reporter")
    reported = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Reported")
    own = DatingReport.objects.create(
        reporter=reporter, reported=reported, reason=DatingReport.Reason.HARASSMENT,
        details="Private reporter details", status=DatingReport.Status.INVESTIGATING,
        resolution="Internal moderator note",
    )
    DatingReport.objects.create(
        reporter=another_reporter, reported=reported, reason=DatingReport.Reason.SCAM,
    )
    from apps.dating_social_professional.trust_safety_api import MyDatingReportsView
    request = APIRequestFactory().get("/api/v1/dating/my-reports/")
    force_authenticate(request, user=reporter)
    response = MyDatingReportsView.as_view()(request)

    assert response.status_code == 200
    assert [item["id"] for item in response.data["items"]] == [str(own.id)]
    assert response.data["items"][0]["status"] == DatingReport.Status.INVESTIGATING
    assert "details" not in response.data["items"][0]
    assert "resolution" not in response.data["items"][0]

@pytest.mark.django_db
def test_block_list_is_scoped_to_blocking_account_and_user_can_unblock():
    owner = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Owner")
    blocked_by_owner = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Blocked by owner")
    blocked_by_other = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Blocked by other")
    other = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Other")
    DatingBlock.objects.create(blocker=owner, blocked=blocked_by_owner)
    DatingBlock.objects.create(blocker=other, blocked=blocked_by_other)

    get_request = APIRequestFactory().get("/api/v1/dating/blocks/")
    force_authenticate(get_request, user=owner)
    listed = BlockView.as_view()(get_request)
    assert listed.status_code == 200
    assert [item["user_id"] for item in listed.data["items"]] == [str(blocked_by_owner.id)]

    delete_request = APIRequestFactory().delete(
        f"/api/v1/dating/blocks/?target_user_id={blocked_by_owner.id}"
    )
    force_authenticate(delete_request, user=owner)
    deleted = BlockView.as_view()(delete_request)
    assert deleted.status_code == 200
    assert not DatingBlock.objects.filter(blocker=owner, blocked=blocked_by_owner).exists()
    assert DatingBlock.objects.filter(blocker=other, blocked=blocked_by_other).exists()



@pytest.mark.django_db
def test_report_submitted_from_member_flow_appears_in_private_report_history():
    reporter = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Reporter")
    reported = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Reported")
    factory = APIRequestFactory()

    submit_request = factory.post(
        "/api/v1/dating/reports/",
        {
            "target_user_id": str(reported.id),
            "reason": DatingReport.Reason.IMPERSONATION,
            "details": "This account is impersonating someone.",
        },
        format="json",
    )
    force_authenticate(submit_request, user=reporter)
    submitted = ReportView.as_view()(submit_request)

    assert submitted.status_code == 201
    report = DatingReport.objects.get(id=submitted.data["report_id"])
    assert report.reporter_id == reporter.id
    assert report.reported_id == reported.id

    history_request = factory.get("/api/v1/dating/my-reports/")
    force_authenticate(history_request, user=reporter)
    history = MyDatingReportsView.as_view()(history_request)

    assert history.status_code == 200
    assert [item["id"] for item in history.data["items"]] == [str(report.id)]
    assert history.data["items"][0]["reason"] == DatingReport.Reason.IMPERSONATION
    assert history.data["items"][0]["status"] == DatingReport.Status.OPEN
    assert "details" not in history.data["items"][0]
    assert "resolution" not in history.data["items"][0]



@pytest.mark.django_db
def test_block_deactivates_existing_match_and_conversation_and_unblock_does_not_restore_them():
    actor = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Actor")
    target = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Target")
    match = DatingMatch.objects.create(user_a=actor, user_b=target, active=True)
    conversation = DatingConversation.objects.create(match=match, active=True)

    block_request = APIRequestFactory().post(
        "/api/v1/dating/blocks/",
        {"target_user_id": str(target.id)},
        format="json",
    )
    force_authenticate(block_request, user=actor)
    blocked = BlockView.as_view()(block_request)

    assert blocked.status_code == 200
    match.refresh_from_db()
    conversation.refresh_from_db()
    assert DatingBlock.objects.filter(blocker=actor, blocked=target).exists()
    assert match.active is False
    assert conversation.active is False

    unblock_request = APIRequestFactory().delete(
        f"/api/v1/dating/blocks/?target_user_id={target.id}"
    )
    force_authenticate(unblock_request, user=actor)
    unblocked = BlockView.as_view()(unblock_request)

    assert unblocked.status_code == 200
    assert not DatingBlock.objects.filter(blocker=actor, blocked=target).exists()
    match.refresh_from_db()
    conversation.refresh_from_db()
    assert match.active is False
    assert conversation.active is False



@pytest.mark.django_db
def test_blocked_profiles_are_excluded_from_discovery_in_both_directions_and_cannot_be_swiped():
    from datetime import date

    actor = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Actor")
    blocked_actor = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Blocked actor")
    blocked_target = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Blocked target")
    available = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Available")

    DatingProfile.objects.create(user=actor, display_name="Actor", birth_date=date(1998, 1, 1))
    blocked_actor_profile = DatingProfile.objects.create(
        user=blocked_actor, display_name="Blocked actor", birth_date=date(1998, 1, 1)
    )
    blocked_target_profile = DatingProfile.objects.create(
        user=blocked_target, display_name="Blocked target", birth_date=date(1998, 1, 1)
    )
    available_profile = DatingProfile.objects.create(
        user=available, display_name="Available", birth_date=date(1998, 1, 1)
    )
    DatingBlock.objects.create(blocker=actor, blocked=blocked_actor)
    DatingBlock.objects.create(blocker=blocked_target, blocked=actor)

    candidate_ids = {profile.user_id for _, profile in ranked_discovery_for(actor)}
    assert candidate_ids == {available.id}

    with pytest.raises(ValueError, match="unavailable"):
        DatingSwipeService.record(
            actor=actor, target_profile=blocked_actor_profile, action="like"
        )
    with pytest.raises(ValueError, match="unavailable"):
        DatingSwipeService.record(
            actor=actor, target_profile=blocked_target_profile, action="like"
        )
    swipe, match = DatingSwipeService.record(
        actor=actor, target_profile=available_profile, action="pass"
    )
    assert swipe.target_id == available_profile.id
    assert match is None


@pytest.mark.django_db
def test_unblocking_does_not_reactivate_conversation_or_allow_old_match_to_reopen():
    actor = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Actor")
    target = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Target")
    match = DatingMatch.objects.create(user_a=actor, user_b=target, active=True)
    conversation = DatingConversation.objects.create(match=match, active=True)
    DatingBlock.objects.create(blocker=actor, blocked=target)
    DatingMatch.objects.filter(id=match.id).update(active=False)
    DatingConversation.objects.filter(id=conversation.id).update(active=False)
    DatingBlock.objects.filter(blocker=actor, blocked=target).delete()

    with pytest.raises(ValueError, match="Active match not found"):
        DatingConversationService.get_or_create_for_user(actor=actor, match_id=match.id)
    with pytest.raises(ValueError, match="Conversation not found"):
        DatingConversationService.send(
            actor=actor, conversation_id=conversation.id, body="This should not send"
        )



@pytest.mark.django_db
def test_moment_report_is_visible_in_reporter_history_without_exposing_context_details():
    from datetime import date

    reporter = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Reporter")
    author = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Moment author")
    DatingProfile.objects.create(user=reporter, display_name="Reporter", birth_date=date(1995, 1, 1))
    DatingProfile.objects.create(user=author, display_name="Moment author", birth_date=date(1992, 1, 1))
    moment = DatingMoment.objects.create(
        author=author,
        caption="Public moment",
        visibility=DatingMoment.Visibility.PUBLIC,
        moderation_status=DatingMoment.ModerationStatus.APPROVED,
    )

    submit_request = APIRequestFactory().post(
        f"/api/v1/dating/moments/{moment.id}/report/",
        {"reason": DatingReport.Reason.INAPPROPRIATE, "details": "Context attached to the report"},
        format="json",
    )
    force_authenticate(submit_request, user=reporter)
    submitted = DatingMomentReportView.as_view()(submit_request, moment_id=moment.id)
    assert submitted.status_code == 201

    history_request = APIRequestFactory().get("/api/v1/dating/my-reports/")
    force_authenticate(history_request, user=reporter)
    history = MyDatingReportsView.as_view()(history_request)

    assert history.status_code == 200
    assert len(history.data["items"]) == 1
    assert history.data["items"][0]["id"] == submitted.data["report_id"]
    assert history.data["items"][0]["reason"] == DatingReport.Reason.INAPPROPRIATE
    assert "details" not in history.data["items"][0]
    assert "resolution" not in history.data["items"][0]
