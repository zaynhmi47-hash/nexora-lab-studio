from django.urls import include, path

urlpatterns = [
    path("learning/", include("apps.learning.urls")),
    path("gamification/", include("apps.gamification.urls")),
]
