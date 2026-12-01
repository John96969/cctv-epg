from __future__ import annotations

import gzip
import json
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def fail(message: str) -> None:
    print(f"校验失败：{message}", file=sys.stderr)
    raise SystemExit(1)


def main() -> int:
    stats_path = DATA / "stats.json"
    xml_path = DATA / "epg.xml.gz"
    if not stats_path.exists() or not xml_path.exists():
        fail("缺少 data/stats.json 或 data/epg.xml.gz，请先运行 python epg/build.py")

    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    totals = stats.get("totals", {})
    if totals.get("channels_with_data", 0) < 40:
        fail(f"有数据频道过少：{totals.get('channels_with_data')}")
    if totals.get("programmes", 0) < 1000:
        fail(f"节目数过少：{totals.get('programmes')}")
    if totals.get("desc_rate", 0) < 30:
        print(f"警告：描述覆盖率偏低（{totals.get('desc_rate')}%），请检查描述源是否正常。")

    root = ET.fromstring(gzip.decompress(xml_path.read_bytes()))
    channel_ids = {node.get("id") for node in root.findall("channel")}
    programmes = root.findall("programme")
    if not channel_ids:
        fail("XMLTV 中没有 channel")

    duplicate_keys = set()
    seen = set()
    overlaps = 0
    bad_refs = 0
    bad_titles = 0
    by_channel = defaultdict(list)

    for node in programmes:
        channel = node.get("channel")
        if channel not in channel_ids:
            bad_refs += 1
            continue
        start = node.get("start") or ""
        stop = node.get("stop") or ""
        key = (channel, start)
        if key in seen:
            duplicate_keys.add(key)
        seen.add(key)
        if not (node.find("title") is not None and (node.find("title").text or "").strip()):
            bad_titles += 1
        by_channel[channel].append((start, stop))

    for items in by_channel.values():
        items.sort()
        for index in range(1, len(items)):
            if items[index][0] < items[index - 1][1]:
                overlaps += 1

    if bad_refs:
        fail(f"{bad_refs} 条节目引用了不存在的频道")
    if duplicate_keys:
        fail(f"{len(duplicate_keys)} 组同频道同开始时间的重复节目")
    if overlaps:
        fail(f"{overlaps} 处同频道时间重叠")
    if bad_titles:
        fail(f"{bad_titles} 条节目没有标题")

    print(
        "OK: "
        f"{len(channel_ids)} 个频道，{len(programmes)} 条节目，"
        f"描述率 {totals.get('desc_rate')}%，无重复/重叠/坏引用"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
