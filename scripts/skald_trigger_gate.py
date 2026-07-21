#!/usr/bin/env python3
"""Machine threshold helper for Скальд Corpus (OE cron + local).

should_run if articles_since ≥ min_articles OR days_since ≥ min_days (A3).
Does NOT start Task — Director reads JSON and may Task(excalibur-blog-skald).

Production OE (CLOUD-CRON): call after successful publish; CORPUS is soft
(не блокирует PIPELINE DONE). Disable: EXCALIBUR_SKALD_CORPUS=0.

Usage:
  python3 scripts/skald_trigger_gate.py -o /tmp/skald-trigger.json
  python3 scripts/skald_trigger_gate.py --record-corpus  # after successful Corpus
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = ROOT / "data" / "skald-state.json"
ROTATION_PATH = ROOT / "data" / "rotation-state.json"
POLICY_PATH = ROOT / "data" / "editorial-policy.json"


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def published_count(rotation: dict[str, Any]) -> int:
    ids = rotation.get("published_topic_ids_in_queue") or []
    if isinstance(ids, list):
        return len(ids)
    return 0


def parse_day(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def corpus_cron_enabled(state: dict[str, Any], policy: dict[str, Any]) -> bool:
    env = os.environ.get("EXCALIBUR_SKALD_CORPUS", "").strip().lower()
    if env in {"0", "no", "false", "off"}:
        return False
    if env in {"1", "yes", "true", "on"}:
        return True
    corpus = ((policy.get("skald") or {}).get("adapters") or {}).get("corpus") or {}
    if corpus.get("production_cron") is True:
        return True
    state_corpus = state.get("corpus") or {}
    return bool(state_corpus.get("production_cron"))


def evaluate(state: dict[str, Any], rotation: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    min_articles = int(state.get("min_articles") or 7)
    min_days = int(state.get("min_days") or 7)
    now = date.today()
    total = published_count(rotation)
    at_last = int(state.get("articles_at_last_corpus") or 0)
    articles_since = max(0, total - at_last)
    last_at = parse_day(state.get("last_corpus_at"))
    days_since = (now - last_at).days if last_at else min_days  # never run → due by days

    by_articles = articles_since >= min_articles
    by_days = days_since >= min_days
    threshold_hit = by_articles or by_days
    cron_on = corpus_cron_enabled(state, policy)
    should_run = bool(threshold_hit and cron_on)

    return {
        "gate": "skald_trigger",
        "should_run": should_run,
        "threshold_hit": threshold_hit,
        "corpus_cron_enabled": cron_on,
        "reason": (
            "disabled_by_env_or_policy"
            if not cron_on
            else "articles_since"
            if by_articles and not by_days
            else "days_since"
            if by_days and not by_articles
            else "articles_and_days"
            if threshold_hit
            else "below_threshold"
        ),
        "min_articles": min_articles,
        "min_days": min_days,
        "published_total": total,
        "articles_at_last_corpus": at_last,
        "articles_since": articles_since,
        "last_corpus_at": state.get("last_corpus_at"),
        "days_since": days_since,
        "allow_env": "EXCALIBUR_SKALD_ALLOW_RUN",
        "disable_env": "EXCALIBUR_SKALD_CORPUS=0",
        "status": "oe_cron_gated" if cron_on else "disabled",
        "production_oe": cron_on,
        "note_ru": (
            "Порог A3 (7 статей | 7 дней). При should_run=true Директор CLOUD-CRON "
            "запускает Task(excalibur-blog-skald) mode=corpus после успешного publish. "
            "CORPUS soft: не блокирует PIPELINE DONE. Пишет только proposals.json "
            "(не rules.json). Отключить: EXCALIBUR_SKALD_CORPUS=0."
        ),
        "checked_at": datetime.now().isoformat(timespec="seconds"),
    }


def record_corpus(state: dict[str, Any], rotation: dict[str, Any]) -> dict[str, Any]:
    state = dict(state)
    state["last_corpus_at"] = date.today().isoformat()
    state["articles_at_last_corpus"] = published_count(rotation)
    state["last_run"] = {
        "mode": "corpus",
        "at": state["last_corpus_at"],
        "published_total": state["articles_at_last_corpus"],
    }
    return state


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Skald Corpus threshold gate (OE cron gated; soft hop)"
    )
    ap.add_argument("-o", "--output", type=Path, help="Write JSON report")
    ap.add_argument(
        "--record-corpus",
        action="store_true",
        help="After successful Corpus: update skald-state.json",
    )
    ap.add_argument("--state", type=Path, default=STATE_PATH)
    ap.add_argument("--rotation", type=Path, default=ROTATION_PATH)
    ap.add_argument("--policy", type=Path, default=POLICY_PATH)
    args = ap.parse_args()

    state = _read_json(args.state)
    if not state:
        state = {"min_articles": 7, "min_days": 7, "articles_at_last_corpus": 0}
    rotation = _read_json(args.rotation)
    policy = _read_json(args.policy)

    if args.record_corpus:
        state = record_corpus(state, rotation)
        _write_json(args.state, state)
        report = evaluate(state, rotation, policy)
        report["recorded"] = True
    else:
        report = evaluate(state, rotation, policy)
        state["last_trigger_check"] = report["checked_at"]
        _write_json(args.state, state)

    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    # exit 0 always — should_run is informational JSON only (never OE blocker)
    return 0


if __name__ == "__main__":
    sys.exit(main())
