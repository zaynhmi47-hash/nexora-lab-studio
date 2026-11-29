from django.urls import path

from .api import (
    CareerExperienceDetailView,
    CareerExperienceListView,
    CareerProjectDetailView,
    CareerProjectListView,
    CareerProjectShareRevokeView,
    CareerProjectShareView,
    OrganizationCareerSharedProjectsView,
)

urlpatterns = [
    path("experiences/", CareerExperienceListView.as_view(), name="career-experiences"),
    path("experiences/<uuid:experience_id>/", CareerExperienceDetailView.as_view(), name="career-experience-detail"),
    path("projects/", CareerProjectListView.as_view(), name="career-projects"),
    path("projects/<uuid:project_id>/", CareerProjectDetailView.as_view(), name="career-project-detail"),
    path("projects/<uuid:project_id>/shares/", CareerProjectShareView.as_view(), name="career-project-shares"),
    path("projects/<uuid:project_id>/shares/<uuid:grant_id>/", CareerProjectShareRevokeView.as_view(), name="career-project-share-revoke"),
    path("organizations/<uuid:organization_id>/shared-projects/", OrganizationCareerSharedProjectsView.as_view(), name="career-organization-shared-projects"),
]
