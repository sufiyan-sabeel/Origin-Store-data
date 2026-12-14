#!/usr/bin/env python3
"""Resolve every catalog listing against its repository and build mirror.json.

Why this exists: the client resolves a listing's release from mirror.json when it is there,
and only falls back to a live API call when it is not. With an empty mirror every listing
depended on a live call, so the catalog was only as reliable as the rate limit.

Two outputs:
  mirror.json              the release data the client reads (schema matches CatalogProcessor)
  diagnostics/report.json  per-listing classification and the reason for it
  diagnostics/SUMMARY.md   the same, for humans

Only installer assets are kept (.apk/.apks/.xapk/.apkm). Nothing is invented: a repo that
answers with no APK asset is reported as external-only, and a repo that 404s is reported as
missing, not skipped silently.

Usage:
  python3 scripts/build_mirror.py --limit 200 --workers 8
  python3 scripts/build_mirror.py --all --workers 8
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APPS = ROOT / "apps.json"
MIRROR = ROOT / "mirror.json"
DIAG = ROOT / "diagnostics"
CACHE = DIAG / "cache"
REPORT = DIAG / "report.json"
SUMMARY = DIAG / "SUMMARY.md"

INSTALLER_EXT = (".apk", ".apks", ".xapk", ".apkm")
REJECT_EXT = (".zip", ".tar.gz", ".sha256", ".txt", ".md", ".json", ".sig", ".asc", ".exe", ".dmg", ".apk.zip")

lock = threading.Lock()


def token() -> str:
    t = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if t:
        return t
    try:
        import subprocess

        return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


TOKEN = token()


def is_installer(name: str, url: str) -> bool:
    leaf = (name or url or "").rsplit("/", 1)[-1].lower()
    if not leaf:
        return False
    if leaf.endswith(REJECT_EXT):
        return False
    return leaf.endswith(INSTALLER_EXT)


def repo_of(app: dict) -> str | None:
    gh = (app.get("githubRepo") or "").strip()
    if gh and "/" in gh:
        return gh.strip("/").lower()
    url = (app.get("repoUrl") or "").strip()
    if "github.com/" in url:
        path = url.split("github.com/", 1)[1].strip("/")
        path = path.removesuffix(".git")
        parts = path.split("/")
        if len(parts) >= 2:
            return f"{parts[0]}/{parts[1]}".lower()
    return None


def other_repo_of(app: dict) -> tuple[str, str, str] | None:
    """(host, path, domain) for a GitLab or Codeberg listing, including ones that only carry a repoUrl."""
    gl = (app.get("gitlabRepo") or "").strip().strip("/")
    if gl and "/" in gl:
        dom = (app.get("gitlabDomain") or "gitlab.com").strip() or "gitlab.com"
        return "gitlab", gl.lower(), dom.lower()
    cb = (app.get("codebergRepo") or "").strip().strip("/")
    if cb and "/" in cb:
        return "codeberg", cb.lower(), "codeberg.org"
    url = (app.get("repoUrl") or "").strip()
    for host, dom in (("gitlab", None), ("codeberg", "codeberg.org")):
        if host == "gitlab" and "gitlab" not in url:
            continue
        if host == "codeberg" and "codeberg.org" not in url:
            continue
        after = url.split("://", 1)[-1]
        parts = after.split("/")
        if len(parts) >= 3:
            domain = parts[0].lower()
            path = "/".join(parts[1:3]).removesuffix(".git").lower()
            if "/" in path:
                return host, path, (dom or domain)
    return None


def host_of(app: dict) -> str:
    url = (app.get("repoUrl") or "").lower()
    if app.get("gitlabRepo") or "gitlab" in url:
        return "gitlab"
    if app.get("codebergRepo") or "codeberg" in url:
        return "codeberg"
    if repo_of(app):
        return "github"
    if (app.get("downloadUrl") or "#") not in ("", "#"):
        return "direct"
    return "none"


def fetch(repo: str) -> tuple[str, list | None, str]:
    """Returns (repo, releases, status) where status is ok|missing|ratelimit|error|empty."""
    cached = CACHE / (repo.replace("/", "__") + ".json")
    if cached.exists():
        try:
            data = json.loads(cached.read_text())
            return repo, data, "ok" if data else "empty"
        except Exception:
            pass
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases?per_page=10",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "OriginStore-Catalog",
            **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read())
        CACHE.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps(data))
        return repo, data, "ok" if data else "empty"
    except urllib.error.HTTPError as e:
        if e.code == 404:
            CACHE.mkdir(parents=True, exist_ok=True)
            cached.write_text("[]")
            return repo, [], "missing"
        if e.code in (403, 429):
            return repo, None, "ratelimit"
        return repo, None, f"error{e.code}"
    except Exception:
        return repo, None, "error"


def fetch_other(host: str, path: str, domain: str = "gitlab.com") -> tuple[str, list | None, str]:
    """GitLab and Codeberg (Gitea) releases, normalised to the same shape GitHub returns."""
    key = f"{host}::{domain}::{path}".lower()
    cached = CACHE / (key.replace("/", "__").replace("::", "__") + ".json")
    if cached.exists():
        try:
            data = json.loads(cached.read_text())
            return key, data, "ok" if data else "empty"
        except Exception:
            pass
    if host == "gitlab":
        url = f"https://{domain}/api/v4/projects/{path.replace('/', '%2F')}/releases?per_page=10"
    else:
        url = f"https://codeberg.org/api/v1/repos/{path}/releases?per_page=10"
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "OriginStore-Catalog"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = json.loads(r.read())
        data = []
        for rel in raw or []:
            assets = []
            if host == "gitlab":
                for link in (rel.get("assets") or {}).get("links") or []:
                    assets.append({"name": link.get("name") or "", "browser_download_url": link.get("url") or "", "size": None, "download_count": 0, "id": None, "updated_at": rel.get("released_at")})
                for src in rel.get("sources") or []:
                    assets.append({"name": src.get("format") or "", "browser_download_url": src.get("url") or "", "size": None, "download_count": 0, "id": None, "updated_at": rel.get("released_at")})
                data.append({"id": None, "tag_name": rel.get("tag_name") or "", "name": rel.get("name") or "", "prerelease": bool(rel.get("upcoming_release")), "published_at": rel.get("released_at") or rel.get("created_at") or "", "assets": assets})
            else:
                for a in rel.get("assets") or []:
                    assets.append({"name": a.get("name") or "", "browser_download_url": a.get("browser_download_url") or "", "size": a.get("size"), "download_count": a.get("download_count", 0), "id": a.get("id"), "updated_at": a.get("updated_at")})
                data.append({"id": rel.get("id"), "tag_name": rel.get("tag_name") or "", "name": rel.get("name") or "", "prerelease": bool(rel.get("prerelease")), "published_at": rel.get("published_at") or rel.get("created_at") or "", "assets": assets})
        CACHE.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps(data))
        return key, data, "ok" if data else "empty"
    except urllib.error.HTTPError as e:
        CACHE.mkdir(parents=True, exist_ok=True)
        if e.code == 404:
            cached.write_text("[]")
            return key, [], "missing"
        return key, None, f"error{e.code}"
    except Exception:
        return key, None, "error"


def to_client_release(r: dict) -> dict | None:
    assets = []
    for a in r.get("assets") or []:
        n = a.get("name") or ""
        u = a.get("browser_download_url") or ""
        if not is_installer(n, u):
            continue
        assets.append(
            {
                "name": n,
                "browser_download_url": u,
                "size": a.get("size"),
                "download_count": a.get("download_count", 0),
                "id": a.get("id"),
                "updated_at": a.get("updated_at"),
            }
        )
    if not assets:
        return None
    return {
        "id": r.get("id"),
        "tag_name": r.get("tag_name") or "",
        "name": r.get("name") or "",
        "prerelease": bool(r.get("prerelease")),
        "published_at": r.get("published_at") or r.get("created_at") or "",
        "assets": assets,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="resolve at most N repos this run")
    ap.add_argument("--all", action="store_true", help="resolve every repo (implies no limit)")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    apps = json.loads(APPS.read_text(encoding="utf-8"))
    DIAG.mkdir(parents=True, exist_ok=True)

    repos: list[str] = []
    seen = set()
    others: list[tuple[str, str, str]] = []
    seen_other = set()
    for a in apps:
        r = repo_of(a)
        if r and r not in seen:
            seen.add(r)
            repos.append(r)
        gh = (a.get("githubRepo") or "").strip()
        if not gh:
            o = other_repo_of(a)
            if o and o not in seen_other:
                seen_other.add(o); others.append(o)

    # resume: only fetch repos with no cache yet
    pending = [r for r in repos if not (CACHE / (r.replace("/", "__") + ".json")).exists()]
    todo = pending if args.all else pending[: args.limit or 200]
    print(f"listings {len(apps)} | github repos {len(repos)} | cached {len(repos)-len(pending)} | fetching {len(todo)} | token {'yes' if TOKEN else 'NO (60/hr limit)'}")

    if todo:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            results = list(pool.map(fetch, todo))
        print("fetched:", len(results), dict(Counter(s for _, _, s in results)))

    pending_other = [o for o in others if not (CACHE / (f"{o[0]}::{o[2]}::{o[1]}".replace("/", "__").replace("::", "__") + ".json")).exists()]
    print(f"gitlab/codeberg repos: {len(others)} | fetching {len(pending_other)}")
    if pending_other:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            res2 = list(pool.map(lambda o: fetch_other(o[0], o[1], o[2]), pending_other))
        print("fetched:", len(res2), dict(Counter(s for _, _, s in res2)))

    # rebuild mirror + report from the whole cache
    # Start from what is published: a provider that fails must never erase good data.
    previous: dict[str, list] = {}
    if MIRROR.exists():
        try:
            previous = json.loads(MIRROR.read_text(encoding="utf-8"))
        except Exception:
            previous = {}

    mirror: dict[str, list] = {}
    by_repo: dict[str, tuple[list | None, str]] = {}
    for r in repos:
        cached = CACHE / (r.replace("/", "__") + ".json")
        if not cached.exists():
            by_repo[r] = (None, "uncached")
            continue
        try:
            data = json.loads(cached.read_text())
        except Exception:
            by_repo[r] = (None, "badcache")
            continue
        by_repo[r] = (data, "ok" if data else "empty")
        # three newest releases: enough for the version sheet and update checks, ~60% smaller
        rels = sorted([c for c in (to_client_release(x) for x in (data or [])) if c], key=lambda r: r.get("published_at") or "", reverse=True)[:3]
        if rels:
            mirror[r] = rels

    for host, path, domain in others:
        key = f"{host}::{domain}::{path}".lower()
        cached = CACHE / (key.replace("/", "__").replace("::", "__") + ".json")
        if not cached.exists():
            continue
        try:
            data = json.loads(cached.read_text())
        except Exception:
            continue
        rels = sorted([c for c in (to_client_release(x) for x in (data or [])) if c], key=lambda r: r.get("published_at") or "", reverse=True)[:3]
        if rels:
            mirror[key] = rels

    # A repo that could not be fetched this run keeps the entry it already had.
    kept = 0
    for key, rels in previous.items():
        if key not in mirror and rels:
            mirror[key] = rels
            kept += 1
    if kept:
        print(f"kept {kept} previously resolved repos because their provider did not answer this run")

    tmp = MIRROR.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(mirror, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(MIRROR)  # atomic: a reader never sees a half-written mirror

    buckets: Counter = Counter()
    reasons: Counter = Counter()
    per_app = []
    for a in apps:
        host = host_of(a)
        repo = repo_of(a)
        direct = (a.get("downloadUrl") or "#") not in ("", "#")
        if host == "direct":
            state, reason = "downloadable", "direct download URL"
        elif host in ("gitlab", "codeberg"):
            o = other_repo_of(a)
            if not o:
                state, reason = "pending", "no repository path could be read from this listing"
                buckets[state] += 1; reasons[reason] += 1
                per_app.append({"id": a.get("id"), "name": a.get("name"), "host": host, "repo": None, "state": state, "reason": reason})
                continue
            key = f"{o[0]}::{o[2]}::{o[1]}"
            cached = CACHE / (key.replace("/", "__").replace("::", "__") + ".json")
            if not cached.exists():
                state, reason = "pending", "not resolved yet"
            elif key in mirror:
                state, reason = "downloadable", "release with an installer asset"
            else:
                try:
                    empty = not json.loads(cached.read_text())
                except Exception:
                    empty = True
                state = "no-releases" if empty else "external-only"
                reason = "repository has no published releases" if empty else "releases exist but carry no APK asset"
        elif host == "none":
            state, reason = "unavailable", "no repository and no direct download"
        else:
            data, status = by_repo.get(repo, (None, "uncached"))
            if status == "uncached":
                state, reason = "pending", "not resolved yet"
            elif status == "missing":
                state, reason = "invalid", "repository returned 404"
            elif status == "empty":
                state, reason = "no-releases", "repository has no published releases"
            elif data is None:
                state, reason = "error", "request failed"
            elif repo in mirror:
                state, reason = "downloadable", "release with an installer asset"
            else:
                state, reason = "external-only", "releases exist but carry no APK asset"
        buckets[state] += 1
        reasons[reason] += 1
        per_app.append({"id": a.get("id"), "name": a.get("name"), "host": host, "repo": repo, "state": state, "reason": reason})

    report = {
        "total": len(apps),
        "repos": len(repos),
        "mirrorRepos": len(mirror),
        "states": dict(buckets),
        "reasons": dict(reasons),
        "listings": per_app,
    }
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    lines = ["# Catalog diagnostics", "", f"- listings: **{len(apps)}**", f"- distinct GitHub repos: **{len(repos)}**", f"- repos with a resolvable APK release: **{len(mirror)}**", ""]
    lines += ["| State | Listings |", "| --- | --- |"]
    for k, v in buckets.most_common():
        lines.append(f"| {k} | {v} |")
    lines += ["", "| Reason | Listings |", "| --- | --- |"]
    for k, v in reasons.most_common(15):
        lines.append(f"| {k} | {v} |")
    SUMMARY.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n" + "\n".join(lines[:14]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
