#!/usr/bin/env python3
"""Skald corpus scan — editorial stamp / methodology hits across articles (host OE).

Dry-run miner for excalibur-blog-skald. Does NOT rewrite HTML or apply rules.

Usage:
  python3 scripts/skald_corpus_scan.py --dry-run
  python3 scripts/skald_corpus_scan.py --dry-run -o data/metrics/latest-scan.json
  python3 scripts/skald_corpus_scan.py --dry-run --min-articles 3 --exports-root content/posts
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

# Align with scripts/voice_gate.py BLOCKER_PATTERNS (+ soft paper prefix for corpus).
SCAN_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("PAPER_STAMP", re.compile(r"на\s+бумаге\s+кажется", re.I), "blocker"),
    (
        "PRACTICE_TRAP_STAMP",
        re.compile(r"на\s+практике\s+ловят\s+три\s+ловушки", re.I),
        "blocker",
    ),
    ("PAPER_SOFT_PREFIX", re.compile(r"на\s+бумаге\s+", re.I), "corpus"),
    ("METHODOLOGY_LADDER", re.compile(r"лестниц\w*\s+(?:выбор|осознан)", re.I), "blocker"),
    ("METHODOLOGY_FUNNEL", re.compile(r"\bворонк\w*", re.I), "blocker"),
    ("PIPELINE_UTILITY", re.compile(r"utility[\-\s]?разбор", re.I), "blocker"),
    ("PIPELINE_HUB_LABEL", re.compile(r"статья[\-\s]?хаб|publish_ready", re.I), "blocker"),
    ("HYBRID_TEMPLATE", re.compile(r"расширенное\s+руководство\s+от\s+экспертов", re.I), "blocker"),
    # Near-synonym hybrid stamps (not E1–E4 living em) — corpus monitor §2e / G17
    (
        "HYBRID_STAMP_NEAR",
        re.compile(
            r"(?:подробное|полное|экспертное)\s+руководство\s+от\s+эксперт|"
            r"руководство\s+от\s+экспертов\s+custom",
            re.I,
        ),
        "corpus",
    ),
    ("SEO_BOX_OUTCOME", re.compile(r"что\s+получите\s+на\s+выходе", re.I), "fix"),
    ("SEO_BOX_CLOSE", re.compile(r"что\s+закрываем", re.I), "fix"),
    # Infostyle Bureau / Ilyakhov — EDITORIAL §2e · infostyle-bureau-map.md (monitor, not Voice auto-ban)
    (
        "INFOSTYLE_CLICHE",
        re.compile(
            r"сочета(?:ет|ют)\s+в\s+себе|всего[\-\s]?навсего|легко\s+и\s+просто|"
            r"на\s+помощь\s+приход|в\s+сухом\s+остатке|расширили\s+географию|"
            r"не\s+поверите|почерпнуть\s+нов",
            re.I,
        ),
        "corpus",
    ),
    (
        "INFOSTYLE_WEAK_PRED",
        re.compile(
            r"\bявляется\s+(?:решением|одним|важн)|представляет\s+собой|"
            r"располагается\s+на",
            re.I,
        ),
        "corpus",
    ),
    (
        "INFOSTYLE_HYPE",
        re.compile(
            r"одна\s+из\s+(?:самых\s+)?лучш|большой\s+опыт|"
            r"множество\s+довольн|индивидуальный\s+подход\s+к\s+каждому",
            re.I,
        ),
        "corpus",
    ),
]

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
WE_RE = re.compile(r"\bмы\b", re.I)
WORKSHOP_RE = re.compile(r"мастерск\w*|custom'?s?\s+tuning", re.I)
LISTISH_RE = re.compile(r"<(?:ul|ol|li)\b", re.I)


@dataclass
class Hit:
    pattern: str
    severity: str
    path: str
    count: int
    excerpt: str


@dataclass
class OpeningSample:
    path: str
    prefix: str


@dataclass
class ScanReport:
    gate: str = "skald_corpus_scan"
    dry_run: bool = True
    generated_at: str = ""
    articles_root: str = ""
    articles_scanned: int = 0
    exports_scanned: int = 0
    min_articles_for_anom: int = 3
    pattern_summary: dict[str, Any] = field(default_factory=dict)
    anom_candidates: list[dict[str, Any]] = field(default_factory=list)
    opening_deja_vu: list[dict[str, Any]] = field(default_factory=list)
    stylometrics: dict[str, Any] = field(default_factory=dict)
    hits: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def strip_html(html: str) -> str:
    text = TAG_RE.sub(" ", html)
    return WS_RE.sub(" ", text).strip()


def excerpt_around(text: str, match: re.Match[str], width: int = 90) -> str:
    start = max(0, match.start() - 20)
    end = min(len(text), match.end() + width)
    frag = text[start:end].replace("\n", " ")
    return frag[:160]


def iter_article_html(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    return sorted(root.glob("*/article.html"))


def iter_exports(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    out: list[Path] = []
    for pat in (
        "EXPORT-TG*.md",
        "EXPORT-TELEGRAM*.md",
        "EXPORT-VK*.md",
        "EXPORT-MAX*.md",
        "EXPORT-DZEN*.md",
    ):
        out.extend(root.glob(f"**/{pat}"))
    return sorted(set(out))


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def opening_prefix(text: str, n_words: int = 12) -> str:
    words = text.split()
    return " ".join(words[:n_words]).lower()


def scan_file(path: Path, rel: str) -> tuple[list[Hit], OpeningSample | None, dict[str, int]]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    text = strip_html(raw) if path.suffix.lower() in {".html", ".htm"} else raw
    hits: list[Hit] = []
    for code, cre, severity in SCAN_PATTERNS:
        matches = list(cre.finditer(text))
        if not matches:
            continue
        hits.append(
            Hit(
                pattern=code,
                severity=severity,
                path=rel,
                count=len(matches),
                excerpt=excerpt_around(text, matches[0]),
            )
        )
    metrics = {
        "chars": len(text),
        "we_count": len(WE_RE.findall(text)),
        "workshop_count": len(WORKSHOP_RE.findall(text)),
        "listish_tags": len(LISTISH_RE.findall(raw)),
    }
    sample = OpeningSample(path=rel, prefix=opening_prefix(text)) if text else None
    return hits, sample, metrics


def build_anom_candidates(
    by_pattern: dict[str, list[Hit]],
    min_articles: int,
) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for pattern, hits in sorted(by_pattern.items()):
        articles = sorted({h.path for h in hits})
        total = sum(h.count for h in hits)
        severity = hits[0].severity if hits else "corpus"
        # Soft paper prefix is expected to fire often; still surface as candidate.
        threshold = 1 if severity == "blocker" and pattern.startswith("METHODOLOGY") else min_articles
        if pattern == "PAPER_SOFT_PREFIX":
            threshold = min_articles
        if len(articles) < threshold and not (
            severity == "blocker" and pattern in {"PAPER_STAMP", "PRACTICE_TRAP_STAMP"} and len(articles) >= 1
        ):
            # Always emit PAPER/PRACTICE if ≥1 (legacy evidence); others need threshold
            if pattern not in {"PAPER_STAMP", "PRACTICE_TRAP_STAMP"}:
                continue
        if len(articles) < 1:
            continue
        # Prefer candidates with enough spread
        if pattern not in {"PAPER_STAMP", "PRACTICE_TRAP_STAMP"} and len(articles) < threshold:
            continue
        candidates.append(
            {
                "pattern": pattern,
                "severity": severity,
                "article_count": len(articles),
                "hit_total": total,
                "suggested_anom_slug": pattern.lower().replace("_", "-"),
                "sample_paths": articles[:8],
                "sample_excerpts": [h.excerpt for h in hits[:3]],
                "proposed_action": (
                    "queue ANOM → propose blocklist/EDITORIAL/voice rule → dry-run"
                    if severity in {"blocker", "fix"}
                    else "monitor soft prefix; prefer block2 bank rotation"
                ),
            }
        )
    return candidates


def opening_deja_vu(samples: list[OpeningSample], threshold: float = 0.55) -> list[dict[str, Any]]:
    pairs: list[dict[str, Any]] = []
    for i, a in enumerate(samples):
        wa = set(a.prefix.split())
        if len(wa) < 4:
            continue
        for b in samples[i + 1 :]:
            wb = set(b.prefix.split())
            score = jaccard(wa, wb)
            if score >= threshold:
                pairs.append(
                    {
                        "jaccard": round(score, 3),
                        "a": a.path,
                        "b": b.path,
                        "prefix_a": a.prefix,
                        "prefix_b": b.prefix,
                    }
                )
    pairs.sort(key=lambda x: -x["jaccard"])
    return pairs[:25]


def run_scan(
    articles_root: Path,
    exports_root: Path | None,
    min_articles: int,
    dry_run: bool,
) -> ScanReport:
    report = ScanReport(
        dry_run=dry_run,
        generated_at=date.today().isoformat(),
        articles_root=str(articles_root.relative_to(ROOT)) if articles_root.is_relative_to(ROOT) else str(articles_root),
        min_articles_for_anom=min_articles,
    )
    all_hits: list[Hit] = []
    openings: list[OpeningSample] = []
    stylometrics: list[dict[str, int]] = []

    article_paths = iter_article_html(articles_root)
    report.articles_scanned = len(article_paths)
    for path in article_paths:
        rel = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
        hits, sample, metrics = scan_file(path, rel)
        all_hits.extend(hits)
        if sample:
            openings.append(sample)
        stylometrics.append(metrics)

    export_paths: list[Path] = []
    if exports_root:
        export_paths = iter_exports(exports_root)
        report.exports_scanned = len(export_paths)
        for path in export_paths:
            rel = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
            hits, sample, metrics = scan_file(path, rel)
            all_hits.extend(hits)

    by_pattern: dict[str, list[Hit]] = defaultdict(list)
    for h in all_hits:
        by_pattern[h.pattern].append(h)

    summary: dict[str, Any] = {}
    for pattern, hits in sorted(by_pattern.items()):
        articles = sorted({h.path for h in hits})
        summary[pattern] = {
            "article_count": len(articles),
            "hit_total": sum(h.count for h in hits),
            "severity": hits[0].severity,
        }
    report.pattern_summary = summary
    report.anom_candidates = build_anom_candidates(by_pattern, min_articles)
    report.opening_deja_vu = opening_deja_vu(openings)
    report.hits = [asdict(h) for h in all_hits]

    if stylometrics:
        n = len(stylometrics)
        report.stylometrics = {
            "articles": n,
            "avg_chars": round(sum(m["chars"] for m in stylometrics) / n),
            "avg_we_count": round(sum(m["we_count"] for m in stylometrics) / n, 2),
            "avg_workshop_count": round(sum(m["workshop_count"] for m in stylometrics) / n, 2),
            "avg_listish_tags": round(sum(m["listish_tags"] for m in stylometrics) / n, 2),
        }

    report.notes = [
        "dry-run: no HTML rewritten, no rules applied",
        "ANOM write is agent duty (data/anomaly-queue.md)",
        "partner corpora distance not computed in v1",
    ]
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Skald corpus scan (dry-run miner)")
    parser.add_argument(
        "--articles-root",
        type=Path,
        default=ROOT / "data" / "articles",
        help="Root with */article.html",
    )
    parser.add_argument(
        "--exports-root",
        type=Path,
        default=None,
        help="Optional content/posts root for EXPORT-*.md",
    )
    parser.add_argument(
        "--min-articles",
        type=int,
        default=3,
        help="Min distinct articles for soft/corpus ANOM candidate",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Scan only (default true; no writes except -o report)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Write JSON report path",
    )
    parser.add_argument(
        "--json-stdout",
        action="store_true",
        help="Print full JSON to stdout",
    )
    args = parser.parse_args(argv)

    articles_root = args.articles_root
    if not articles_root.is_absolute():
        articles_root = (ROOT / articles_root).resolve()
    exports_root = args.exports_root
    if exports_root is not None and not exports_root.is_absolute():
        exports_root = (ROOT / exports_root).resolve()

    report = run_scan(
        articles_root=articles_root,
        exports_root=exports_root,
        min_articles=args.min_articles,
        dry_run=bool(args.dry_run),
    )

    payload = asdict(report)

    if args.output:
        out = args.output if args.output.is_absolute() else (ROOT / args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")

    if args.json_stdout:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"skald_corpus_scan dry_run={report.dry_run} "
            f"articles={report.articles_scanned} exports={report.exports_scanned} "
            f"candidates={len(report.anom_candidates)}"
        )
        for c in report.anom_candidates[:12]:
            print(
                f"  - {c['pattern']}: articles={c['article_count']} "
                f"hits={c['hit_total']} ({c['severity']})"
            )
        if report.pattern_summary.get("PAPER_STAMP") or report.pattern_summary.get("PAPER_SOFT_PREFIX"):
            ps = report.pattern_summary.get("PAPER_STAMP", {})
            soft = report.pattern_summary.get("PAPER_SOFT_PREFIX", {})
            print(
                f"evidence PAPER_STAMP articles={ps.get('article_count', 0)} "
                f"| PAPER_SOFT_PREFIX articles={soft.get('article_count', 0)}"
            )

    # Exit 0 always on successful scan; agent decides ANOM. Exit 2 if no articles.
    if report.articles_scanned == 0:
        print("ERROR: no article.html found", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
