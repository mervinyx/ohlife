"""journal.tasks 相关测试。"""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from ..models import EmailLog, Entry
from ..tasks import MailgunResponse, send_daily_prompt


class SendDailyPromptTests(TestCase):
    @override_settings(MAILGUN_DOMAIN="mg.example.com", MAILGUN_API_KEY="key-123")
    def test_send_daily_prompt_creates_log_and_respects_duplicates(self):
        user = get_user_model().objects.create_user(
            username="carol",
            email="carol@example.com",
            password="pass1234",
        )

        Entry.objects.create(
            user=user,
            entry_date=timezone.localdate() - timedelta(days=365),
            content="一年前的日记",
        )

        with patch("journal.tasks.MailgunClient.send_plain_email") as mock_send:
            mock_send.return_value = MailgunResponse("msg-test", {"id": "msg-test"})
            sent_count = send_daily_prompt()

        self.assertEqual(sent_count, 1)

        email_log = EmailLog.objects.get(user=user)
        self.assertEqual(email_log.status, EmailLog.STATUS_SENT)
        self.assertEqual(email_log.message_id, "msg-test")
        self.assertIn("mailgun", email_log.metadata)

        # 第二次运行应跳过同一用户
        with patch("journal.tasks.MailgunClient.send_plain_email") as mock_send_again:
            mock_send_again.return_value = MailgunResponse("msg-test-2", {"id": "msg-test-2"})
            sent_again = send_daily_prompt()

        self.assertEqual(sent_again, 0)
        mock_send_again.assert_not_called()

        body_text = mock_send.call_args[0][1]
        self.assertIn("一年前的日记", body_text)

