from django.urls import include, path

urlpatterns = [
    path("nexverse/", include("apps.nexverse.urls")),
    path("profile/", include("apps.profile.urls")),
    path("knowledge/", include("apps.knowledge.urls")),
    path("places/", include("apps.places.urls")),
    path("search/", include("api.v1.urls_search")),
    path("organizations/", include("api.v1.urls_organizations")),
    path("products/", include("apps.products.api.urls")),
    path("products/", include("apps.capabilities.api.urls_products")),
    path("capabilities/", include("apps.capabilities.api.urls")),
]
