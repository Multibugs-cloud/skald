#!/usr/bin/env python3
"""Skald reading_feel (R2) — сборщик «пакета судьи» для cross-model оценки живости.

LOCAL DEV ONLY. Машина живость НЕ судит — она собирает детерминированный пакет, который
заполняет LLM-субагент-СУДЬЯ. Ключевые связывающие требования (docs/SKALD-ANTI-COLLAPSE-PRINCIPLES.md):

  H3 · cross-model:  judge_model ≠ writer_model — иначе self-preference (факт C). Здесь это HARD guard.
  §4.5 · human anchor: судья сперва читает человеческий gold-set (живое↔мёртвое), калибруется на нём,
                       и только потом судит статью — не «в зеркале» своего стиля.
  settings · judge_sees_machine_score_first=false: машинные сигналы запечатаны и раскрываются
                       ПОСЛЕ вердикта судьи (anti-anchoring / anti-perplexity).

Вход: свежая статья (или готовый skald_inline.json) + id моделей Writer и Judge.
Выход: judge-packet.json — якоря + scaffold reading_feel + запечатанные машинные сигналы.

Usage:
  python3 scripts/skald_reading_feel.py --article-html path/preview.local.html \\
      --writer-model composer-2 --judge-model claude-sonnet-4-6 -o judge-packet.json
  python3 scripts/skald_reading_feel.py --inline-json skald-inline.json \\
      --writer-model X --judge-model Y --reveal-machine
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
GOLD_DIR = ROOT / "data/human-gold"

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

FM_SPLIT = re.compile(r"^(.*?)\n---\n(.*)$", re.S)
FIELD_RE = re.compile(r"^([a-z_]+):\s*(.*)$")


def parse_card(text: str) -> dict[str, Any] | None:
    """Карточка gold-set: frontmatter (key: value) + '---' + тело фрагмента."""
    m = FM_SPLIT.match(text.strip())
    if not m:
        return None
    head, body = m.group(1), m.group(2).strip()
    meta: dict[str, str] = {}
    for line in head.splitlines():
        fm = FIELD_RE.match(line.strip())
        if fm:
            meta[fm.group(1)] = fm.group(2).strip().strip('"')
    return {
        "source": meta.get("source", ""),
        "origin": meta.get("origin", ""),
        "axis": meta.get("axis", ""),
        "why_lively": meta.get("why_lively", ""),
        "dead_version": meta.get("dead_version", ""),
        "live": body,
    }


def load_gold(gold_dir: Path) -> list[dict[str, Any]]:
    """Все карточки-якоря (человеческие фрагменты). README не карточка — пропускаем."""
    cards: list[dict[str, Any]] = []
    for p in sorted(gold_dir.glob("*.md")):
        if p.name.lower() == "readme.md":
            continue
        card = parse_card(p.read_text(encoding="utf-8", errors="replace"))
        if card and card["live"]:
            card["card"] = p.name
            cards.append(card)
    return cards


def load_inline(inline_json: Path | None, article: Path | None,
                writer_scope: str, channel: str, scope_mode: str) -> dict[str, Any]:
    """Взять flags/signals/scaffold: из готового handoff или собрать через skald_inline."""
    if inline_json:
        p = inline_json if inline_json.is_absolute() else ROOT / inline_json
        return json.loads(p.read_text(encoding="utf-8"))
    # собрать на месте (dry-run: не пишем в лог из судейского пакета)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import skald_inline as si  # type: ignore
    html = (article if article.is_absolute() else ROOT / article).read_text(  # type: ignore
        encoding="utf-8", errors="replace")
    active, meta = si.load_accepted_error_types(
        ROOT / "shared/editorial-rules/rules.json", writer_scope, channel)
    res = si.analyze(html, active, meta, 0.30, scope_mode=scope_mode)
    return {
        "article": str(article),
        "flags": res["flags"],
        "signals": res["signals"],
        "verdict": res["machine_pre_verdict"],
        "reading_feel": si.reading_feel_scaffold(
            res["flags"], res["signals"], res["machine_pre_verdict"]),
    }


def build_packet(inline: dict[str, Any], gold: list[dict[str, Any]],
                 writer_model: str, judge_model: str, reveal_machine: bool) -> dict[str, Any]:
    axes = sorted({c["axis"] for c in gold if c["axis"]})
    anchors = [
        {"card": c["card"], "axis": c["axis"], "source": c["source"], "origin": c["origin"],
         "why_lively": c["why_lively"], "live_human": c["live"],
         "dead_llm": c["dead_version"] or None}
        for c in gold
    ]
    scaffold = inline.get("reading_feel") or {}

    packet: dict[str, Any] = {
        "gate": "skald_reading_feel",
        "protocol": "skald reading_feel v2 (cross-model)",
        "dev_lane": "local-only",
        "article": inline.get("article"),
        "cross_model": {
            "writer_model": writer_model,
            "judge_model": judge_model,
            "distinct": writer_model.strip().lower() != judge_model.strip().lower(),
            "rule_ru": "judge_model обязан отличаться от writer_model (H3, факт C — self-preference)",
        },
        "settings": {
            "judge_sees_machine_score_first": bool(reveal_machine),
            "note_ru": ("машинные сигналы запечатаны и раскрываются ПОСЛЕ вердикта судьи "
                        "(anti-perplexity): низкий verbless/drain — не цель"),
        },
        "human_anchor": {
            "count": len(anchors),
            "axes_covered": axes,
            "protocol_ru": (
                "1) Сначала прочитай якоря gold-set: это ЖИВАЯ ЧЕЛОВЕЧЕСКАЯ речь (отзывы, форум, транскрипт). "
                "Для карточек с dead_llm сравни пару «живое человеческое ↔ мёртвое модельное» — "
                "усвой, ЧЕМ именно живое отличается (сцена, конкретика, честный trade-off, разговорность, ритм). "
                "2) Затем суди статью по этому человеческому эталону, а НЕ по тому, «как написала бы модель». "
                "3) Не поощряй гладкий/предсказуемый слог только за гладкость (anti-perplexity)."
            ),
            "anchors": anchors,
        },
        "reading_feel": scaffold,
        "judge_output_schema_ru": {
            "per_axis": "по каждой оси (сцена/конкретика/разговорность/trade-off/ритм): жива ли статья vs якоря",
            "per_flag": "по каждому флагу: живо (жанр) или мёртво (штамп) + что чинить",
            "final_verdict": "pass | rewrite — финальный судья это ты (LLM), не машина",
            "self_preference_check": "признайся: не тянет ли тебя одобрить текст просто потому, что он «в твоём стиле»?",
        },
    }

    # запечатанные машинные сигналы (раскрыть только если reveal_machine)
    machine = {"flags": inline.get("flags"), "signals": inline.get("signals"),
               "machine_pre_verdict": inline.get("verdict")}
    if reveal_machine:
        packet["machine_signals"] = machine
    else:
        packet["machine_signals_sealed"] = {
            "status": "sealed_until_verdict",
            "reveal_with": "--reveal-machine (только для отладки) или после записи final_verdict",
            "reason_ru": "судья не должен якориться на машинном балле раньше своего суждения",
        }
    return packet


def main() -> int:
    ap = argparse.ArgumentParser(description="Skald reading_feel R2 — cross-model judge packet builder")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--article-html", type=Path, help="свежая статья (HTML)")
    src.add_argument("--article-dir", type=Path, help="каталог статьи (article.html)")
    src.add_argument("--inline-json", type=Path, help="готовый skald_inline.json")
    ap.add_argument("--writer-model", required=True, help="модель, писавшая статью (Writer)")
    ap.add_argument("--judge-model", required=True, help="модель-судья (обязана отличаться от Writer)")
    ap.add_argument("--gold-dir", type=Path, default=GOLD_DIR)
    ap.add_argument("--scope", default="writer")
    ap.add_argument("--channel", default="blog")
    ap.add_argument("--scope-mode", default="heuristic",
                    choices=["raw", "heuristic", "llm", "hybrid"])
    ap.add_argument("--reveal-machine", action="store_true",
                    help="раскрыть машинные сигналы сразу (по умолчанию запечатаны — H4/anti-perplexity)")
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_args()

    article: Path | None = None
    if args.article_dir:
        adir = args.article_dir if args.article_dir.is_absolute() else ROOT / args.article_dir
        article = adir / "article.html"
    elif args.article_html:
        article = args.article_html

    gold_dir = args.gold_dir if args.gold_dir.is_absolute() else ROOT / args.gold_dir
    gold = load_gold(gold_dir)
    if not gold:
        print(f"skald_reading_feel: gold-set пуст ({gold_dir}) — без якоря cross-model не имеет смысла",
              file=sys.stderr)
        return 2

    inline = load_inline(args.inline_json, article, args.scope, args.channel, args.scope_mode)
    packet = build_packet(inline, gold, args.writer_model, args.judge_model, args.reveal_machine)

    text = json.dumps(packet, ensure_ascii=False, indent=2)
    if args.output:
        out = args.output if args.output.is_absolute() else ROOT / args.output
        out.write_text(text + "\n", encoding="utf-8")

    if not packet["cross_model"]["distinct"]:
        # H3 HARD guard: одинаковые модели — блок, пакет всё равно сохранён для разбора
        print(text)
        print("\n❌ H3 BLOCKER: judge_model == writer_model — self-preference. "
              "Назначь другую модель-судью.", file=sys.stderr)
        return 3

    print(text)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"skald_reading_feel error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
