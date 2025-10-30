"""journal 应用内的 URL 映射。"""

from django.urls import path
from django.views.generic import RedirectView

from .views import EntryListView, MailgunInboundWebhookView

app_name = "journal"

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="journal.entry-list", permanent=False)),
    path("entries/", EntryListView.as_view(), name="entry-list"),
    path("mailgun/inbound/", MailgunInboundWebhookView.as_view(), name="mailgun-inbound"),
]

