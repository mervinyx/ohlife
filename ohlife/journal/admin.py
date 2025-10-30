"""Admin 配置。"""

from django.contrib import admin

from .models import EmailLog, Entry


@admin.register(Entry)
class EntryAdmin(admin.ModelAdmin):
    list_display = ("user", "entry_date", "sent_prompt_at", "created_at")
    search_fields = ("user__username", "user__email", "content")
    list_filter = ("entry_date",)
    ordering = ("-entry_date", "-created_at")


@admin.register(EmailLog)
class EmailLogAdmin(admin.ModelAdmin):
    list_display = ("user", "subject", "status", "sent_at")
    search_fields = ("user__username", "user__email", "message_id", "to_email")
    list_filter = ("status", "sent_at")
    ordering = ("-sent_at",)
