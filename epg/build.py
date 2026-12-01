from __future__ import annotations

import argparse
import gzip
import json
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from epg.common import (
    BEIJING,
    Channel,
    Programme,
    format_day,
    format_human,
    format_stamp,
    format_xmltv,
    now_beijing,
)
from epg.fetch import FetchError, env_proxy, fetch_xml, system_proxy
from epg.merge import merge_all
from epg.parse import ChannelMatcher, load_channels, load_json, parse_xmltv


def write_json(path: Path, payload) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_previous_status(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return {str(item.get("name")): item for item in payload.get("sources", [])}


def build_window(now: datetime, days_back: int, days_forward: int) -> tuple[datetime, datetime]:
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start = today - timedelta(days=max(0, days_back))
    end = today + timedelta(days=max(0, days_forward) + 1)
    return start, end


def channel_report(channel: Channel, programmes: list[Programme], today) -> dict:
    total = len(programmes)
    described = sum(1 for item in programmes if item.desc)
    today_programmes = [item for item in programmes if item.start.date() == today]
    gaps: list[float] = []
    ordered_today = sorted(today_programmes, key=lambda item: item.start)
    for previous, current in zip(ordered_today, ordered_today[1:]):
        gap = (current.start - previous.stop).total_seconds() / 60
        if gap > 1:
            gaps.append(gap)

    if total == 0:
        status = "no_data"
    elif not today_programmes:
        status = "no_today"
    elif gaps:
        status = "gap"
    else:
        status = "ok"

    return {
        "id": channel.id,
        "name": channel.name,
        "group": channel.group,
        "programmes": total,
        "desc": described,
        "desc_rate": round(described * 100 / total, 1) if total else 0.0,
        "today": len(today_programmes),
        "gaps": len(gaps),
        "max_gap": round(max(gaps)) if gaps else 0,
        "first": format_human(programmes[0].start) if programmes else "",
        "last": format_human(programmes[-1].stop) if programmes else "",
        "status": status,
    }


def make_stats(
    channels: list[Channel],
    merged: dict[str, list[Programme]],
    now: datetime,
    window_start: datetime,
    window_end: datetime,
    source_reports: list[dict],
) -> dict:
    today = now.date()
    reports = [channel_report(channel, merged.get(channel.id, []), today) for channel in channels]
    total_programmes = sum(item["programmes"] for item in reports)
    total_desc = sum(item["desc"] for item in reports)
    source_ok = sum(1 for item in source_reports if item.get("ok"))

    groups = []
    for group in sorted({channel.group for channel in channels}):
        group_reports = [item for item in reports if item["group"] == group]
        group_total = sum(item["programmes"] for item in group_reports)
        group_desc = sum(item["desc"] for item in group_reports)
        groups.append(
            {
                "name": group,
                "channels": len(group_reports),
                "with_data": sum(1 for item in group_reports if item["programmes"] > 0),
                "programmes": group_total,
                "desc": group_desc,
                "desc_rate": round(group_desc * 100 / group_total, 1) if group_total else 0.0,
            }
        )

    return {
        "generated_at": format_human(now),
        "generated_at_iso": now.isoformat(),
        "window": {
            "start": format_day(window_start),
            "end": format_day(window_end - timedelta(seconds=1)),
            "start_xmltv": format_xmltv(window_start),
            "end_xmltv": format_xmltv(window_end),
        },
        "totals": {
            "channels_configured": len(channels),
            "channels_with_data": sum(1 for item in reports if item["programmes"] > 0),
            "channels_with_today": sum(1 for item in reports if item["today"] > 0),
            "channels_with_gap": sum(1 for item in reports if item["gaps"] > 0),
            "programmes": total_programmes,
            "desc": total_desc,
            "desc_rate": round(total_desc * 100 / total_programmes, 1) if total_programmes else 0.0,
            "today_programmes": sum(item["today"] for item in reports),
            "sources_ok": source_ok,
            "sources_total": len(source_reports),
        },
        "groups": groups,
        "channels": reports,
        "sources": source_reports,
    }


def write_xmltv(
    path_xml: Path,
    path_gz: Path,
    channels: list[Channel],
    merged: dict[str, list[Programme]],
    now: datetime,
) -> bytes:
    root = ET.Element(
        "tv",
        {
            "generator-info-name": "央视卫视EPG",
            "generator-info-url": "https://github.com/",
            "date": format_xmltv(now),
        },
    )
    for channel in channels:
        node = ET.SubElement(root, "channel", {"id": channel.id})
        name = ET.SubElement(node, "display-name", {"lang": "zh"})
        name.text = channel.name

    for channel in channels:
        for item in merged.get(channel.id, []):
            programme = ET.SubElement(
                root,
                "programme",
                {
                    "start": format_xmltv(item.start),
                    "stop": format_xmltv(item.stop),
                    "channel": channel.id,
                },
            )
            title = ET.SubElement(programme, "title", {"lang": "zh"})
            title.text = item.title
            if item.desc:
                desc = ET.SubElement(programme, "desc", {"lang": "zh"})
                desc.text = item.desc
            if item.category:
                category = ET.SubElement(programme, "category", {"lang": "zh"})
                category.text = item.category

    ET.indent(root, space="  ")
    xml_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    path_xml.write_bytes(xml_bytes)
    with path_gz.open("wb") as handle:
        with gzip.GzipFile(fileobj=handle, mode="wb", mtime=0) as archive:
            archive.write(xml_bytes)
    return xml_bytes


def write_web_data(path: Path, stats: dict, channels: list[Channel], merged: dict[str, list[Programme]], statuses: list[dict]) -> None:
    payload = {
        "generated_at": stats["generated_at"],
        "window": stats["window"],
        "totals": stats["totals"],
        "groups": stats["groups"],
        "sources": statuses,
        "channels": [],
    }
    for channel in channels:
        items = []
        for item in merged.get(channel.id, []):
            entry = {
                "s": format_stamp(item.start),
                "e": format_stamp(item.stop),
                "t": item.title,
            }
            if item.desc:
                entry["d"] = item.desc[:260] + ("…" if len(item.desc) > 260 else "")
            items.append(entry)
        payload["channels"].append(
            {"id": channel.id, "name": channel.name, "group": channel.group, "programmes": items}
        )
    script = "window.EPG_DATA = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n"
    path.write_text(script, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="抓取并合并央视/卫视 EPG，输出 XMLTV 与静态仪表盘数据")
    parser.add_argument("--config-dir", default=str(ROOT / "config"))
    parser.add_argument("--out-dir", default=str(ROOT / "data"))
    parser.add_argument("--days-back", type=int)
    parser.add_argument("--days-forward", type=int)
    parser.add_argument("--proxy", help="HTTP/HTTPS 代理，例如 http://127.0.0.1:10808")
    parser.add_argument("--source", action="append", help="只运行指定源，可重复")
    args = parser.parse_args(argv)

    config_dir = Path(args.config_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    channels = load_channels(config_dir / "channels.json")
    matcher = ChannelMatcher(channels)
    sources_config = load_json(config_dir / "sources.json")
    settings = sources_config.get("settings", {})
    days_back = args.days_back if args.days_back is not None else int(settings.get("days_back", 1))
    days_forward = args.days_forward if args.days_forward is not None else int(settings.get("days_forward", 2))
    desc_min_length = int(settings.get("desc_min_length", 8))
    proxy = (args.proxy or settings.get("proxy") or env_proxy() or "").strip()
    if proxy.lower() == "auto":
        proxy = system_proxy()
        print(f"[代理] 自动使用系统代理: {proxy or '无'}", flush=True)

    now = now_beijing()
    window_start, window_end = build_window(now, days_back, days_forward)
    previous_status = read_previous_status(out_dir / "status.json")

    grouped: dict[str, list[Programme]] = defaultdict(list)
    source_reports: list[dict] = []
    unmatched_payload: dict[str, list[dict]] = {}
    errors: list[str] = []

    for source in sources_config.get("sources", []):
        name = str(source.get("name") or "source")
        if not source.get("enabled", True):
            continue
        if args.source and name not in args.source:
            continue
        priority = int(source.get("priority", 100))
        urls = [str(url) for url in source.get("urls", []) if str(url).strip()]
        if not urls:
            continue

        print(f"[采集] {name} ...", flush=True)
        try:
            xml_bytes, used_url, raw_bytes, elapsed_ms = fetch_xml(
                urls, timeout=int(source.get("timeout", 60)), proxy=proxy
            )
            programmes, report = parse_xmltv(
                xml_bytes,
                matcher,
                name,
                priority,
                window_start,
                window_end,
                desc_min_length,
            )
            for item in programmes:
                grouped[item.channel_id].append(item)
            unmatched_payload[name] = report.pop("unmatched_channels")
            report.update(
                {
                    "ok": True,
                    "url": used_url,
                    "bytes": raw_bytes,
                    "elapsed_ms": elapsed_ms,
                    "last_success": now.isoformat(),
                    "age_hours": 0.0,
                    "note": source.get("note", ""),
                    "error": "",
                }
            )
            source_reports.append(report)
            print(
                f"  -> {report['matched_channels']} 个频道 / {report['matched_programmes']} 条节目"
                f"，原始 {report['total_programmes']} 条，{elapsed_ms} ms",
                flush=True,
            )
        except (FetchError, ValueError, ET.ParseError) as exc:
            errors.append(f"{name}: {exc}")
            previous = previous_status.get(name, {})
            source_reports.append(
                {
                    "source": name,
                    "ok": False,
                    "url": urls[0],
                    "bytes": 0,
                    "elapsed_ms": 0,
                    "last_success": previous.get("last_success", ""),
                    "age_hours": 0.0,
                    "note": source.get("note", ""),
                    "error": str(exc),
                }
            )
            print(f"  -> 失败: {exc}", flush=True)

    if not any(item["ok"] for item in source_reports):
        print("所有数据源都失败，未生成 EPG。", file=sys.stderr)
        write_json(out_dir / "status.json", {"generated_at": format_human(now), "sources": source_reports})
        return 1

    merged = merge_all(grouped, [channel.id for channel in channels])
    stats = make_stats(channels, merged, now, window_start, window_end, source_reports)

    statuses = []
    for item in source_reports:
        last_success = item.get("last_success") or ""
        age = 0.0
        if last_success:
            try:
                parsed = datetime.fromisoformat(last_success)
                age = round((now - parsed.astimezone(BEIJING)).total_seconds() / 3600, 1)
            except ValueError:
                age = 0.0
        statuses.append({**item, "age_hours": age})

    write_json(out_dir / "stats.json", stats)
    write_json(out_dir / "status.json", {"generated_at": format_human(now), "sources": statuses})
    write_json(out_dir / "unmatched.json", unmatched_payload)
    write_xmltv(out_dir / "epg.xml", out_dir / "epg.xml.gz", channels, merged, now)
    write_web_data(out_dir / "data.js", stats, channels, merged, statuses)

    totals = stats["totals"]
    print("", flush=True)
    print("生成完成：", flush=True)
    print(f"  时间范围 : {stats['window']['start']} ~ {stats['window']['end']}", flush=True)
    print(
        f"  频道     : {totals['channels_with_data']}/{totals['channels_configured']} 有数据"
        f"，{totals['channels_with_today']} 个有今日节目",
        flush=True,
    )
    print(
        f"  节目     : {totals['programmes']} 条，描述 {totals['desc']} 条"
        f"（{totals['desc_rate']}%）",
        flush=True,
    )
    print(f"  输出     : {out_dir / 'epg.xml.gz'}", flush=True)
    if errors:
        print("  警告     :", "；".join(errors), file=sys.stderr, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
