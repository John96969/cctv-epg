from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

BEIJING = timezone(timedelta(hours=8))

PLACEHOLDER_DESC = re.compile(r"^(暂无|无节目|无描述|暂无节目描述|节目描述|暂无简介|无简介|暂无内容)")
EPISODE_SUFFIX = re.compile(r"(（\d{1,4}）|\(\d{1,4}\)|第\d{1,4}[集期]|EP\d{1,4}|ep\d{1,4})", re.I)


@dataclass
class Channel:
    id: str
    name: str
    group: str
    aliases: list[str] = field(default_factory=list)


@dataclass
class Programme:
    channel_id: str
    start: datetime
    stop: datetime
    title: str
    desc: str = ""
    category: str = ""
    source: str = ""
    priority: int = 99

    @property
    def duration(self) -> float:
        return max(0.0, (self.stop - self.start).total_seconds())


def parse_time(value: str) -> datetime | None:
    """解析 XMLTV 时间：20261201002700 +0800，也兼容 ISO 格式。"""
    if not value:
        return None
    text = value.strip()
    match = re.match(r"^(\d{14})(?:\s*([+-])(\d{2})(\d{2}))?", text)
    if match:
        stamp, sign, hours, minutes = match.groups()
        tz = BEIJING
        if sign:
            offset = timedelta(hours=int(hours), minutes=int(minutes))
            tz = timezone(-offset if sign == "-" else offset)
        try:
            dt = datetime(
                int(stamp[0:4]), int(stamp[4:6]), int(stamp[6:8]),
                int(stamp[8:10]), int(stamp[10:12]), int(stamp[12:14]),
                tzinfo=tz,
            )
        except ValueError:
            return None
        return dt.astimezone(BEIJING)
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=BEIJING)
        return dt.astimezone(BEIJING)
    except ValueError:
        return None


def format_xmltv(dt: datetime) -> str:
    return dt.astimezone(BEIJING).strftime("%Y%m%d%H%M%S") + " +0800"


def format_stamp(dt: datetime) -> str:
    return dt.astimezone(BEIJING).strftime("%Y%m%d%H%M%S")


def format_human(dt: datetime | None) -> str:
    if dt is None:
        return ""
    return dt.astimezone(BEIJING).strftime("%Y-%m-%d %H:%M")


def format_day(dt: datetime | None) -> str:
    if dt is None:
        return ""
    return dt.astimezone(BEIJING).strftime("%Y-%m-%d")


def now_beijing() -> datetime:
    return datetime.now(BEIJING)


def normalize_name(name: str) -> str:
    text = unicodedata.normalize("NFKC", str(name or "")).strip().lower()
    text = text.replace("＋", "+")
    text = re.sub(r"[\s\-_·.,，。、（）()【】\[\]《》<>:：/\\|'\"]", "", text)
    return text


def strip_episode(title: str) -> str:
    text = unicodedata.normalize("NFKC", str(title or "")).strip()
    return EPISODE_SUFFIX.sub("", text).strip()


def clean_desc(desc: str) -> str:
    text = re.sub(r"\s+", " ", str(desc or "")).strip()
    if not text or PLACEHOLDER_DESC.match(text):
        return ""
    return text


def is_meaningful_desc(title: str, desc: str, min_length: int = 8) -> bool:
    text = clean_desc(desc)
    if not text or len(text) < min_length:
        return False
    title_key = normalize_name(strip_episode(title))
    desc_key = normalize_name(text)
    if not desc_key:
        return False
    if desc_key == title_key:
        return False
    if desc_key.startswith(title_key) and len(desc_key) - len(title_key) < 6:
        return False
    return True


def titles_similar(left: str, right: str) -> bool:
    a = normalize_name(strip_episode(left))
    b = normalize_name(strip_episode(right))
    if not a or not b:
        return False
    if a == b:
        return True
    if a in b or b in a:
        shorter, longer = sorted((len(a), len(b)))
        return shorter / longer >= 0.6
    return False


def overlap_seconds(left: Programme, right: Programme) -> float:
    start = max(left.start, right.start)
    stop = min(left.stop, right.stop)
    return max(0.0, (stop - start).total_seconds())
