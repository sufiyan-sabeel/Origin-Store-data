#!/usr/bin/env python3
"""Rebuild stats.json from apps.json. Deterministic, so an unchanged catalog is a no-op."""
import json
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parent.parent
apps = json.loads((root / "apps.json").read_text(encoding="utf-8"))
stats = {
    "total": len(apps),
    "categories": dict(sorted(Counter(a.get("category", "Other") for a in apps).items(), key=lambda kv: (-kv[1], kv[0]))),
    "platforms": dict(sorted(Counter(a.get("platform", "Android") for a in apps).items())),
    "authors": len({a.get("author", "") for a in apps if a.get("author")}),
    "withDirectDownload": sum(1 for a in apps if a.get("downloadUrl") not in ("", "#", None)),
    "withHash": sum(1 for a in apps if a.get("sha256")),
}
(root / "stats.json").write_text(json.dumps(stats, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("wrote stats.json:", stats["total"], "apps")
