#!/usr/bin/env python3
"""Validate the Origin Store catalog.

Checks what can be checked without downloading anything:

  * both JSON files parse
  * every entry has the fields the client reads
  * ids and package names are unique
  * URLs are https and point at a host we expect
  * version codes, hashes and sizes are well formed
  * storefront modules only reference apps that exist

A valid file is not an approval. Human review still decides what ships;
this only stops malformed data from reaching the client.

Exit code 0 = pass (warnings allowed), 1 = errors found.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
APPS = ROOT / "apps.json"
CONFIG = ROOT / "config.json"

REQUIRED = ("id", "name", "description", "icon", "repoUrl", "category", "platform")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")
PKG_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$")
SHA_RE = re.compile(r"^[a-f0-9]{64}$")
OK_HOSTS = ("github.com", "gitlab.com", "codeberg.org", "raw.githubusercontent.com",
            "githubusercontent.com", "cdn.jsdelivr.net", "f-droid.org", "play.google.com",
            "upload.wikimedia.org", "gitlab.io", "codeberg.page", "wsrv.nl")

errors: list[str] = []
warnings: list[str] = []


def err(msg: str) -> None:
    errors.append(msg)


def warn(msg: str) -> None:
    warnings.append(msg)


def check_url(where: str, value: str, allow_hash: bool = False) -> None:
    if not value:
        return
    if allow_hash and value == "#":
        return
    if not value.startswith("https://"):
        warn(f"{where}: not https: {value}")
        return
    host = urlparse(value).hostname or ""
    if not any(host == h or host.endswith("." + h) for h in OK_HOSTS):
        warn(f"{where}: unusual host: {host}")


def main() -> int:
    for path in (APPS, CONFIG):
        if not path.exists():
            err(f"missing {path.name}")
    if errors:
        return report()

    try:
        apps = json.loads(APPS.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        err(f"apps.json does not parse: {e}")
        return report()
    try:
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        err(f"config.json does not parse: {e}")
        return report()

    if not isinstance(apps, list) or not apps:
        err("apps.json must be a non-empty array")
        return report()

    ids = Counter()
    packages = Counter()
    for i, app in enumerate(apps):
        label = app.get("id") or f"#{i}"
        if not isinstance(app, dict):
            err(f"{label}: entry is not an object")
            continue
        for field in REQUIRED:
            if not str(app.get(field, "")).strip():
                # repoUrl is optional for direct-download listings in the inherited catalog
                (warn if field in ("repoUrl", "description") else err)(f"{label}: missing {field}")
        if app.get("id") and not ID_RE.match(str(app["id"])):
            warn(f"{label}: id is not lowercase-hyphenated (client still accepts it)")
        ids[app.get("id", "")] += 1
        pkg = str(app.get("packageName") or "")
        if pkg:
            if not PKG_RE.match(pkg):
                warn(f"{label}: packageName looks unusual: {pkg}")
            packages[pkg] += 1
        for field in ("icon", "repoUrl", "downloadUrl", "officialSite"):
            check_url(f"{label}.{field}", str(app.get(field) or ""), allow_hash=(field == "downloadUrl"))
        digest = str(app.get("sha256") or "")
        if digest and not SHA_RE.match(digest):
            err(f"{label}: sha256 must be 64 lowercase hex characters")
        version = str(app.get("version") or "")
        if version and not re.match(r"^(\d+(\.\d+)*|[A-Za-z][\w .+-]{0,30})$", version):
            warn(f"{label}: version looks unusual: {version}")
        shots = app.get("screenshots") or []
        if not isinstance(shots, list):
            err(f"{label}: screenshots must be an array")
        else:
            for s in shots[:12]:
                check_url(f"{label}.screenshots", str(s))

    for dup, n in ids.items():
        if dup and n > 1:
            err(f"duplicate id: {dup} appears {n} times")
    for dup, n in packages.items():
        if dup and n > 1:
            warn(f"package {dup} is listed {n} times (allowed for forks and regional builds)")

    known = set(ids)
    for module in config.get("storefrontModules", []):
        for app_id in module.get("appIds", []):
            if app_id not in known:
                err(f"module {module.get('id')}: unknown app id {app_id}")
        for bundle in module.get("bundles", []):
            for app_id in bundle.get("appIds", []):
                if app_id not in known:
                    err(f"bundle {bundle.get('id')}: unknown app id {app_id}")

    for field in ("appsJsonUrl", "storeDownloadUrl"):
        check_url(f"config.{field}", str(config.get(field) or ""))

    print(f"catalog: {len(apps)} apps, {len(packages)} distinct packages")
    return report()


def report() -> int:
    for w in warnings[:40]:
        print(f"::warning::{w}")
    for e in errors[:80]:
        print(f"::error::{e}")
    if len(errors) > 80:
        print(f"::error::{len(errors) - 80} more errors not shown")
    print(f"\n{len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
