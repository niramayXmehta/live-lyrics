"""
build_json.py
=============
Merges _gu.txt + _en.txt into a bhajan JSON.

USAGE:
    python src/build_json.py lyrics/*_gu.txt
"""

import json, sys
from pathlib import Path

for gu_path in [Path(p) for p in sys.argv[1:]]:
    en_path  = Path(str(gu_path).replace("_gu.txt", "_en.txt"))
    out_path = Path(str(gu_path).replace("_gu.txt", "_en.json"))
    title    = gu_path.stem.replace("_gu", "").replace("_", " ").title()

    gu_lines = [l.strip() for l in gu_path.read_text(encoding="utf-8").splitlines()]
    en_lines = [l.strip() for l in en_path.read_text(encoding="utf-8").splitlines()]

    lines = [
        {"display": en, "guj": gu}
        for gu, en in zip(gu_lines, en_lines)
        if gu or en
    ]

    out_path.write_text(json.dumps({"title": title, "lines": lines}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅  {out_path.name}  ({len(lines)} lines)")