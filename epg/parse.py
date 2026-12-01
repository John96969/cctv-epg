from __future__ import annotations

import io
import json
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from pathlib import Path

from epg.common import (
    Channel,
    Programme,
    clean_desc,
    is_meaningful_desc,
    normalize_name,
    parse_time,
)


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_channels(path: Path) -> list[Channel]:
    payload = load_json(path)
    channels: list[Channel] = []
    for item in payload.get("channels", []):
        channels.append(
            Channel(
                id=str(item["id"]).strip(),
                name=str(item.get("name") or item["id"]).strip(),
                group=str(item.get("group") or "").strip(),
                aliases=[str(alias).strip() for alias in item.get("aliases", []) if str(alias).strip()],
            )
        )
    if not channels:
        raise ValueError(f"{path} 中没有频道")
    return channels


class ChannelMatcher:
    SUFFIXES = ("高清", "超清", "标清", "hd", "uhd", "4k", "8k")

    def __init__(self, channels: list[Channel]):
        self.channels = channels
        self.by_key: dict[str, Channel] = {}
        for channel in channels:
            keys = [channel.id, channel.name, *channel.aliases]
            for key in keys:
                normalized = normalize_name(key)
                if not normalized:
                    continue
                existing = self.by_key.get(normalized)
                if existing and existing.id != channel.id:
                    raise ValueError(
                        f"频道别名冲突：{key!r} 同时指向 {existing.id} 和 {channel.id}"
                    )
                self.by_key[normalized] = channel

    def lookup(self, name: str) -> Channel | None:
        key = normalize_name(name)
        if not key:
            return None
        channel = self.by_key.get(key)
        if channel:
            return channel
        for suffix in self.SUFFIXES:
            if key.endswith(suffix):
                candidate = key[: -len(suffix)]
                channel = self.by_key.get(candidate)
                if channel:
                    return channel
        if key.endswith("频道"):
            channel = self.by_key.get(key[:-2])
            if channel:
                return channel
        if key.endswith("电视台"):
            channel = self.by_key.get(key[:-3])
            if channel:
                return channel
        return None


def _text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return "".join(element.itertext()).strip()


def _channel_names(element: ET.Element) -> list[str]:
    names = []
    for child in element.findall("display-name"):
        text = _text(child)
        if text:
            names.append(text)
    return names


def parse_xmltv(
    xml_bytes: bytes,
    matcher: ChannelMatcher,
    source_name: str,
    priority: int,
    window_start: datetime,
    window_end: datetime,
    desc_min_length: int = 8,
) -> tuple[list[Programme], dict]:
    """解析一份 XMLTV，只保留能匹配到配置频道的节目。"""
    source_channels: dict[str, list[str]] = {}
    total_programmes = 0

    with io.BytesIO(xml_bytes) as stream:
        for event, element in ET.iterparse(stream, events=("end",)):
            if element.tag == "channel":
                channel_id = element.get("id") or ""
                source_channels[channel_id] = _channel_names(element) or [channel_id]
                element.clear()

    id_map: dict[str, Channel] = {}
    for channel_id, names in source_channels.items():
        for name in [channel_id, *names]:
            channel = matcher.lookup(name)
            if channel:
                id_map[channel_id] = channel
                break

    programmes: list[Programme] = []
    unmatched: Counter[str] = Counter()

    with io.BytesIO(xml_bytes) as stream:
        for event, element in ET.iterparse(stream, events=("end",)):
            if element.tag != "programme":
                continue
            total_programmes += 1
            channel_id = element.get("channel") or ""
            channel = id_map.get(channel_id) or matcher.lookup(channel_id)
            if channel is None:
                display = source_channels.get(channel_id, [channel_id])[0]
                unmatched[display] += 1
                element.clear()
                continue

            start = parse_time(element.get("start") or "")
            stop = parse_time(element.get("stop") or "")
            title = _text(element.find("title"))
            desc = clean_desc(_text(element.find("desc")))
            category = _text(element.find("category"))

            if not start or not stop or stop <= start or not title:
                element.clear()
                continue
            if stop <= window_start or start >= window_end:
                element.clear()
                continue

            if start < window_start:
                start = window_start
            if stop > window_end:
                stop = window_end

            programmes.append(
                Programme(
                    channel_id=channel.id,
                    start=start,
                    stop=stop,
                    title=title,
                    desc=desc if is_meaningful_desc(title, desc, desc_min_length) else "",
                    category=category,
                    source=source_name,
                    priority=priority,
                )
            )
            element.clear()

    matched_ids = {channel.id for channel in id_map.values()}
    stats = {
        "source": source_name,
        "channels_defined": len(source_channels),
        "matched_channels": len(matched_ids),
        "total_programmes": total_programmes,
        "matched_programmes": len(programmes),
        "unmatched_programmes": int(sum(unmatched.values())),
        "unmatched_channels": [
            {"name": name, "programmes": count}
            for name, count in unmatched.most_common(100)
        ],
    }
    return programmes, stats
