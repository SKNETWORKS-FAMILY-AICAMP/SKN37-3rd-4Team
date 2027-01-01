from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


NotificationType = Literal[
    "inquiry_reply",
    "space_verified",
    "space_rejected",
    "space_rule_updated",
    "space_report",
    "schedule",
    "system",
]


class NotificationItemResponse(BaseModel):
    id: int
    user_id: int
    notif_type: NotificationType = "system"
    title: str
    body: str
    link_type: str | None = None
    link_id: int | None = None
    is_read: bool = False
    created_at: str = ""


class NotificationListResponse(BaseModel):
    total: int
    unread_count: int = 0
    items: list[NotificationItemResponse] = Field(default_factory=list)


class NotificationReadAllResponse(BaseModel):
    updated_count: int = 0
