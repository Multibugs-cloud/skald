#!/usr/bin/env python3
"""Skald CORPUS aggregator — замыкает петлю INLINE → CORPUS.

Читает editorial-typical-errors-log.md (что INLINE накопил по свежим статьям),
считает частоту по error_type и при ≥N разных статьях открывает ANOM-кандидат
в editorial-anomaly-queue.md → оператор промоутит в proposals.json → ОК → rules.json.

Не пишет в rules.json и не переписывает статьи. Registry-aware:
  - error_type уже accepted в rules.json → это НЕ новое правило, а нарушение
    действующего (мониторинг «правило не соблюдается»), в proposals не идёт.
  - error_type уже в proposals.json → already_proposed (без дублей).
  - иначе ≥N статей → new_candidate → ANOM-карточка.

Usage:
  python3 scripts/skald_corpus_aggregate.py --dry-run
  python3 scripts/skald_corpus_aggregate.py --min-articles 3           # запишет ANOM в очередь
  python3 scripts/skald_corpus_aggregate.py --log <path> --json-stdout
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ENTRY_RE = re.compile(r"^##\s+ERR-", re.M)
KV_RE = re.compile(r"^([a-z_]+):\s*(.*)$", re.I)


def parse_log(log_path: Path) -> list[dict[str, str]]:
    if not log_path.is_file():
        return []
    raw = log_path.read_text(encoding="utf-8", errors="replace")
    entries: list[dict[str, str]] = []
    blocks = re.split(r"(?=^##\s+ERR-)", raw, flags=re.M)
    for blk in blocks:
        if not blk.lstrip().startswith("## ERR-"):
            continue
        rec: dict[str, str] = {}
        for line in blk.splitlines():
            m = KV_RE.match(line.strip())
            if m:
                rec[m.group(1).lower()] = m.group(2).strip().strip('"')
        if rec.get("error_type"):
            entries.append(rec)
    return entries


def load_error_types(path: Path, status: str) -> set[str]:
    if not path.is_file():
        return set()
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        (r.get("detector") or {}).get("error_type")
        for r in data.get("rules", [])
        if r.get("status") == status and (r.get("detector") or {}).get("error_type")
    }


def aggregate(entries: list[dict[str, str]], min_articles: int,
              accepted: set[str], proposed: set[str]) -> list[dict[str, Any]]:
    by_et: dict[str, list[dict[str, str]]] = defaultdict(list)
    for e in entries:
        by_et[e["error_type"]].append(e)

    out: list[dict[str, Any]] = []
    for et, recs in sorted(by_et.items()):
        articles = sorted({r.get("article", r.get("mode", "?")) for r in recs})
        distinct = len(articles)
        if et in accepted:
            status = "rule_exists"          # действующее правило нарушается → мониторинг
        elif et in proposed:
            status = "already_proposed"
        elif distinct >= min_articles:
            status = "new_candidate"        # достаточно свидетельств → ANOM
        else:
            status = "watch"                # копим, порог не достигнут
        out.append({
            "error_type": et,
            "distinct_articles": distinct,
            "total_hits": len(recs),
            "articles": articles[:12],
            "sample_quote": next((r.get("quote", "") for r in recs if r.get("quote")), ""),
            "severity": recs[0].get("severity", "medium"),
            "status": status,
        })
    out.sort(key=lambda c: (-c["distinct_articles"], c["error_type"]))
    return out


def anom_card(c: dict[str, Any]) -> str:
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    slug = c["error_type"].replace("_", "-")
    evid = "\n".join(f"  - {a}" for a in c["articles"])
    return (
        f"\n## ANOM-{stamp}-{slug}\n"
        f"status: open\n"
        f"found_at: {datetime.now().strftime('%Y-%m-%d')}\n"
        f"mode: corpus\n"
        f"severity: {c['severity']}\n"
        f"pattern: \"{c['error_type']} ×{c['distinct_articles']} статей (INLINE-агрегация)\"\n"
        f"evidence:\n{evid}\n"
        f"reading_feel: |\n"
        f"  felt: (машинная агрегация типовых ошибок; подтвердить reading_feel)\n"
        f"  broke_human: \"{c['sample_quote']}\"\n"
        f"  keep: —\n"
        f"proposed_rule: |\n"
        f"  error_type {c['error_type']} повторяется в {c['distinct_articles']} статьях "
        f"→ кандидат в proposals.json (по ОК оператора).\n"
        f"channels: blog\n"
        f"related_files: [data/typical-errors-log.md]\n"
        f"skald_resolution: proposed→proposals.json (operator gate)\n"
    )


def append_anoms(queue_path: Path, candidates: list[dict[str, Any]]) -> int:
    new = [c for c in candidates if c["status"] == "new_candidate"]
    if not new:
        return 0
    existing = queue_path.read_text(encoding="utf-8") if queue_path.is_file() else ""
    existing = re.sub(r"_Пока пусто.*?_\n", "", existing)
    queue_path.write_text(existing + "".join(anom_card(c) for c in new), encoding="utf-8")
    return len(new)


def main() -> int:
    ap = argparse.ArgumentParser(description="Skald CORPUS aggregator (INLINE→CORPUS loop)")
    ap.add_argument("--log", type=Path, default=ROOT / "data/typical-errors-log.md")
    ap.add_argument("--queue", type=Path, default=ROOT / "data/anomaly-queue.md")
    ap.add_argument("--rules", type=Path, default=ROOT / "shared/editorial-rules/rules.json")
    ap.add_argument("--proposals", type=Path, default=ROOT / "shared/editorial-rules/proposals.json")
    ap.add_argument("--min-articles", type=int, default=3)
    ap.add_argument("--dry-run", action="store_true", help="не писать ANOM в очередь")
    ap.add_argument("--json-stdout", action="store_true")
    args = ap.parse_args()

    entries = parse_log(args.log)
    accepted = load_error_types(args.rules, "accepted")
    proposed = load_error_types(args.proposals, "proposed")
    candidates = aggregate(entries, args.min_articles, accepted, proposed)

    written = 0
    if not args.dry_run:
        written = append_anoms(args.queue, candidates)

    payload = {
        "gate": "skald_corpus_aggregate",
        "dev_lane": "local-only",
        "log": str(args.log.name),
        "entries_parsed": len(entries),
        "min_articles": args.min_articles,
        "accepted_error_types": sorted(accepted),
        "proposed_error_types": sorted(proposed),
        "candidates": candidates,
        "anom_written": written,
        "dry_run": bool(args.dry_run),
    }

    if args.json_stdout:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"skald_corpus_aggregate entries={len(entries)} "
              f"min={args.min_articles} dry_run={bool(args.dry_run)} anom_written={written}")
        for c in candidates:
            print(f"  - {c['error_type']}: статей={c['distinct_articles']} "
                  f"hits={c['total_hits']} [{c['status']}]")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"skald_corpus_aggregate error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
