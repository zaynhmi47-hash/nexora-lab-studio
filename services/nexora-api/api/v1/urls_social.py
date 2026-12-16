from django.urls import include, path

urlpatterns = [
    path("dating/", include("apps.dating_social_professional.urls")),
]
