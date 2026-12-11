from django.urls import path

from .api import NexverseCatalogView, NexverseChapterContentView, NexversePublishedDocumentView, NexverseWorkDetailView
from .asset_delivery import NexverseCreatorAssetPreviewView
from .moderation_api import (
    NexverseModerationDecisionView,
    NexverseModerationDocumentPreviewView,
    NexverseModerationQueueView,
    NexverseModerationWorkDetailView,
)
from .reader_api import NexverseBookmarkDetailView, NexverseBookmarkListView, NexverseReadingBookmarkDetailView, NexverseReadingBookmarkListCreateView, NexverseReadingProgressDetailView, NexverseReadingProgressListView, NexverseDocumentReadingProgressView, NexverseDocumentPageBookmarkListCreateView, NexverseDocumentPageBookmarkDetailView
from .monetization_api import NexverseChapterOffersView, NexverseEntitlementListView, NexversePurchaseListCreateView
from .earnings_api import NexverseCreatorEarningsView
from .upload_api import (
    NexverseAssetProcessView,
    NexverseResumableUploadChunkView,
    NexverseResumableUploadStartView,
    NexverseResumableUploadStatusView,
    NexverseUploadCancelView,
    NexverseUploadCompleteView,
    NexverseUploadSessionListCreateView,
)
from .manuscript_pipeline import NexverseImportManuscriptChaptersView, NexverseManuscriptExtractView
from .revisions_api import NexverseCreatorChapterRevisionCompareView, NexverseCreatorChapterRevisionView
from .creator_api import (
    NexverseCreatorChapterDetailView,
    NexverseCreatorChapterListView,
    NexverseCreatorChapterOrderView,
    NexverseCreatorChapterPriceView,
    NexverseCreatorProfileView,
    NexverseCreatorWorkDetailView,
    NexverseCreatorWorkListView,
    NexverseSubmitWorkView,
)

urlpatterns = [
    path("works/", NexverseCatalogView.as_view(), name="nexverse-catalog"),
    path("reader/offers/", NexverseChapterOffersView.as_view(), name="nexverse-reader-offers"),
    path("reader/purchases/", NexversePurchaseListCreateView.as_view(), name="nexverse-reader-purchases"),
    path("reader/entitlements/", NexverseEntitlementListView.as_view(), name="nexverse-reader-entitlements"),
    path("reader/bookmarks/", NexverseBookmarkListView.as_view(), name="nexverse-reader-bookmark-list"),
    path("reader/bookmarks/<uuid:work_id>/", NexverseBookmarkDetailView.as_view(), name="nexverse-reader-bookmark-detail"),
    path("reader/progress/", NexverseReadingProgressListView.as_view(), name="nexverse-reader-progress-list"),
    path("reader/documents/<uuid:document_id>/progress/", NexverseDocumentReadingProgressView.as_view(), name="nexverse-reader-document-progress"),
    path("reader/documents/<uuid:document_id>/page-bookmarks/", NexverseDocumentPageBookmarkListCreateView.as_view(), name="nexverse-reader-document-page-bookmarks"),
    path("reader/documents/page-bookmarks/<uuid:bookmark_id>/", NexverseDocumentPageBookmarkDetailView.as_view(), name="nexverse-reader-document-page-bookmark-detail"),
    path("reader/position-bookmarks/", NexverseReadingBookmarkListCreateView.as_view(), name="nexverse-reader-position-bookmark-list-create"),
    path("reader/position-bookmarks/<uuid:bookmark_id>/", NexverseReadingBookmarkDetailView.as_view(), name="nexverse-reader-position-bookmark-detail"),
    path("reader/progress/<uuid:work_id>/", NexverseReadingProgressDetailView.as_view(), name="nexverse-reader-progress-detail"),
    path("works/<slug:work_slug>/", NexverseWorkDetailView.as_view(), name="nexverse-work-detail"),
    path("works/<slug:work_slug>/document/", NexversePublishedDocumentView.as_view(), name="nexverse-published-document"),
    path(
        "works/<slug:work_slug>/chapters/<uuid:chapter_id>/",
        NexverseChapterContentView.as_view(),
        name="nexverse-chapter-content",
    ),
    path("creator/earnings/", NexverseCreatorEarningsView.as_view(), name="nexverse-creator-earnings"),
    path("creator/profile/", NexverseCreatorProfileView.as_view(), name="nexverse-creator-profile"),
    path("creator/works/", NexverseCreatorWorkListView.as_view(), name="nexverse-creator-work-list"),
    path("creator/works/<uuid:work_id>/", NexverseCreatorWorkDetailView.as_view(), name="nexverse-creator-work-detail"),
    path("creator/works/<uuid:work_id>/uploads/", NexverseUploadSessionListCreateView.as_view(), name="nexverse-creator-upload-list-create"),
    path("creator/uploads/<uuid:session_id>/resumable/start/", NexverseResumableUploadStartView.as_view(), name="nexverse-creator-upload-resumable-start"),
    path("creator/uploads/<uuid:session_id>/resumable/status/", NexverseResumableUploadStatusView.as_view(), name="nexverse-creator-upload-resumable-status"),
    path("creator/uploads/<uuid:session_id>/resumable/chunks/", NexverseResumableUploadChunkView.as_view(), name="nexverse-creator-upload-resumable-chunk"),
    path("creator/uploads/<uuid:session_id>/complete/", NexverseUploadCompleteView.as_view(), name="nexverse-creator-upload-complete"),
    path("creator/uploads/<uuid:session_id>/preview/", NexverseCreatorAssetPreviewView.as_view(), name="nexverse-creator-asset-preview"),
    path("creator/uploads/<uuid:session_id>/cancel/", NexverseUploadCancelView.as_view(), name="nexverse-creator-upload-cancel"),
    path("creator/uploads/<uuid:session_id>/process/", NexverseAssetProcessView.as_view(), name="nexverse-creator-upload-process"),
    path("creator/uploads/<uuid:session_id>/extract/", NexverseManuscriptExtractView.as_view(), name="nexverse-creator-manuscript-extract"),
    path("creator/uploads/<uuid:session_id>/chapters/", NexverseImportManuscriptChaptersView.as_view(), name="nexverse-creator-manuscript-chapters"),
    path("creator/works/<uuid:work_id>/chapters/", NexverseCreatorChapterListView.as_view(), name="nexverse-creator-chapter-list"),
    path("creator/works/<uuid:work_id>/chapters/order/", NexverseCreatorChapterOrderView.as_view(), name="nexverse-creator-chapter-order"),
    path("creator/works/<uuid:work_id>/chapters/<uuid:chapter_id>/price/", NexverseCreatorChapterPriceView.as_view(), name="nexverse-creator-chapter-price"),
    path("creator/works/<uuid:work_id>/chapters/<uuid:chapter_id>/", NexverseCreatorChapterDetailView.as_view(), name="nexverse-creator-chapter-detail"),
    path("creator/works/<uuid:work_id>/chapters/<uuid:chapter_id>/revisions/compare/", NexverseCreatorChapterRevisionCompareView.as_view(), name="nexverse-creator-chapter-revision-compare"),
    path("creator/works/<uuid:work_id>/chapters/<uuid:chapter_id>/revisions/", NexverseCreatorChapterRevisionView.as_view(), name="nexverse-creator-chapter-revisions"),
    path("creator/works/<uuid:work_id>/submit/", NexverseSubmitWorkView.as_view(), name="nexverse-creator-submit-work"),
    path("moderation/queue/", NexverseModerationQueueView.as_view(), name="nexverse-moderation-queue"),
    path("moderation/works/<uuid:work_id>/", NexverseModerationWorkDetailView.as_view(), name="nexverse-moderation-work-detail"),
    path("moderation/works/<uuid:work_id>/decision/", NexverseModerationDecisionView.as_view(), name="nexverse-moderation-decision"),
    path("moderation/works/<uuid:work_id>/document-preview/", NexverseModerationDocumentPreviewView.as_view(), name="nexverse-moderation-document-preview"),
]
