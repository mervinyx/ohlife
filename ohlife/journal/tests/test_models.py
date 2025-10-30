"""journal.models 相关测试。"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone

from ..models import EmailLog, Entry


class EntryModelTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="alice",
            email="alice@example.com",
            password="pass1234",
        )

    def test_single_entry_per_day_enforced(self):
        Entry.objects.create(
            user=self.user,
            entry_date=timezone.localdate(),
            content="first",
        )

        with self.assertRaises(IntegrityError):
            Entry.objects.create(
                user=self.user,
                entry_date=timezone.localdate(),
                content="second",
            )

    def test_unique_source_email_per_user(self):
        Entry.objects.create(
            user=self.user,
            entry_date=timezone.localdate(),
            content="记一次",
            source_email_id="<abc>"
        )

        with self.assertRaises(IntegrityError):
            Entry.objects.create(
                user=self.user,
                entry_date=timezone.localdate() - timedelta(days=1),
                content="来自同一邮件",
                source_email_id="<abc>",
            )


class EmailLogModelTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="bob",
            email="bob@example.com",
            password="pass1234",
        )

    def test_mark_failed_updates_fields(self):
        log = EmailLog.objects.create(
            user=self.user,
            message_id="pending-test",
            subject="test",
            to_email="bob@example.com",
            status=EmailLog.STATUS_QUEUED,
        )

        log.mark_failed("smtp error")

        log.refresh_from_db()
        self.assertEqual(log.status, EmailLog.STATUS_FAILED)
        self.assertEqual(log.error, "smtp error")

