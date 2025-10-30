"""共享工具函数。"""

from __future__ import annotations

import logging
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


def resolve_user_timezone(user) -> ZoneInfo:
    """根据用户配置返回时区，若缺失则回退到项目默认值。"""

    tz_name = (
        getattr(user, "preferred_timezone", None)
        or getattr(getattr(user, "profile", None), "timezone", None)
        or settings.TIME_ZONE
    )
    try:
        return ZoneInfo(tz_name)
    except Exception:  # pragma: no cover - 容错处理
        logger.warning("用户 %s 的时区 %s 无效，退回默认设置", getattr(user, "id", "unknown"), tz_name)
        return timezone.get_default_timezone()

