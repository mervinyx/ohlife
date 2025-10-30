"""HTTP 视图，包括 Mailgun 入站 Webhook。"""

from __future__ import annotations

import hashlib
import hmac
import logging
import uuid
from typing import Dict

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import ListView

from .models import EmailLog, Entry
from .utils import resolve_user_timezone

logger = logging.getLogger(__name__)
User = get_user_model()


def _build_signature(signing_key: str, timestamp: str, token: str) -> str:
    secret = signing_key.encode()
    return hmac.new(secret, msg=f"{timestamp}{token}".encode(), digestmod=hashlib.sha256).hexdigest()


def _extract_message_id(payload) -> str:
    return (
        (payload.get("Message-Id") or payload.get("message-id") or "").strip()
    )


@method_decorator(csrf_exempt, name="dispatch")
class MailgunInboundWebhookView(View):
    """接收 Mailgun 入站邮件并保存为日记。"""

    http_method_names = ["post"]

    def post(self, request: HttpRequest, *args, **kwargs):
        form = request.POST

        timestamp = form.get("timestamp")
        token = form.get("token")
        signature = form.get("signature")

        if not (timestamp and token and signature):
            return JsonResponse({"error": "missing signature"}, status=400)

        signing_key = getattr(settings, "MAILGUN_WEBHOOK_SIGNING_KEY", "")
        if not signing_key:
            logger.error("缺少 MAILGUN_WEBHOOK_SIGNING_KEY 配置，无法验证签名")
            return JsonResponse({"error": "server misconfigured"}, status=500)

        expected = _build_signature(signing_key, timestamp, token)
        if not hmac.compare_digest(expected, signature):
            logger.warning("收到签名无效的 Mailgun 请求")
            return JsonResponse({"error": "invalid signature"}, status=400)

        sender = (form.get("sender") or "").strip().lower()
        if not sender:
            return JsonResponse({"error": "missing sender"}, status=400)

        try:
            user = User.objects.get(email__iexact=sender)
        except User.DoesNotExist:
            logger.warning("未找到发送者 %s 对应的用户，忽略", sender)
            return JsonResponse({"status": "ignored"}, status=202)

        body = (form.get("stripped-text") or form.get("body-plain") or "").strip()
        if not body:
            logger.info("用户 %s 的来信正文为空，忽略", user.id)
            return JsonResponse({"status": "ignored"}, status=202)

        now_utc = timezone.now()
        tz = resolve_user_timezone(user)
        entry_date = timezone.localtime(now_utc, tz).date()

        message_id = _extract_message_id(form) or f"inbound-{uuid.uuid4()}"
        reply_ref = (form.get("In-Reply-To") or form.get("in-reply-to") or "").strip()

        if Entry.objects.filter(user=user, source_email_id=message_id).exists():
            logger.info("检测到重复的 Message-ID %s，跳过", message_id)
            return JsonResponse({"status": "duplicate"}, status=200)

        sent_prompt_at = None
        prompt_log = None
        if reply_ref:
            prompt_log = EmailLog.objects.filter(user=user, message_id__iexact=reply_ref).first()
            if prompt_log:
                sent_prompt_at = prompt_log.sent_at

        entry_values: Dict[str, object] = {
            "content": body,
            "source_email_id": message_id,
            "sent_prompt_at": sent_prompt_at,
        }

        entry, created = Entry.objects.update_or_create(
            user=user,
            entry_date=entry_date,
            defaults=entry_values,
        )

        if prompt_log:
            prompt_log.metadata = {
                **(prompt_log.metadata or {}),
                "entry_linked": True,
                "entry_id": entry.id,
            }
            prompt_log.save(update_fields=["metadata", "updated_at"])

        status_code = 201 if created else 200
        response_payload = {
            "status": "stored",
            "created": created,
            "entry_id": entry.id,
        }

        return JsonResponse(response_payload, status=status_code)


class EntryListView(LoginRequiredMixin, ListView):
    """提供按时间倒序排列的个人日记列表。"""

    template_name = "journal/entry_list.html"
    context_object_name = "entries"
    paginate_by = 30

    def get_queryset(self):
        return (
            Entry.objects.filter(user=self.request.user)
            .select_related("user")
            .order_by("-entry_date", "-created_at")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["today"] = timezone.localdate()
        entries = context.get("entries")
        if entries is not None:
            context["has_entries"] = entries.paginator.count > 0 if hasattr(entries, "paginator") else bool(entries)
        return context
