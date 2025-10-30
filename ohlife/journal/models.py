"""Data models for the journal application."""

from django.conf import settings
from django.db import models
from django.utils import timezone


class Entry(models.Model):
    """A daily diary entry tied to a specific user and calendar date."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="entries",
    )
    entry_date = models.DateField(help_text="日记对应的日期（用户本地时区）")
    content = models.TextField(help_text="用户回复邮件的正文内容")
    source_email_id = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="用于去重的邮件 Message-ID",
    )
    sent_prompt_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="触发该日记的提醒邮件发送时间",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "entry_date"],
                name="unique_entry_per_user_per_day",
            ),
            models.UniqueConstraint(
                fields=["user", "source_email_id"],
                condition=models.Q(source_email_id__isnull=False),
                name="unique_email_source_per_user",
            ),
        ]
        ordering = ["-entry_date", "-created_at"]
        indexes = [
            models.Index(fields=["user", "entry_date"], name="entry_user_date_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.user} @ {self.entry_date}"


class EmailLog(models.Model):
    """Tracks outgoing reminder emails sent to users."""

    STATUS_QUEUED = "queued"
    STATUS_SENT = "sent"
    STATUS_FAILED = "failed"
    STATUS_SKIPPED = "skipped"

    STATUS_CHOICES = [
        (STATUS_QUEUED, "Queued"),
        (STATUS_SENT, "Sent"),
        (STATUS_FAILED, "Failed"),
        (STATUS_SKIPPED, "Skipped"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="email_logs",
        null=True,
        blank=True,
    )
    message_id = models.CharField(
        max_length=255,
        unique=True,
        help_text="Mailgun 返回的 Message-ID",
    )
    subject = models.CharField(max_length=255)
    to_email = models.EmailField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_QUEUED)
    sent_at = models.DateTimeField(default=timezone.now)
    error = models.TextField(blank=True)
    metadata = models.JSONField(blank=True, null=True, help_text="记录额外的响应或上下文信息")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-sent_at"]
        indexes = [
            models.Index(fields=["user", "sent_at"], name="email_log_user_sent_idx"),
        ]

    def mark_failed(self, error_message: str) -> None:
        """标记邮件发送失败并记录原因。"""

        self.status = self.STATUS_FAILED
        self.error = error_message
        self.save(update_fields=["status", "error", "updated_at"])

    def __str__(self) -> str:
        return f"{self.subject} -> {self.to_email} ({self.status})"
