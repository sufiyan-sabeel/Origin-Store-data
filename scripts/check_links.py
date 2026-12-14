#!/usr/bin/env python3
"""HEAD-check direct download links. Reports failures; never edits the catalog."""
import argparse, json, sys, urllib.request
from pathlib import Path

root = Path(__file__).resolve().parent.parent
apps = json.loads((root / "apps.json").read_text(encoding="utf-8"))
urls = [a["downloadUrl"] for a in apps if str(a.get("downloadUrl", "")).startswith("https://")]

ap = argparse.ArgumentParser()
ap.add_argument("--limit", type=int, default=100)
args = ap.parse_args()

bad = []
for url in urls[: args.limit]:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "OriginStore-LinkCheck"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            if r.status >= 400:
                bad.append((url, r.status))
    except Exception as e:  # noqa: BLE001 - any failure is a finding
        bad.append((url, str(e)[:80]))

print(f"checked {min(len(urls), args.limit)} of {len(urls)} direct links")
for url, why in bad[:40]:
    print(f"::warning::broken link ({why}): {url}")
print(f"{len(bad)} broken of {min(len(urls), args.limit)}")
sys.exit(0)
