#!/usr/bin/env python3
"""Skald diversity-alarm (R3) — детектор схлопывания разнообразия корпуса во времени.

LOCAL DEV ONLY. Ловит model collapse (docs/SKALD-ANTI-COLLAPSE-PRINCIPLES.md принцип 5, факт A):
когда OE учится на своих же текстах, корпус беднеет — словарь перестаёт обновляться, свежие
статьи становятся похожи друг на друга, все лиды сходятся к одному шаблону.

Разнообразие здесь — ПОЗИТИВНЫЙ ориентир (R6): высокая новизна и дистанция = хорошо.
Скрипт НЕ прописывает «пиши так» — только поднимает алярм оператору/судье (§10: баны, не рецепты).

Метрики (stdlib-only, agent-agnostic, НН не нужна):
  - vocab_novelty        доля новых токенов в статье vs накопленный словарь (падает → беднеет)
  - lead_concentration   доля статей в крупнейшем кластере похожих лидов (растёт → штамп-лид)
  - pairwise_similarity  средняя Жаккар-схожесть контент-триграмм; свежие vs старые (растёт → сходятся)
  - ttr / mattr          лексическое богатство внутри статьи (справочно)

Порядок статей — по channels.blog.published_at (fallback: writer_status / имя).

Usage:
  python3 scripts/skald_diversity.py
  python3 scripts/skald_diversity.py --articles-dir data/articles -o data/metrics/diversity-report.json
  python3 scripts/skald_diversity.py --recent 8      # окно «свежих» для сравнения
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ARTICLES = ROOT / "data/articles"
DEFAULT_OUT = ROOT / "data/metrics/diversity-report.json"

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+")
WORD_RE = re.compile(r"[А-Яа-яЁёA-Za-z][А-Яа-яЁёA-Za-z\-]+", re.U)
DATE_RE = re.compile(r"(20\d{2})[-.]?(\d{2})[-.]?(\d{2})")

# служебные слова — исключаем из «контентных» токенов (иначе схожесть завышена союзами/предлогами)
STOP = set("и в во не что он на я с со как а то все она так его но да ты к у же вы за бы по "
           "её мне было вот от меня ещё нет о из ему теперь когда даже ну вдруг ли если уже или "
           "ни быть был него до вас нибудь опять уж вам ведь там потом себя ничего ей может они "
           "тут где есть надо ней для мы тебя их чем была сам чтоб без будто чего раз тоже себе "
           "под будет ж тогда кто этот того потому этого какой совсем ним здесь этом один почти "
           "мой тем чтобы нее сейчас были куда зачем всех можно при наконец два об другой хоть "
           "после над больше тот через эти нас про всего них какая много разве три эту моя впрочем "
           "хорошо свою этой перед иногда лучше чуть том нельзя такой им более всегда конечно всю "
           "между это как для что при это её эта эти этих а но или же бы ли то не ни да".split())


def strip_html(html: str) -> str:
    return WS_RE.sub(" ", TAG_RE.sub(" ", html)).strip()


def content_tokens(text: str) -> list[str]:
    return [w.lower() for w in WORD_RE.findall(text) if w.lower() not in STOP and len(w) > 2]


def trigrams(tokens: list[str]) -> set[tuple[str, str, str]]:
    return {(tokens[i], tokens[i + 1], tokens[i + 2]) for i in range(len(tokens) - 2)}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def mattr(tokens: list[str], window: int = 100) -> float:
    """Moving-average TTR — устойчивее к длине текста, чем сырой TTR."""
    if len(tokens) < window:
        return round(len(set(tokens)) / max(len(tokens), 1), 3)
    ratios = []
    for i in range(len(tokens) - window + 1):
        chunk = tokens[i:i + window]
        ratios.append(len(set(chunk)) / window)
    return round(sum(ratios) / len(ratios), 3)


def article_date(meta: dict[str, Any], slug: str) -> str:
    ch = (meta.get("channels") or {}).get("blog") or {}
    if ch.get("published_at"):
        return ch["published_at"]
    ws = meta.get("writer_status") or ""
    m = DATE_RE.search(ws)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = DATE_RE.search(slug)  # WS-статьи: дата в слаге
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return "0000-00-00"


def lead_signature(text: str) -> list[str]:
    """Первые контентные токены первого предложения — «скелет» лида."""
    first = SENT_SPLIT.split(text.strip())[0] if text.strip() else ""
    return content_tokens(first)[:10]


def load_articles(articles_dir: Path) -> list[dict[str, Any]]:
    arts: list[dict[str, Any]] = []
    for html_path in sorted(articles_dir.glob("*/article.html")):
        slug = html_path.parent.name
        meta_path = html_path.parent / "article.meta.json"
        meta = {}
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        text = strip_html(html_path.read_text(encoding="utf-8", errors="replace"))
        toks = content_tokens(text)
        arts.append({
            "slug": slug,
            "date": article_date(meta, slug),
            "tokens": toks,
            "trigrams": trigrams(toks),
            "lead": lead_signature(text),
            "ttr": round(len(set(toks)) / max(len(toks), 1), 3),
            "mattr": mattr(toks),
            "n_tokens": len(toks),
        })
    arts.sort(key=lambda a: (a["date"], a["slug"]))
    return arts


def _novelty_seq(type_sets: list[set[str]]) -> list[float]:
    """Доля новых токенов в каждой статье при заданном порядке type_sets."""
    seen: set[str] = set()
    out = []
    for types in type_sets:
        new = types - seen
        out.append(len(new) / max(len(types), 1))
        seen |= types
    return out


def vocab_novelty(arts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Доля новых токенов в каждой статье относительно накопленного словаря (по времени)."""
    seen: set[str] = set()
    out = []
    for a in arts:
        types = set(a["tokens"])
        new = types - seen
        novelty = round(len(new) / max(len(types), 1), 3)
        seen |= types
        out.append({"slug": a["slug"], "date": a["date"], "novelty": novelty,
                    "new_types": len(new), "types": len(types)})
    return out


def novelty_permutation_baseline(arts: list[dict[str, Any]], trials: int = 200,
                                 seed: int = 42) -> dict[str, float]:
    """Базлайн новизны свежей половины при СЛУЧАЙНОМ порядке.

    Насыщение словаря (закон Хипса) снижает новизну в любом порядке одинаково, поэтому
    сравнение с перестановочным базлайном убирает артефакт: настоящий временной сигнал —
    только если хронологическая новизна ниже случайной (ранние статьи реально богаче)."""
    type_sets = [set(a["tokens"]) for a in arts]
    half = max(len(type_sets) // 2, 1)
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(trials):
        order = type_sets[:]
        rng.shuffle(order)
        seq = _novelty_seq(order)
        second = seq[half:] or seq
        means.append(sum(second) / len(second))
    means.sort()
    n = len(means)
    return {
        "baseline_new_half_mean": round(sum(means) / n, 3),
        "baseline_p05": round(means[max(int(0.05 * n) - 1, 0)], 3),
        "trials": trials,
    }


def lead_clusters(arts: list[dict[str, Any]], thr: float = 0.5) -> dict[str, Any]:
    """Кластеризуем лиды по Жаккар-схожести (жадно). Крупный кластер = все лиды на одну колодку."""
    leads = [(a["slug"], set(a["lead"])) for a in arts]
    used = [False] * len(leads)
    clusters: list[list[str]] = []
    for i in range(len(leads)):
        if used[i]:
            continue
        group = [leads[i][0]]
        used[i] = True
        for j in range(i + 1, len(leads)):
            if used[j]:
                continue
            if jaccard(leads[i][1], leads[j][1]) >= thr:
                group.append(leads[j][0])
                used[j] = True
        clusters.append(group)
    clusters.sort(key=len, reverse=True)
    biggest = clusters[0] if clusters else []
    return {
        "clusters_count": len(clusters),
        "biggest_size": len(biggest),
        "biggest_share": round(len(biggest) / max(len(leads), 1), 3),
        "biggest_members": biggest if len(biggest) > 1 else [],
    }


def mean_intra_similarity(arts: list[dict[str, Any]]) -> float:
    """Средняя попарная Жаккар-схожесть контент-триграмм внутри набора."""
    n = len(arts)
    if n < 2:
        return 0.0
    total, pairs = 0.0, 0
    for i in range(n):
        for j in range(i + 1, n):
            total += jaccard(arts[i]["trigrams"], arts[j]["trigrams"])
            pairs += 1
    return round(total / pairs, 4) if pairs else 0.0


def build_report(arts: list[dict[str, Any]], recent_n: int) -> dict[str, Any]:
    novelty = vocab_novelty(arts)
    leads = lead_clusters(arts)

    # тренд новизны: первая половина vs вторая (падение частично — артефакт насыщения словаря)
    half = max(len(novelty) // 2, 1)
    nov_old = [x["novelty"] for x in novelty[:half]]
    nov_new = [x["novelty"] for x in novelty[half:]] or nov_old
    nov_old_m = round(sum(nov_old) / len(nov_old), 3)
    nov_new_m = round(sum(nov_new) / len(nov_new), 3)
    base = novelty_permutation_baseline(arts)

    # схожесть: свежее окно vs остальное (рост → статьи сходятся = коллапс)
    recent = arts[-recent_n:] if len(arts) > recent_n else arts
    older = arts[:-recent_n] if len(arts) > recent_n else []
    sim_recent = mean_intra_similarity(recent)
    sim_older = mean_intra_similarity(older) if len(older) >= 2 else None

    alarms: list[dict[str, str]] = []
    # алярм только если хронологическая новизна НИЖЕ случайного базлайна (артефакт насыщения снят)
    if nov_new_m < base["baseline_p05"]:
        alarms.append({"code": "VOCAB_NOVELTY_DROP", "severity": "high",
                       "detail_ru": f"новизна свежей половины {nov_new_m} ниже случайного базлайна "
                                    f"p05={base['baseline_p05']} (реальное обеднение во времени, "
                                    f"не артефакт насыщения — признак самообучения на своих текстах)"})
    elif nov_new_m < nov_old_m - 0.05:
        alarms.append({"code": "VOCAB_NOVELTY_DECAY_EXPECTED", "severity": "info",
                       "detail_ru": f"новизна падает {nov_old_m}→{nov_new_m}, но в пределах случайного "
                                    f"базлайна {base['baseline_new_half_mean']} (закон Хипса, не коллапс)"})
    if leads["biggest_share"] >= 0.4 and leads["biggest_size"] > 2:
        alarms.append({"code": "LEAD_TEMPLATE_CONCENTRATION", "severity": "high",
                       "detail_ru": f"{leads['biggest_size']} лидов ({int(leads['biggest_share']*100)}%) "
                                    f"на одну колодку — лиды сходятся к штампу"})
    if sim_older is not None and sim_recent > sim_older + 0.02:
        alarms.append({"code": "RECENT_CONVERGENCE", "severity": "medium",
                       "detail_ru": f"свежие статьи похожи сильнее старых: {sim_recent} vs {sim_older} "
                                    f"(разнообразие снижается)"})

    undated = sum(1 for a in arts if a["date"] == "0000-00-00")
    dated = [a for a in arts if a["date"] != "0000-00-00"]
    return {
        "gate": "skald_diversity",
        "dev_lane": "local-only",
        "articles": len(arts),
        "undated": undated,
        "recent_window": len(recent),
        "period": {"from": dated[0]["date"] if dated else "n/a",
                   "to": arts[-1]["date"],
                   "note_ru": f"{undated} статей без даты публикации — идут первыми (как самые старые)"}
                  if arts else {},
        "vocab_novelty": {
            "old_half_mean": nov_old_m, "new_half_mean": nov_new_m,
            "trend": "down" if nov_new_m < nov_old_m else "up/flat",
            "permutation_baseline": base,
            "note_ru": "падение новизны частично неизбежно (насыщение словаря); реальный сигнал — "
                       "только ниже случайного базлайна p05",
            "per_article": novelty,
        },
        "lead_diversity": leads,
        "pairwise_similarity": {
            "recent_mean": sim_recent, "older_mean": sim_older,
            "note_ru": "Жаккар контент-триграмм; рост recent над older = схлопывание",
        },
        "lexical_richness": [
            {"slug": a["slug"], "date": a["date"], "ttr": a["ttr"], "mattr": a["mattr"]}
            for a in arts
        ],
        "alarms": alarms,
        "verdict": "collapse_alarm" if any(x["severity"] == "high" for x in alarms)
                   else ("watch" if any(x["severity"] == "medium" for x in alarms) else "diverse_ok"),
        "principle_ru": "разнообразие — позитивный ориентир (R6); алярм = сигнал оператору, не рецепт «пиши так»",
    }


def base_hint(report: dict[str, Any]) -> float:
    return report["vocab_novelty"]["permutation_baseline"]["baseline_p05"]


def main() -> int:
    ap = argparse.ArgumentParser(description="Skald diversity-alarm (R3) — монитор схлопывания корпуса")
    ap.add_argument("--articles-dir", type=Path, default=DEFAULT_ARTICLES)
    ap.add_argument("--recent", type=int, default=8, help="размер окна «свежих» статей для сравнения")
    ap.add_argument("-o", "--output", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()

    adir = args.articles_dir if args.articles_dir.is_absolute() else ROOT / args.articles_dir
    arts = load_articles(adir)
    if len(arts) < 4:
        print(f"skald_diversity: мало статей ({len(arts)}) — тренд не построить", file=sys.stderr)
        return 2

    report = build_report(arts, args.recent)
    out = args.output if args.output.is_absolute() else ROOT / args.output
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # краткая сводка в stdout
    print(f"articles={report['articles']} period={report['period'].get('from')}→{report['period'].get('to')}")
    print(f"vocab_novelty: {report['vocab_novelty']['old_half_mean']} → "
          f"{report['vocab_novelty']['new_half_mean']} "
          f"(baseline p05={base_hint(report)}; {report['vocab_novelty']['trend']})")
    print(f"lead concentration: biggest {report['lead_diversity']['biggest_size']} "
          f"({int(report['lead_diversity']['biggest_share']*100)}%)")
    print(f"similarity recent={report['pairwise_similarity']['recent_mean']} "
          f"older={report['pairwise_similarity']['older_mean']}")
    print(f"VERDICT: {report['verdict']}")
    for a in report["alarms"]:
        print(f"  [{a['severity']}] {a['code']}: {a['detail_ru']}")
    print(f"-> {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"skald_diversity error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
