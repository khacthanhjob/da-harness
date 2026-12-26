"""Apply the project's theme overrides to a Power BI theme; every other setting is kept.

Usage: python harness/scripts/apply_theme_overrides.py <theme.json> [--output <file.json>]
Settings in harness.json: themeOverrides (the changes) and theme (default output).
The input is not changed, unless it is that same file.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from project_config import load_config  # noqa: E402


def merge(base: Any, override: Any) -> Any:
    """Merge objects key by key, and lists of style entries by their "$id"."""
    if isinstance(base, dict) and isinstance(override, dict):
        return {**base, **{k: merge(base[k], v) if k in base else v for k, v in override.items()}}
    if isinstance(base, list) and isinstance(override, list):
        result = list(base)
        for entry in override:
            same = [i for i, old in enumerate(result) if old.get("$id") == entry.get("$id")]
            for i in same:
                result[i] = merge(result[i], entry)
            if not same:
                result.append(entry)
        return result
    return override


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Apply the project's theme overrides to a Power BI theme.")
    parser.add_argument("theme", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        config = load_config()
        if not config["themeOverrides"]:
            raise ValueError("chưa khai báo themeOverrides trong harness.json")
        if not (args.output or config["theme"]):
            raise ValueError("chưa khai báo theme trong harness.json; thêm mục này hoặc dùng --output")
        theme = json.loads(args.theme.read_text(encoding="utf-8-sig"))
        if not isinstance(theme, dict) or "name" not in theme:
            raise ValueError('không phải file theme Power BI (thiếu "name")')
        overrides = json.loads((config.root / config["themeOverrides"]).read_text(encoding="utf-8-sig"))
        output = args.output or config.root / config["theme"]
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(merge(theme, overrides), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (OSError, ValueError) as error:
        print(f"Không áp dụng được cho {args.theme}: {error}", file=sys.stderr)
        return 1
    print(f"Đã ghi theme vào {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
