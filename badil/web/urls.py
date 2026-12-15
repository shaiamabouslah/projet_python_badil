from django.contrib import admin
from django.urls import path

from badil.web import views

admin.site.site_header = "Badil · administration"
admin.site.site_title = "Badil"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health", views.health),
    path("auth/register", views.register),
    path("auth/login", views.login),
    path("auth/logout", views.logout),
    path("auth/forgot", views.forgot),
    path("auth/reset", views.reset),
    path("me", views.me),
    path("conversations", views.conversations),
    path("conversations/<int:conversation_id>", views.conversation),
    path("conversations/<int:conversation_id>/messages", views.messages),
    path("transcribe", views.transcribe),
    path("pharmacies", views.nearby_places),
]
