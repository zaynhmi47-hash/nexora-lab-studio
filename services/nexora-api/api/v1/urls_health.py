from django.urls import path

from api.v1.health_profiles import HealthProfileAccessGrantView, HealthProfileDetailView, HealthProfileListCreateView
from api.v1.health_medical_records import MedicalRecordDetailView, MedicalRecordListCreateView

urlpatterns = [
    path("health/profiles/", HealthProfileListCreateView.as_view(), name="health-profile-list-create"),
    path("health/profiles/<uuid:profile_id>/", HealthProfileDetailView.as_view(), name="health-profile-detail"),
    path("health/profiles/<uuid:profile_id>/access-grants/", HealthProfileAccessGrantView.as_view(), name="health-profile-access-grants"),
    path("health/profiles/<uuid:profile_id>/records/", MedicalRecordListCreateView.as_view(), name="health-medical-record-list-create"),
    path("health/profiles/<uuid:profile_id>/records/<uuid:record_id>/", MedicalRecordDetailView.as_view(), name="health-medical-record-detail"),
]
