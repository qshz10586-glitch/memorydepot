"""从上游 tag 自动补全 App 版本 ↔ 数据库版本对照。

数据源：GitHub API 列 tag + jsDelivr 读各 tag 的 AppDatabase.kt（version = N）。
用法：python _scripts/fill_app_versions.py [--write]
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "app_versions.json"
API = "https://api.github.com/repos/rikkahub/rikkahub/tags?per_page=100&page={}"
CDN = ("https://cdn.jsdelivr.net/gh/rikkahub/rikkahub@{tag}"
       "/app/src/main/java/me/rerere/rikkahub/data/db/AppDatabase.kt")
PROXY = "http://127.0.0.1:7910"
HEADERS = {"User-Agent": "Mozilla/5.0 rikka-version-map"}
STABLE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
VERSION = re.compile(r"version\s*=\s*(\d+)")


def _open(url: str, timeout: int = 30) -> bytes:
    last: Exception | None = None
    for proxy in (False, True):
        handler = ({"http": PROXY, "https": PROXY} if proxy else {})
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler(handler)
        )
        try:
            with opener.open(urllib.request.Request(url, headers=HEADERS),
                             timeout=timeout) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise RuntimeError(str(last))


def list_tags() -> list[str]:
    tags: list[str] = []
    for page in range(1, 20):
        data = json.loads(_open(API.format(page)))
        if not data:
            break
        tags.extend(item["name"] for item in data)
        if len(data) < 100:
            break
        time.sleep(0.3)
    return tags


def read_db_version(tag: str) -> int | None:
    url = CDN.format(tag=urllib.parse.quote(tag, safe=""))
    try:
        text = _open(url).decode("utf-8", "ignore")
    except Exception:
        return None
    match = VERSION.search(text)
    return int(match.group(1)) if match else None


def main() -> int:
    write = "--write" in sys.argv
    existing = json.loads(OUT.read_text(encoding="utf-8"))
    points = {p["app_version"]: p["db_version"] for p in existing["points"]}

    tags = list_tags()
    stable = [t for t in tags if STABLE.match(t)]
    stable.sort(key=lambda t: tuple(int(x) for x in STABLE.match(t).groups()))
    print(f"tags={len(tags)} stable={len(stable)}", flush=True)

    mapping: dict[str, int] = dict(points)
    fetched = failed = 0
    from concurrent.futures import ThreadPoolExecutor, as_completed

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(read_db_version, tag): tag for tag in stable}
        done = 0
        for future in as_completed(futures):
            tag = futures[future]
            version = future.result()
            app = tag[1:] if tag.startswith("v") else tag
            if version is None:
                failed += 1
            else:
                fetched += 1
                mapping[app] = version
            done += 1
            if done % 20 == 0 or done == len(stable):
                print(f"  {done}/{len(stable)} ok={fetched} fail={failed}", flush=True)

    by_version: dict[int, list[str]] = {}
    for app, version in mapping.items():
        if version < 8:
            # 工具最低支持 DB8；更早的 0.0.x–0.9.3 不支持，不写进对照表。
            continue
        by_version.setdefault(version, []).append(app)
    for apps in by_version.values():
        apps.sort(key=lambda a: tuple(int(x) for x in STABLE.match("v" + a).groups())
                  if STABLE.match("v" + a) else (999,))

    points_out = [
        {"app_version": app, "db_version": version}
        for version in sorted(by_version)
        for app in by_version[version]
    ]
    document = {
        "verified_on": time.strftime("%Y-%m-%d"),
        "note": "从各 tag 的 AppDatabase.kt 读取 version（GitHub API 列 tag + jsDelivr 抓取）；"
                "只列工具支持的 DB8 及以上；未列出的是抓取失败或非稳定 tag",
        "points": points_out,
    }
    print(f"mapped={len(points_out)} db_versions={len(by_version)} "
          f"fetched={fetched} failed={failed}", flush=True)
    for version in sorted(by_version):
        apps = by_version[version]
        print(f"  DB{version}: {len(apps)} 个  {apps[0]} .. {apps[-1]}", flush=True)

    if write:
        OUT.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
        print("written", OUT, flush=True)
    else:
        print("dry-run（加 --write 写入）", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
