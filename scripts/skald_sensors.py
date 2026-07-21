#!/usr/bin/env python3
"""Optional text sensors for Скальд (NOT required for Corpus).

Core sensors live elsewhere:
  - scripts/skald_corpus_scan.py    (HYBRID_*, INFOSTYLE_*)
  - scripts/voice_gate.py           (dry-run)
  - reading_feel                    (LLM subagent block)

This script = optional enrichment only:
  - always: basic sentence/word stats (stdlib)
  - optional: Natasha morph if installed (pip install natasha)
  - Glvrd API: not wired here yet (see github.com/shvetsgroup/glvrd-http-api)

Usage:
  python3 scripts/skald_sensors.py --article-dir data/articles/<slug> -o sensor-report.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+|\n+")
WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9\-]+", re.U)
TAG_RE = re.compile(r"<[^>]+>")
# блоки, которые НЕ считаем прозой (жанр-справочник: спеки в таблицах/списках — норма)
NONPROSE_RE = re.compile(r"<(table|ul|ol|figure)\b.*?</\1>", re.I | re.S)


def html_to_text(html: str) -> str:
    t = TAG_RE.sub(" ", html)
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def prose_only(html: str) -> str:
    """Проза без таблиц/списков/фигур — единый источник для живостных метрик Скальда.

    Вывод жанрового шага (VALIDATION-04): verbless по всему тексту путает
    жанр-справочник с сухостью; живость меряем только по прозе.
    """
    return html_to_text(NONPROSE_RE.sub(" ", html))


# --- жанро-скоуп: спек-предложение (плотность чисел+единиц) не в знаменатель verbless (вариант A) ---
SPEC_UNIT_RE = re.compile(
    r"\d+(?:[.,]\d+)?\s?(?:мм|см|мкм|м|км|л|мл|кг|г|т|н[·.]?м|нм|кв|квт|вт|бар|атм|мпа|"
    r"psi|°|%|ач|а·ч|в|а|об/мин|л/мин|дюйм|\")|"
    r"\b\d+\s?[x×]\s?\d+(?:[.,]\d+)?",
    re.I,
)
SCOPE_MODES = ("raw", "heuristic", "llm", "hybrid")


def is_spec_sentence(text: str, min_units: int = 2) -> bool:
    """Предложение-спека: ≥min_units числовых величин с единицами (жанр-справочник)."""
    return len(SPEC_UNIT_RE.findall(text)) >= min_units


def verbless_prose(
    html_or_text: str,
    is_html: bool = True,
    scope_mode: str = "heuristic",
    classifier: Any = None,
) -> dict[str, Any] | None:
    """Доля прозаических предложений без личного глагола (номинативные полки).

    Ядро живостного датчика Скальда (лучший предиктор по VALIDATION-02).
    Требует natasha; без неё → None (ядро адаптеров работает и без датчика).
    Общий источник правды для INLINE и CORPUS — не дублировать формулу.

    scope_mode (сменная стратегия жанро-скоупа):
      raw        — только вырезаны table/ul/ol/figure (базовый прозо-скоуп);
      heuristic  — (A) + спек-предложения по плотности чисел/единиц вон из знаменателя;
      llm        — (C) скоуп задаёт classifier(list[str])->list[bool keep];
                   без classifier → status=needs_llm_classifier (машина не гадает жанр);
      hybrid     — A-префильтр + флаг needs_llm_confirm на пограничных.
    classifier   — опц. callable для scope_mode=llm/hybrid (шов для субагента-LLM).
    """
    if scope_mode not in SCOPE_MODES:
        scope_mode = "heuristic"
    try:
        from natasha import Doc, NewsEmbedding, NewsMorphTagger, Segmenter  # type: ignore
    except Exception:
        return None
    prose = prose_only(html_or_text) if is_html else html_or_text
    seg, emb = Segmenter(), NewsEmbedding()
    morph = NewsMorphTagger(emb)
    doc = Doc(prose[:30000])
    doc.segment(seg)
    doc.tag_morph(morph)

    sents = list(doc.sents)
    total_prose = len(sents)

    # выбор предложений, входящих в знаменатель живости
    if scope_mode == "llm":
        if not callable(classifier):
            return {
                "engine": "natasha", "scope_mode": "llm",
                "status": "needs_llm_classifier", "verbless_share": None,
                "prose_sentences": total_prose,
                "note_ru": "scope_mode=llm требует classifier(sentences)->keep[]; машина жанр не гадает.",
            }
        keep_mask = list(classifier([s.text for s in sents]))
        kept = [s for s, k in zip(sents, keep_mask) if k]
    elif scope_mode in ("heuristic", "hybrid"):
        kept = [s for s in sents if not is_spec_sentence(s.text)]
    else:  # raw
        kept = sents

    n = len(kept) or 1
    verbless = sum(0 if any(t.pos in ("VERB", "AUX") for t in kept_s.tokens) else 1 for kept_s in kept)
    share = round(verbless / n, 3)

    out: dict[str, Any] = {
        "engine": "natasha",
        "scope_mode": scope_mode,
        "verbless_share": share,
        "narrative_sentences": len(kept),
        "prose_sentences": total_prose,
        "spec_excluded": total_prose - len(kept) if scope_mode != "raw" else 0,
    }
    if scope_mode == "hybrid":
        # пограничные (около p75=0.30) — на подтверждение LLM, если нет classifier
        out["needs_llm_confirm"] = bool(0.25 <= share <= 0.35) and not callable(classifier)
        if callable(classifier):
            keep_mask = list(classifier([s.text for s in kept]))
            kept2 = [s for s, k in zip(kept, keep_mask) if k]
            n2 = len(kept2) or 1
            vb2 = sum(0 if any(t.pos in ("VERB", "AUX") for t in s.tokens) else 1 for s in kept2)
            out["verbless_share_llm"] = round(vb2 / n2, 3)
            out["narrative_sentences_llm"] = len(kept2)
    return out


def basic_stats(text: str) -> dict[str, Any]:
    sents = [s.strip() for s in SENT_SPLIT.split(text) if s.strip()]
    words = WORD_RE.findall(text)
    lengths = [len(WORD_RE.findall(s)) for s in sents] or [0]
    lengths.sort()
    mid = lengths[len(lengths) // 2]
    return {
        "sentence_count": len(sents),
        "word_count": len(words),
        "median_words_per_sentence": mid,
        "long_sentences_gt_28w": sum(1 for n in lengths if n > 28),
        "short_sentences_lt_5w": sum(1 for n in lengths if 0 < n < 5),
    }


def try_natasha(text: str) -> dict[str, Any] | None:
    try:
        from natasha import (  # type: ignore
            Doc,
            NewsEmbedding,
            NewsMorphTagger,
            Segmenter,
        )
    except Exception:
        return None

    segmenter = Segmenter()
    emb = NewsEmbedding()
    morph = NewsMorphTagger(emb)
    doc = Doc(text[:12000])  # cap for Cloud cost
    doc.segment(segmenter)
    doc.tag_morph(morph)
    pos_counts: dict[str, int] = {}
    for tok in doc.tokens or []:
        pos = getattr(tok, "pos", None) or "X"
        pos_counts[pos] = pos_counts.get(pos, 0) + 1
    total = sum(pos_counts.values()) or 1
    nouns = pos_counts.get("NOUN", 0) + pos_counts.get("PROPN", 0)
    verbs = pos_counts.get("VERB", 0) + pos_counts.get("AUX", 0)
    return {
        "engine": "natasha",
        "pos_counts": pos_counts,
        "noun_share": round(nouns / total, 3),
        "verb_share": round(verbs / total, 3),
        "noun_verb_ratio": round(nouns / max(verbs, 1), 3),
        "note_ru": "Датчик для reading_feel; не publish-gate и не auto-rule.",
    }


def analyze(article_dir: Path) -> dict[str, Any]:
    html_path = article_dir / "article.html"
    if not html_path.is_file():
        raise FileNotFoundError(html_path)
    text = html_to_text(html_path.read_text(encoding="utf-8"))
    report: dict[str, Any] = {
        "gate": "skald_sensors",
        "article_dir": str(article_dir.as_posix()),
        "generated_at": date.today().isoformat(),
        "basic": basic_stats(text),
        "morphosyntax": try_natasha(text),
    }
    if report["morphosyntax"] is None:
        report["morphosyntax"] = {
            "engine": "unavailable",
            "note_ru": "pip install natasha — опционально для NOUN/VERB; basic stats достаточно для v1",
        }
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--article-dir", type=Path, required=True)
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_args()
    article_dir = args.article_dir
    if not article_dir.is_absolute():
        article_dir = ROOT / article_dir
    report = analyze(article_dir)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    out = args.output or (article_dir / "skald-sensor-report.json")
    out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"skald_sensors error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
