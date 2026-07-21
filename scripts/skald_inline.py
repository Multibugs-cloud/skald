#!/usr/bin/env python3
"""Skald INLINE adapter — судья живости одной свежей статьи + производитель evidence.

Замыкает петлю обучения Скальда (Concept A):
  свежая article.html → машинный пред-скрин по accepted-правилам (registry-driven)
    → verdict (pass | rewrite) + rewrite_hints
    → запись типовой ошибки в editorial-typical-errors-log.md  (CORPUS потом агрегирует ≥3)

Принципы (contract §3D):
  - agent-agnostic: только stdlib + article.html + опц. rules.json; Natasha опциональна.
  - INLINE НЕ переписывает сам (только rewrite_hints); reading_feel — за LLM (не подменяем).
  - живость считаем ПО ПРОЗЕ (без <table>/<ul>/<ol>/<figure>) — вывод жанрового шага.

Usage:
  python3 scripts/skald_inline.py --article-dir data/articles/<slug>
  python3 scripts/skald_inline.py --article-html path/to/preview.local.html --oe-source host-oe --dry-run
  python3 scripts/skald_inline.py --article-dir <dir> -o skald-inline.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+")
WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9\-]+", re.U)
# блоки, которые НЕ считаем прозой (жанр-справочник: спеки в таблицах/списках — норма)
NONPROSE_RE = re.compile(r"<(table|ul|ol|figure)\b.*?</\1>", re.I | re.S)
LISTISH_RE = re.compile(r"<(?:ul|ol|li)\b", re.I)

# Машинные детекторы по error_type (self-contained → agent-agnostic).
# Активны только те, что присутствуют в accepted rules.json (registry-driven).
ERROR_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    "stamp": [
        re.compile(r"(?:расширенное|подробное|полное|экспертное)\s+руководство\s+от\s+эксперт", re.I),
        re.compile(r"руководство\s+от\s+экспертов\s+custom", re.I),
        re.compile(r"на\s+бумаге\s+(?:кажется|всё|все)\b", re.I),
        re.compile(r"на\s+практике\s+ловят\s+три\s+ловушки", re.I),
    ],
    # HS-01 (accepted 2026-07-20): гибрид-штамп «(…) руководство от экспертов Workshop»
    "hybrid_stamp": [
        re.compile(r"(?:расширенное|подробное|полное|экспертное)\s+руководство\s+от\s+эксперт", re.I),
        re.compile(r"руководство\s+от\s+экспертов\s+custom", re.I),
    ],
    "weak_pred": [
        re.compile(r"\bявляется\s+(?:решением|одним|важн)", re.I),
        re.compile(r"представляет\s+собой", re.I),
        re.compile(r"располагается\s+на", re.I),
    ],
    "hype": [
        re.compile(r"одна\s+из\s+(?:самых\s+)?лучш", re.I),
        re.compile(r"большой\s+опыт", re.I),
        re.compile(r"индивидуальный\s+подход\s+к\s+каждому", re.I),
    ],
    "anti_sell_disclaimer": [
        re.compile(r"не\s+впарива", re.I),
        re.compile(r"купи[\s—-]+не\s+пожалеешь", re.I),
    ],
    "empty_superlative": [
        re.compile(r"самы[йе]\s+(?:важн|востребован|лучш|надёжн|надежн)\w*", re.I),
    ],
    "tell_not_show_options": [
        re.compile(r"узнаете\s+(?:всё|все)\s+о\b", re.I),
        re.compile(r"расскажем\s+(?:всё|все)\s+о\b", re.I),
    ],
}
HARD_ERROR_TYPES = {"stamp", "hybrid_stamp", "weak_pred", "hype", "anti_sell_disclaimer",
                    "empty_superlative", "tell_not_show_options"}


def strip_html(html: str) -> str:
    return WS_RE.sub(" ", TAG_RE.sub(" ", html)).strip()


def prose_only(html: str) -> str:
    """Проза без таблиц/списков/фигур (жанр-справочник не штрафуем за спеки)."""
    return strip_html(NONPROSE_RE.sub(" ", html))


def quote_at(text: str, m: re.Match[str], width: int = 90) -> str:
    a = max(0, m.start() - 15)
    b = min(len(text), m.end() + width)
    return text[a:b].replace("\n", " ").strip()[:160]


def try_verbless_prose(prose: str, scope_mode: str = "heuristic",
                       classifier: Any = None) -> dict[str, Any] | None:
    """Живостный датчик из общего skald_sensors (единый источник формулы).

    scope_mode: raw | heuristic (A) | llm (C) | hybrid — сменная стратегия жанро-скоупа.
    classifier: callable(list[str])->list[bool] для scope_mode=llm/hybrid (шов LLM-субагента).
    Fallback на self-contained копию (raw) — если модуль недоступен (портативный запуск).
    """
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from skald_sensors import verbless_prose as _vp  # type: ignore
        return _vp(prose, is_html=False, scope_mode=scope_mode, classifier=classifier)
    except Exception:
        pass
    try:
        from natasha import Doc, NewsEmbedding, NewsMorphTagger, Segmenter  # type: ignore
    except Exception:
        return None
    seg, emb = Segmenter(), NewsEmbedding()
    morph = NewsMorphTagger(emb)
    doc = Doc(prose[:30000])
    doc.segment(seg)
    doc.tag_morph(morph)
    n = len(doc.sents) or 1
    verbless = sum(0 if any(t.pos in ("VERB", "AUX") for t in s.tokens) else 1 for s in doc.sents)
    return {"engine": "natasha", "scope_mode": "raw-fallback",
            "verbless_share": round(verbless / n, 3), "sentences": n}


def load_accepted_error_types(rules_path: Path, scope: str, channel: str) -> tuple[list[str], list[dict]]:
    """Только accepted-правила по scope/channels → активные error_type (registry-driven)."""
    if not rules_path.is_file():
        return [], []
    data = json.loads(rules_path.read_text(encoding="utf-8"))
    active: list[str] = []
    matched: list[dict] = []
    for r in data.get("rules", []):
        if r.get("status") != "accepted":
            continue
        sc = r.get("scope", [])
        if scope not in sc and "all" not in sc:
            continue
        ch = r.get("channels", [])
        if channel not in ch and "all" not in ch and ch:
            continue
        et = (r.get("detector") or {}).get("error_type")
        if et:
            active.append(et)
            matched.append({"id": r["id"], "error_type": et, "title": r.get("title", "")})
    return active, matched


def load_classifier(spec: str | None):
    """Загрузить classifier по "module:func" или "path/to/file.py:func" (шов LLM-скоупа)."""
    if not spec:
        return None
    mod_part, _, func = spec.partition(":")
    if not func:
        raise ValueError("--classifier ждёт формат 'module:func' или 'file.py:func'")
    from importlib import import_module, util as _u
    if mod_part.endswith(".py"):
        p = Path(mod_part)
        p = p if p.is_absolute() else ROOT / p
        s = _u.spec_from_file_location(p.stem, p)
        mod = _u.module_from_spec(s)  # type: ignore
        sys.modules[p.stem] = mod
        s.loader.exec_module(mod)  # type: ignore
    else:
        mod = import_module(mod_part)
    fn = getattr(mod, func)
    if not callable(fn):
        raise TypeError(f"{spec} не callable")
    return fn


def analyze(html: str, active_error_types: list[str], rules_meta: list[dict],
            verbless_p75: float, scope_mode: str = "heuristic",
            classifier: Any = None, long_ratio_p90: float = 0.135,
            listish_p90: float = 15.4) -> dict[str, Any]:
    full = strip_html(html)
    prose = prose_only(html)
    words = max(len(WORD_RE.findall(full)), 1)

    flags: list[dict[str, Any]] = []
    # 1) registry-driven error-type проверки (по прозе — штампы/клише живут в тексте, не в таблицах)
    et_to_rules: dict[str, list[str]] = {}
    for m in rules_meta:
        et_to_rules.setdefault(m["error_type"], []).append(m["id"])
    seen_et: set[str] = set()
    for et in active_error_types:
        if et in seen_et:  # дедуп: один error_type — один флаг
            continue
        seen_et.add(et)
        for pat in ERROR_PATTERNS.get(et, []):
            m = pat.search(prose)
            if m:
                flags.append({
                    "error_type": et,
                    "rule_id": ",".join(sorted(set(et_to_rules.get(et, [])))) or None,
                    "severity": "high" if et in HARD_ERROR_TYPES else "medium",
                    "quote": quote_at(prose, m),
                })
                break  # одно попадание на error_type достаточно для флага

    # 2) живостный датчик по прозе (жанро-скоуп: scope_mode) → флаг VB-01, если правило accepted
    signals: dict[str, Any] = {"words": words}
    vb = try_verbless_prose(prose, scope_mode=scope_mode, classifier=classifier)
    if vb and vb.get("verbless_share") is not None:
        signals.update(vb)
        # registry-driven: флаг только если verbless_prose среди accepted error_type (VB-01)
        if "verbless_prose" in active_error_types and vb["verbless_share"] >= verbless_p75:
            flags.append({
                "error_type": "verbless_prose",
                "rule_id": ",".join(sorted(set(et_to_rules.get("verbless_prose", [])))) or None,
                "severity": "medium",  # gate reading_feel — финал за LLM (жанр-справочник)
                "quote": (f"verbless_share({vb.get('scope_mode', scope_mode)})="
                          f"{vb['verbless_share']} ≥ p75={verbless_p75} (проза без таблиц/списков)"),
            })
    elif vb:  # llm без classifier → датчик отложен, не гадаем
        signals.update(vb)
    else:
        signals["verbless_share"] = None
        signals["note_verbless"] = "natasha не установлена — датчик живости пропущен (ядро работает)"

    # 3) ритм / списки: датчики → флаги LN-01 / LS-01, если правила accepted (registry-driven)
    sents = [s for s in SENT_SPLIT.split(full) if s.strip()]
    long_n = sum(1 for s in sents if len(WORD_RE.findall(s)) > 28)
    signals["long_ratio"] = round(long_n / max(len(sents), 1), 3)
    signals["listish_per_1k"] = round(len(LISTISH_RE.findall(html)) / words * 1000, 2)
    if "long_sentence" in active_error_types and signals["long_ratio"] >= long_ratio_p90:
        flags.append({
            "error_type": "long_sentence",
            "rule_id": ",".join(sorted(set(et_to_rules.get("long_sentence", [])))) or None,
            "severity": "medium",  # gate voice_gate
            "quote": f"long_ratio={signals['long_ratio']} ≥ p90={long_ratio_p90} ({long_n}/{len(sents)} >28 слов)",
        })
    if "listish_overuse" in active_error_types and signals["listish_per_1k"] >= listish_p90:
        flags.append({
            "error_type": "listish_overuse",
            "rule_id": ",".join(sorted(set(et_to_rules.get("listish_overuse", [])))) or None,
            "severity": "medium",  # gate reading_feel — жанр-справочник может списки законно
            "quote": f"listish_per_1k={signals['listish_per_1k']} ≥ p90={listish_p90}",
        })

    hard = [f for f in flags if f["severity"] == "high"]
    machine_pre_verdict = "rewrite" if hard else "pass"
    return {
        "flags": flags,
        "signals": signals,
        "machine_pre_verdict": machine_pre_verdict,
        "rewrite_hints": [
            f"{f['error_type']}"
            + (f" (правило {f['rule_id']})" if f["rule_id"] else "")
            + f": «{f['quote']}»"
            for f in hard
        ],
    }


def reading_feel_scaffold(flags: list[dict], signals: dict[str, Any],
                          machine_pre_verdict: str) -> dict[str, Any]:
    """Детерминированный каркас reading_feel — субагент-LLM заполняет одинаково каждый прогон.

    Машина не судит живость: она даёт структуру (оси + вопросы по флагам + правило вердикта),
    LLM вписывает felt/broke_human/keep и подтверждает/переопределяет verdict (§1b контракта).
    """
    vb = signals.get("verbless_share")
    return {
        "status": "pending_llm",
        "protocol": "skald reading_feel v1",
        "instructions_ru": (
            "Прочитай статью глазами читателя мастерской. Заполни оси ниже 2–4 фразами каждую. "
            "По каждому флагу реши: это живо (жанр/сцена) или мёртво (штамп/канцелярит). "
            "Затем подтверди verdict или переопредели его (LLM — финальный судья)."
        ),
        "axes": {"felt": "", "broke_human": "", "keep": "", "wanted_rule": ""},
        "per_flag": [
            {"error_type": f["error_type"], "rule_id": f.get("rule_id"),
             "severity": f["severity"], "quote": f["quote"],
             "ask_ru": "живо или мёртво? что именно чинить (или почему это норма жанра)?"}
            for f in flags
        ],
        "machine_signals_hint": {
            "verbless_share": vb,
            "scope_mode": signals.get("scope_mode"),
            "note_ru": ("verbless — датчик, не приговор: высокий бывает у живого справочника, "
                        "суди по прозе и лиду" if vb is not None else "живостный датчик недоступен"),
        },
        "machine_pre_verdict": machine_pre_verdict,
        "final_verdict_rule_ru": (
            "rewrite, если есть hard-флаг (штамп/клише/впаривание) ИЛИ reading_feel фиксирует "
            "мёртвый слог/потерю сцены; иначе pass. Жанр-справочник с живым лидом → pass."
        ),
        "final_verdict": None,
    }


LOG_HEADER = "# Editorial typical errors log (INLINE → CORPUS)\n"


def append_log(log_path: Path, article_id: str, oe_source: str, flags: list[dict]) -> int:
    if not flags:
        return 0
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    lines: list[str] = []
    for i, f in enumerate(flags):
        sev = f["severity"]
        lines.append(
            f"\n## ERR-{stamp}-{article_id}-{i}\n"
            f"mode: inline\n"
            f"article: {article_id}\n"
            f"found_at: {datetime.now().strftime('%Y-%m-%d')}\n"
            f"oe_source: {oe_source}\n"
            f"severity: {sev}\n"
            f"error_type: {f['error_type']}\n"
            f"rule_id: {f.get('rule_id') or 'n/a'}\n"
            f"quote: \"{f['quote']}\"\n"
            f"reading_feel_note: (машинный пред-скрин — подтвердить reading_feel субагентом)\n"
            f"rewrite_applied: no\n"
        )
    existing = log_path.read_text(encoding="utf-8") if log_path.is_file() else LOG_HEADER
    log_path.write_text(existing + "".join(lines), encoding="utf-8")
    return len(flags)


def main() -> int:
    ap = argparse.ArgumentParser(description="Skald INLINE adapter (agent-agnostic)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--article-dir", type=Path)
    g.add_argument("--article-html", type=Path)
    ap.add_argument("--rules", type=Path, default=ROOT / "shared/editorial-rules/rules.json")
    ap.add_argument("--log", type=Path, default=ROOT / "data/typical-errors-log.md")
    ap.add_argument("--oe-source", default="host-oe")
    ap.add_argument("--scope", default="writer")
    ap.add_argument("--channel", default="blog")
    ap.add_argument("--verbless-p75", type=float, default=0.30,
                    help="порог VB-01: verbless_share прозы (перцентиль корпуса)")
    ap.add_argument("--long-ratio-p90", type=float, default=0.135,
                    help="порог LN-01: доля предложений >28 слов (p90 корпуса)")
    ap.add_argument("--listish-p90", type=float, default=15.4,
                    help="порог LS-01: тегов списка на 1000 слов (p90 корпуса)")
    ap.add_argument("--scope-mode", default="heuristic",
                    choices=["raw", "heuristic", "llm", "hybrid"],
                    help="жанро-скоуп verbless: raw | heuristic(A) | llm(C) | hybrid")
    ap.add_argument("--classifier", default=None,
                    help="callable 'module:func' или 'file.py:func' для scope-mode=llm/hybrid "
                         "(вход list[str] предложений → list[bool] «нарративное»)")
    ap.add_argument("--dry-run", action="store_true", help="не писать в typical-errors-log")
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_args()

    if args.article_dir:
        adir = args.article_dir if args.article_dir.is_absolute() else ROOT / args.article_dir
        html_path = adir / "article.html"
        article_id = adir.name
    else:
        html_path = args.article_html if args.article_html.is_absolute() else ROOT / args.article_html
        article_id = html_path.parent.name

    if not html_path.is_file():
        print(f"skald_inline error: not found {html_path}", file=sys.stderr)
        return 2

    html = html_path.read_text(encoding="utf-8", errors="replace")
    active, meta = load_accepted_error_types(args.rules, args.scope, args.channel)
    classifier = load_classifier(args.classifier)
    result = analyze(html, active, meta, args.verbless_p75,
                     scope_mode=args.scope_mode, classifier=classifier,
                     long_ratio_p90=args.long_ratio_p90, listish_p90=args.listish_p90)

    written = 0
    if not args.dry_run:
        written = append_log(args.log, article_id, args.oe_source, result["flags"])

    handoff = {
        "gate": "skald_inline",
        "adapter": "INLINE",
        "dev_lane": "production_oe_inline",
        "article": str(html_path.relative_to(ROOT) if html_path.is_relative_to(ROOT) else html_path),
        "rules_source": str(args.rules.name),
        "active_error_types": sorted(set(active)),
        "scope_mode": args.scope_mode,
        "verdict": result["machine_pre_verdict"],
        "verdict_note": "machine pre-verdict; reading_feel субагента = опциональный финальный судья",
        "flags": result["flags"],
        "rewrite_hints": result["rewrite_hints"],
        "signals": result["signals"],
        "error_logged": bool(written),
        "errors_written": written,
        "reading_feel": reading_feel_scaffold(
            result["flags"], result["signals"], result["machine_pre_verdict"]),
    }
    text = json.dumps(handoff, ensure_ascii=False, indent=2)
    if args.output:
        out = args.output if args.output.is_absolute() else ROOT / args.output
        out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"skald_inline error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
