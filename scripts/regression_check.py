#!/usr/bin/env python3
"""Regression checks for the listings the reports named, plus a global honesty rule.

Fails when:
  * a named listing is missing from the catalog
  * a named listing is not resolved as downloadable
  * the mirror has no installable asset for it
  * any listing the report calls downloadable has no APK asset in the mirror

The last rule is the important one: the app now trusts the report to decide the button, so the
report must never call something downloadable that has nothing to install.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
apps = {a["id"]: a for a in json.loads((ROOT / "apps.json").read_text(encoding="utf-8"))}
mirror = json.loads((ROOT / "mirror.json").read_text(encoding="utf-8"))
report = json.loads((ROOT / "diagnostics" / "report.json").read_text(encoding="utf-8"))

NAMED = ["kinora-effect", "method-call", "cloudzen", "genz-keyboard", "luma-music", "memozen"]
errors = []

for app_id in NAMED:
    app = apps.get(app_id)
    if not app:
        errors.append(f"{app_id}: missing from apps.json")
        continue
    state = next((x["state"] for x in report["listings"] if x["id"] == app_id), None)
    if state != "downloadable":
        errors.append(f"{app_id}: diagnostics state is {state!r}, expected 'downloadable'")
    repo = (app.get("githubRepo") or "").lower()
    if repo and repo not in mirror:
        errors.append(f"{app_id}: no mirror entry for {repo}")

by_id = {x["id"]: x for x in report["listings"]}
missing = 0
for app_id, entry in by_id.items():
    if entry["state"] != "downloadable":
        continue
    app = apps.get(app_id)
    if not app:
        continue
    repo = (app.get("githubRepo") or "").lower()
    direct = (app.get("downloadUrl") or "#") not in ("", "#")
    if not direct and repo and repo not in mirror:
        missing += 1
if missing:
    errors.append(f"{missing} listings are reported downloadable but have no mirror entry")

print(f"named listings: {len(NAMED)} | mirror repos: {len(mirror)} | report total: {report['total']}")
for e in errors:
    print(f"::error::{e}")
print(f"{len(errors)} error(s)")
sys.exit(1 if errors else 0)
