#!/usr/bin/env python3
"""Render accepted editorial rules → deterministic prompt block.

Source of truth: shared/editorial-rules/rules.json (status=accepted only).
OE Writer/social embed the output; Скальд INLINE reads the same for reading_feel.
Reads ONLY accepted rules — proposals.json is never rendered.

Usage:
  python3 scripts/render_editorial_rules.py --scope writer --channel blog
  python3 scripts/render_editorial_rules.py --scope social --channel telegram -o /tmp/rules-block.md
  python3 scripts/render_editorial_rules.py --json          # machine list (accepted, filtered)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RULES_PATH = ROOT / "shared" / "editorial-rules" / "rules.json"

for _stream in (sys.stdout, sys.stderr):
    if _stream and getattr(_stream, "encoding", "").lower() != "utf-8":
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def load_rules(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [r for r in data.get("rules", []) if isinstance(r, dict)]


def match(rule: dict[str, Any], scope: str | None, channel: str | None) -> bool:
    if rule.get("status") != "accepted":
        return False
    if scope:
        scopes = rule.get("scope") or []
        if "all" not in scopes and scope not in scopes:
            return False
    if channel:
        channels = rule.get("channels") or []
        if channels and "all" not in channels and channel not in channels:
            return False
    return True


def render_md(rules: list[dict[str, Any]], scope: str | None, channel: str | None) -> str:
    head = "## Действующие правила живого слога (accepted)"
    filt = []
    if scope:
        filt.append(f"scope={scope}")
    if channel:
        filt.append(f"channel={channel}")
    if filt:
        head += f"  \n_фильтр: {', '.join(filt)} · источник: shared/editorial-rules/rules.json_"
    lines = [head, ""]
    if not rules:
        lines.append("_Нет применимых правил — работать по docs/EDITORIAL-VOICE-LIVING-PROSE.md._")
        return "\n".join(lines) + "\n"
    for r in rules:
        lines.append(f"### {r['id']} · {r.get('title', '')}")
        if r.get("do"):
            lines.append(f"- **Да:** {r['do']}")
        if r.get("dont"):
            lines.append(f"- **Нет:** {r['dont']}")
        ref = r.get("canon_ref")
        if ref:
            lines.append(f"- _канон: {ref}_")
        lines.append("")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Render accepted editorial rules → prompt block")
    ap.add_argument("--scope", choices=["writer", "social", "dzen"], help="фильтр по scope")
    ap.add_argument("--channel", choices=["blog", "telegram", "vk", "max", "dzen"], help="фильтр по каналу")
    ap.add_argument("--rules", type=Path, default=RULES_PATH)
    ap.add_argument("--json", action="store_true", help="вывести machine JSON (отфильтрованные accepted)")
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_args()

    if not args.rules.is_file():
        print(f"rules not found: {args.rules}", file=sys.stderr)
        return 2

    rules = [r for r in load_rules(args.rules) if match(r, args.scope, args.channel)]

    if args.json:
        text = json.dumps({"count": len(rules), "rules": rules}, ensure_ascii=False, indent=2)
    else:
        text = render_md(rules, args.scope, args.channel)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + ("\n" if not text.endswith("\n") else ""), encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
