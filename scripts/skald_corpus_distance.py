#!/usr/bin/env python3
"""Skald corpus-distance (R6) — дистанция статей до ЧЕЛОВЕЧЕСКОГО корпуса как ориентир разнообразия.

LOCAL DEV ONLY. Реализует принцип 4.1/6 (docs/SKALD-ANTI-COLLAPSE-PRINCIPLES.md):
человеческая живая речь — внешний якорь. Меряем, насколько лексика наших статей далека от
речи людей (мастера-партнёры, владельцы-клиенты, живые тексты gold-set).

Дистанция — **позитивный ориентир** (ближе к живой речи = лучше), НО НЕ KPI:
  §10 / anti-perplexity (H4): нельзя оптимизировать метрику ради метрики. Скрипт только РЕПОРТИТ
  и поднимает watch на статьи-выбросы (лексически далёкие от людей — возможен канцелярит/жаргон),
  правила автоматически НЕ пишет (решает оператор/судья).

Метрика: Jensen-Shannon divergence по униграммам контентных токенов (0 = идентичны, 1 = чужие).
Человеческий референс = data/human-gold/ + data/customer-voice.md (+ опц. data/transcripts/*.json full_text).

Usage:
  python3 scripts/skald_corpus_distance.py
  python3 scripts/skald_corpus_distance.py -o data/metrics/corpus-distance-report.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ARTICLES = ROOT / "data/articles"
GOLD = ROOT / "data/human-gold"
CUSTOMER = ROOT / "data/customer-voice.example.md"
TRANSCRIPTS = ROOT / "data/transcripts"
DEFAULT_OUT = ROOT / "data/metrics/corpus-distance-report.json"

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# единый токенайзер из skald_diversity (один источник формулы)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from skald_diversity import content_tokens, strip_html  # type: ignore


def counter_from(tokens: list[str]) -> Counter:
    return Counter(tokens)


def js_divergence(p: Counter, q: Counter) -> float:
    """Jensen-Shannon divergence (база 2, 0..1) между двумя частотными распределениями."""
    vocab = set(p) | set(q)
    if not vocab:
        return 0.0
    ps, qs = sum(p.values()) or 1, sum(q.values()) or 1
    js = 0.0
    for w in vocab:
        pi = p.get(w, 0) / ps
        qi = q.get(w, 0) / qs
        mi = (pi + qi) / 2
        if pi > 0:
            js += 0.5 * pi * math.log2(pi / mi)
        if qi > 0:
            js += 0.5 * qi * math.log2(qi / mi)
    return round(js, 4)


def load_human_reference() -> dict[str, Any]:
    tokens: list[str] = []
    sources: dict[str, int] = {}

    # 1) gold-set (тело после frontmatter '---')
    g = 0
    for p in sorted(GOLD.glob("*.md")):
        if p.name.lower() == "readme.md":
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        body = txt.split("\n---\n", 1)[-1]
        t = content_tokens(body)
        tokens += t
        g += len(t)
    sources["human-gold"] = g

    # 2) customer-voice (реплики клиентов)
    c = 0
    if CUSTOMER.is_file():
        t = content_tokens(CUSTOMER.read_text(encoding="utf-8", errors="replace"))
        tokens += t
        c = len(t)
    sources["customer-voice"] = c

    # 3) partner transcripts (речь мастеров)
    tr = 0
    for p in sorted(TRANSCRIPTS.glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        full = d.get("full_text") or ""
        if full:
            t = content_tokens(full)
            tokens += t
            tr += len(t)
    sources["partner-transcripts"] = tr

    return {"counter": counter_from(tokens), "total_tokens": len(tokens), "sources": sources}


def load_articles() -> list[dict[str, Any]]:
    arts = []
    for html_path in sorted(ARTICLES.glob("*/article.html")):
        text = strip_html(html_path.read_text(encoding="utf-8", errors="replace"))
        toks = content_tokens(text)
        arts.append({"slug": html_path.parent.name, "counter": counter_from(toks),
                     "n_tokens": len(toks)})
    return arts


def build_report(human: dict[str, Any], arts: list[dict[str, Any]]) -> dict[str, Any]:
    corpus_counter: Counter = Counter()
    for a in arts:
        corpus_counter.update(a["counter"])

    overall = js_divergence(corpus_counter, human["counter"])

    per_article = []
    for a in arts:
        d = js_divergence(a["counter"], human["counter"])
        per_article.append({"slug": a["slug"], "js_distance": d, "n_tokens": a["n_tokens"]})
    per_article.sort(key=lambda x: x["js_distance"])  # ближе к людям — выше

    dists = [x["js_distance"] for x in per_article]
    n = len(dists)
    mean_d = round(sum(dists) / n, 4) if n else 0.0
    sd = sorted(dists)
    p90 = sd[min(int(0.9 * n), n - 1)] if n else 0.0

    # watch: статьи заметно дальше медианы (лексически «нечеловеческие») — ориентир, не приговор
    watch = [x for x in per_article if x["js_distance"] >= p90]

    return {
        "gate": "skald_corpus_distance",
        "dev_lane": "local-only",
        "metric": "jensen_shannon_divergence (unigram content-tokens, 0=идентично, 1=чужое)",
        "human_reference": {
            "total_tokens": human["total_tokens"],
            "sources": human["sources"],
            "vocab": len(human["counter"]),
        },
        "articles": n,
        "overall_corpus_distance": overall,
        "per_article_distance": {"mean": mean_d, "p90": round(p90, 4),
                                 "closest": per_article[:5], "farthest": per_article[-5:]},
        "watch_far_from_human": [
            {"slug": x["slug"], "js_distance": x["js_distance"],
             "hint_ru": "лексически далеко от живой речи — проверить на канцелярит/жаргон (ориентир, не приговор)"}
            for x in watch
        ],
        "orientation_ru": ("ближе к человеческой речи = позитивный ориентир (R6, §4.1). "
                           "ЭТО НЕ KPI: не оптимизировать дистанцию ради цифры (§10 / anti-perplexity H4). "
                           "watch — сигнал оператору/судье, правила автоматически не пишутся"),
        "ranking_note_ru": "per_article отсортирован по возрастанию дистанции (сверху — ближе к людям)",
        "caveats_ru": [
            "Референс на ~97% — УСТНАЯ речь (ASR-транскрипты). Письменная статья далека от речи "
            "частично из-за модальности (письмо≠речь), не только из-за канцелярита — не путать.",
            "Абсолютная JS одной статьи завышена разреженностью (малый словарь vs 40k референса); "
            "надёжен РАНГ статей между собой, не абсолютное число.",
            "Метрика лексическая (какие слова), не синтаксическая (как построены фразы) — "
            "дополняет reading_feel/verbless, не заменяет.",
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Skald corpus-distance (R6) — дистанция до человеческого корпуса")
    ap.add_argument("-o", "--output", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()

    human = load_human_reference()
    if human["total_tokens"] < 200:
        print(f"skald_corpus_distance: человеческий референс мал ({human['total_tokens']} токенов) — "
              f"дистанция ненадёжна", file=sys.stderr)
        return 2
    arts = load_articles()
    if len(arts) < 3:
        print(f"skald_corpus_distance: мало статей ({len(arts)})", file=sys.stderr)
        return 2

    report = build_report(human, arts)
    out = args.output if args.output.is_absolute() else ROOT / args.output
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    hr = report["human_reference"]
    print(f"human ref: {hr['total_tokens']} токенов "
          f"(gold={hr['sources']['human-gold']}, voice={hr['sources']['customer-voice']}, "
          f"transcripts={hr['sources']['partner-transcripts']}), vocab={hr['vocab']}")
    print(f"overall corpus distance to human speech: {report['overall_corpus_distance']}")
    print(f"per-article: mean={report['per_article_distance']['mean']} p90={report['per_article_distance']['p90']}")
    print("closest to human:")
    for x in report["per_article_distance"]["closest"][:3]:
        print(f"  {x['js_distance']}  {x['slug']}")
    print("farthest from human:")
    for x in report["per_article_distance"]["farthest"][-3:]:
        print(f"  {x['js_distance']}  {x['slug']}")
    print(f"-> {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"skald_corpus_distance error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
