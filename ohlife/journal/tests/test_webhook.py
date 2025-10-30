"""Mailgun 入站 webhook 测试。"""

import hashlib
import hmac
from typing import Dict

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from ..models import EmailLog, Entry


class MailgunWebhookTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="dave",
            email="dave@example.com",
            password="pass1234",
        )
        self.url = reverse("journal:mailgun-inbound")
        self.signing_key = "signing-key"

    def _build_payload(self, overrides: Dict[str, str]) -> Dict[str, str]:
        timestamp = str(int(timezone.now().timestamp()))
        token = "token-123"
        signature = hmac.new(
            self.signing_key.encode(),
            f"{timestamp}{token}".encode(),
            hashlib.sha256,
        ).hexdigest()

        base = {
            "timestamp": timestamp,
            "token": token,
            "signature": signature,
            "sender": self.user.email,
            "stripped-text": "今天过得不错",
            "Message-Id": "<reply-1>",
        }
        base.update(overrides)
        return base

    @override_settings(MAILGUN_WEBHOOK_SIGNING_KEY="signing-key")
    def test_webhook_creates_entry_and_links_prompt(self):
        prompt_log = EmailLog.objects.create(
            user=self.user,
            message_id="<prompt-1>",
            subject="How was your day?",
            to_email=self.user.email,
            status=EmailLog.STATUS_SENT,
        )

        payload = self._build_payload({"In-Reply-To": "<prompt-1>"})
        response = self.client.post(self.url, data=payload)

        self.assertEqual(response.status_code, 201)

        entry = Entry.objects.get(user=self.user)
        self.assertEqual(entry.content, "今天过得不错")
        self.assertEqual(entry.source_email_id, "<reply-1>")
        self.assertEqual(entry.sent_prompt_at, prompt_log.sent_at)

        prompt_log.refresh_from_db()
        self.assertTrue(prompt_log.metadata.get("entry_linked"))
        self.assertEqual(prompt_log.metadata.get("entry_id"), entry.id)

    @override_settings(MAILGUN_WEBHOOK_SIGNING_KEY="signing-key")
    def test_duplicate_message_returns_200(self):
        payload = self._build_payload({})

        # 首次创建
        resp1 = self.client.post(self.url, data=payload)
        self.assertEqual(resp1.status_code, 201)

        # 再次发送同一 Message-ID 应被判定为重复
        resp2 = self.client.post(self.url, data=payload)
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(resp2.json().get("status"), "duplicate")

    def test_missing_signature_returns_400(self):
        response = self.client.post(self.url, data={"sender": self.user.email})
        self.assertEqual(response.status_code, 400)

