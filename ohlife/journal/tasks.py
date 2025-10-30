"""Celery tasks and helper routines for daily journal reminders."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

import requests
from celery import shared_task
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .models import EmailLog, Entry
from .utils import resolve_user_timezone

logger = logging.getLogger(__name__)
User = get_user_model()


class MailgunClientError(RuntimeError):
    """Raised when Mailgun 请求失败或配置缺失。"""


@dataclass
class MailgunResponse:
    message_id: str
    raw: dict


class MailgunClient:
    """轻量级 Mailgun API 封装，便于单元测试。"""

    def __init__(self) -> None:
        domain = getattr(settings, "MAILGUN_DOMAIN", "").strip()
        api_key = getattr(settings, "MAILGUN_API_KEY", "").strip()

        if not domain or not api_key:
            raise MailgunClientError("Mailgun 配置缺失：请设置 MAILGUN_DOMAIN 与 MAILGUN_API_KEY")

        self.domain = domain
        self.api_key = api_key
        self.base_url = getattr(settings, "MAILGUN_API_BASE_URL", "https://api.mailgun.net/v3").rstrip("/")
        self.from_email = settings.DEFAULT_FROM_EMAIL
        self.tag = getattr(settings, "MAILGUN_TRACKING_TAG", "ohlife-daily")

    def send_plain_email(self, subject: str, body: str, to_email: str) -> MailgunResponse:
        url = f"{self.base_url}/{self.domain}/messages"
        response = requests.post(
            url,
            auth=("api", self.api_key),
            data={
                "from": self.from_email,
                "to": [to_email],
                "subject": subject,
                "text": body,
                "o:tag": self.tag,
            },
            timeout=10,
        )

        if response.status_code >= 400:
            raise MailgunClientError(
                f"Mailgun API 响应异常（{response.status_code}）: {response.text}"
            )

        try:
            payload = response.json()
        except ValueError as exc:  # pragma: no cover - Mailgun 通常返回 JSON
            raise MailgunClientError("Mailgun 返回内容非 JSON，无法解析") from exc

        message_id = payload.get("id") or f"mailgun-{uuid.uuid4()}"
        return MailgunResponse(message_id=message_id, raw=payload)


def _select_time_capsule_entry(user: User, today: datetime) -> Optional[Entry]:
    """获取一篇“时光胶囊”日记，优先选择一年前的同一天。"""

    target_date = today.date() - timedelta(days=365)
    exact = Entry.objects.filter(user=user, entry_date=target_date).first()
    if exact:
        return exact

    return (
        Entry.objects.filter(user=user, entry_date__lt=today.date())
        .order_by("?")
        .first()
    )


def _build_email_body(user: User, today_local: datetime) -> tuple[str, str, Optional[int]]:
    subject = "今天过得怎么样？"
    header = [
        f"嗨 {user.first_name or user.get_username()},",
        "\n",
        "这是你每天的日记提醒。直接回复此邮件就能记录今日的点滴。",
        "\n",
    ]

    time_capsule = _select_time_capsule_entry(user, today_local)
    capsule_id: Optional[int] = None
    if time_capsule:
        capsule_id = time_capsule.id
        header.extend(
            [
                "--------",
                "\n",
                "去年的今天你写道：",
                "\n",
                time_capsule.content,
                "\n",
                f"写于 {time_capsule.entry_date:%Y-%m-%d}",
                "\n",
            ]
        )

    header.append("--------")
    header.append("\n")
    header.append("期待你的回复！")

    body = "".join(header)
    return subject, body, capsule_id


def _should_skip_user(user: User, local_today: datetime) -> bool:
    if not user.is_active or not user.email:
        return True

    return EmailLog.objects.filter(user=user, sent_at__date=local_today.date()).exists()


def _send_prompt_to_user(user: User, now_utc: datetime) -> bool:
    tz = resolve_user_timezone(user)
    local_now = timezone.localtime(now_utc, tz)

    if _should_skip_user(user, local_now):
        logger.debug("跳过用户 %s 的提醒发送", user.id)
        return False

    try:
        client = MailgunClient()
    except MailgunClientError as exc:
        logger.error("无法实例化 Mailgun 客户端：%s", exc)
        return False

    subject, body, capsule_entry_id = _build_email_body(user, local_now)

    placeholder_message_id = f"pending-{uuid.uuid4()}"
    with transaction.atomic():
        log = EmailLog.objects.create(
            user=user,
            message_id=placeholder_message_id,
            subject=subject,
            to_email=user.email,
            status=EmailLog.STATUS_QUEUED,
            sent_at=now_utc,
            metadata={
                "time_capsule_entry_id": capsule_entry_id,
                "timezone": str(tz),
            },
        )

        try:
            response = client.send_plain_email(subject, body, user.email)
        except MailgunClientError as exc:  # pragma: no cover - 调用外部服务
            log.mark_failed(str(exc))
            logger.exception("向用户 %s 发送提醒失败", user.id)
            return False

        log.message_id = response.message_id
        log.status = EmailLog.STATUS_SENT
        log.metadata = {**(log.metadata or {}), "mailgun": response.raw}
        log.save(update_fields=["message_id", "status", "metadata", "updated_at"])

    return True


@shared_task(name="journal.tasks.send_daily_prompt")
def send_daily_prompt() -> int:
    """遍历所有活跃用户发送日记提醒，返回成功发送数量。"""

    now = timezone.now()
    users = User.objects.filter(is_active=True).exclude(email="")
    sent_count = 0

    for user in users.iterator():
        if _send_prompt_to_user(user, now):
            sent_count += 1

    logger.info("每日提醒任务完成，成功发送 %s 封提醒", sent_count)
    return sent_count

