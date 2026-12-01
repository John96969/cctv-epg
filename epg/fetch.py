from __future__ import annotations

import gzip
import os
import time
import urllib.error
import urllib.request


class FetchError(RuntimeError):
    pass


def _download(url: str, timeout: int, opener: urllib.request.OpenerDirector) -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; ChinaEPGBuilder/1.0; +https://github.com/)",
            "Accept": "*/*",
            "Accept-Encoding": "identity",
        },
    )
    with opener.open(request, timeout=timeout) as response:
        return response.read()


def decompress(data: bytes) -> bytes:
    if data[:2] == b"\x1f\x8b":
        try:
            return gzip.decompress(data)
        except OSError as exc:
            raise FetchError(f"gzip 解压失败: {exc}") from exc
    return data


def _make_opener(proxy: str) -> urllib.request.OpenerDirector:
    if proxy:
        handler = urllib.request.ProxyHandler({"http": proxy, "https": proxy})
    else:
        # 默认走直连，避免继承运行环境里无关的代理变量
        handler = urllib.request.ProxyHandler({})
    return urllib.request.build_opener(handler)


def fetch_xml(
    urls: list[str],
    timeout: int = 60,
    retries: int = 2,
    proxy: str = "",
) -> tuple[bytes, str, int, int]:
    """按顺序尝试多个 URL，返回 (xml_bytes, 实际 URL, 原始字节数, 耗时毫秒)。"""
    errors: list[str] = []
    started = time.monotonic()
    opener = _make_opener(proxy)
    for url in urls:
        for attempt in range(1, retries + 1):
            try:
                data = _download(url, timeout, opener)
                xml = decompress(data)
                head = xml[:200].lstrip()
                if not head.startswith(b"<?xml") and b"<tv" not in head:
                    raise FetchError("返回内容不是 XMLTV")
                elapsed = int((time.monotonic() - started) * 1000)
                return xml, url, len(data), elapsed
            except (urllib.error.URLError, TimeoutError, OSError, FetchError) as exc:
                errors.append(f"{url} 第{attempt}次: {exc}")
                if attempt < retries:
                    time.sleep(attempt * 2)
    raise FetchError("；".join(errors[-4:]) if errors else "未知错误")


def env_proxy() -> str:
    return os.environ.get("EPG_PROXY", "").strip()


def system_proxy() -> str:
    """读取 Windows 系统代理；其他平台返回空字符串。"""
    if os.name != "nt":
        return ""
    try:
        import winreg

        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
        )
        enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
        server, _ = winreg.QueryValueEx(key, "ProxyServer")
        if enabled and server:
            if "=" in server:
                parts = dict(item.split("=", 1) for item in server.split(";") if "=" in item)
                server = parts.get("https") or parts.get("http") or ""
            server = str(server).strip()
            if server and "://" not in server:
                server = "http://" + server
            return server
    except (OSError, ValueError, ImportError):
        return ""
    return ""
