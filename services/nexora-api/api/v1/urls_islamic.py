from django.urls import include, path

urlpatterns = [
    path("quran/", include("apps.quran.urls")),
    path("dhikr/", include("apps.dhikr.urls")),
    path("umrah/", include("apps.umrah.urls")),
    path("tajwid/", include("apps.tajwid.urls")),
    path("arabic/", include("apps.arabic.urls")),
    path("fasting/", include("apps.fasting.urls")),
    path("dua/", include("apps.dua.urls")),
    path("calendar/", include("apps.calendar.urls")),
    path("zakat/", include("apps.zakat.urls")),
    path("reminders/", include("apps.reminders.urls")),
    path("ramadan/", include("apps.ramadan.urls")),
]
