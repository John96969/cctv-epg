from __future__ import annotations

from epg.common import Programme, overlap_seconds, titles_similar

SAME_START_SECONDS = 120
MAX_OVERLAP_RATIO = 0.45


def _fill_desc(target: Programme, candidate: Programme, allow_title_mismatch: bool = False) -> None:
    if not candidate.desc:
        return
    if not allow_title_mismatch and not titles_similar(target.title, candidate.title):
        return
    if not target.desc:
        target.desc = candidate.desc
    elif len(candidate.desc) > len(target.desc) + 20:
        target.desc = candidate.desc


def merge_channel(programmes: list[Programme]) -> list[Programme]:
    """同一频道的多源节目合并：高优先级源定时间表，低优先级源补描述和补缝隙。"""
    ordered = sorted(programmes, key=lambda item: (item.priority, item.start, item.stop))
    merged: list[Programme] = []

    for candidate in ordered:
        same = None
        for current in merged:
            if abs((current.start - candidate.start).total_seconds()) <= SAME_START_SECONDS:
                same = current
                break
        if same is not None:
            # 同一开始时间基本可确认是同一档节目，标题可能中英/简繁不同，允许按时间对齐补描述
            _fill_desc(same, candidate, allow_title_mismatch=True)
            continue

        overlaps = [
            (overlap_seconds(current, candidate), current)
            for current in merged
            if overlap_seconds(current, candidate) > 0
        ]
        if overlaps:
            ratio = max(overlaps, key=lambda item: item[0])[0] / max(1.0, candidate.duration)
            if ratio > MAX_OVERLAP_RATIO:
                best = max(overlaps, key=lambda item: item[0])[1]
                _fill_desc(best, candidate)
                continue

        if candidate.title and candidate.stop > candidate.start:
            merged.append(candidate)

    merged.sort(key=lambda item: (item.start, item.stop))

    # 处理源数据自身的时间重叠：同一时段的重复条目只保留一条，后续条目起点回裁上一条。
    final: list[Programme] = []
    for item in merged:
        if not final:
            final.append(item)
            continue
        last = final[-1]
        if item.start >= last.stop:
            final.append(item)
            continue
        if abs((item.start - last.start).total_seconds()) <= SAME_START_SECONDS:
            if item.desc and (not last.desc or len(item.desc) > len(last.desc) + 20):
                last.desc = item.desc
            continue
        if (item.start - last.start).total_seconds() >= 60:
            last.stop = item.start
            if last.stop > last.start:
                final.append(item)
            continue
        # 起点几乎相同但时长不同，保留更长的一条
        if item.duration > last.duration:
            final[-1] = item

    for item in final:
        if item.stop <= item.start:
            item.stop = item.start
    return [item for item in final if item.stop > item.start]


def merge_all(grouped: dict[str, list[Programme]], channel_order: list[str]) -> dict[str, list[Programme]]:
    return {
        channel_id: merge_channel(grouped.get(channel_id, []))
        for channel_id in channel_order
    }
