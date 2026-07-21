#!/usr/bin/env python3
"""Skald YT ingest — забор живой человеческой речи с YouTube для gold-set / customer-voice.

LOCAL DEV ONLY. Тянет через yt-dlp авто-субтитры (речь) + комментарии (язык клиентов),
чистит VTT в плоский текст, сортирует комменты по лайкам и складывает сырьё + черновики-кандидаты.

Принцип human-anchor (docs/SKALD-ANTI-COLLAPSE-PRINCIPLES.md §2, §4.5):
  модуль НЕ пишет карточки в human-gold/ сам — только готовит материал и `_candidates.md`;
  оператор вручную промоутит достойное в gold-set. Так якорь остаётся человеческим.

Зависимости: yt-dlp на PATH (или `python -m yt_dlp`). API-ключ не нужен.

Usage:
  # одно видео: транскрипт + топ-80 комментов
  python scripts/skald_yt_ingest.py --video "https://www.youtube.com/watch?v=<ID>"

  # канал/плейлист: последние N видео
  python scripts/skald_yt_ingest.py --channel "<channel_url>" --max-videos 5

  # без комментов, другой язык субтитров, свой выход
  python scripts/skald_yt_ingest.py --video <URL> --no-comments --lang ru -o <dir>
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data/yt-ingest"

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+")
WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9\-]+", re.U)


def yt_dlp_base() -> list[str]:
    """yt-dlp как бинарь на PATH или как модуль python."""
    from shutil import which
    if which("yt-dlp"):
        return ["yt-dlp"]
    return [sys.executable, "-m", "yt_dlp"]


def run(cmd: list[str], cwd: Path) -> tuple[int, str, str]:
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout or ""), (proc.stderr or "")


def _last_id(stdout: str) -> str | None:
    for ln in reversed(stdout.splitlines()):
        ln = ln.strip()
        if re.fullmatch(r"[\w-]{6,}", ln):
            return ln
    return None


def clean_vtt(vtt: Path) -> str:
    """YouTube auto-VTT → плоский текст (dedup катящихся дублей + снятие тегов)."""
    out: list[str] = []
    prev = None
    for raw in vtt.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw.strip()
        if not s or s.startswith(("WEBVTT", "Kind:", "Language:")) or "-->" in s:
            continue
        s = TAG_RE.sub("", s).strip()
        if not s or s == prev:
            continue
        if prev and s.startswith(prev):
            s = s[len(prev):].strip()
        if not s or s == prev:
            continue
        out.append(s)
        prev = TAG_RE.sub("", raw.strip()).strip()
    return WS_RE.sub(" ", " ".join(out)).strip()


def top_comments(info: dict[str, Any], limit: int) -> list[dict[str, Any]]:
    cs = info.get("comments") or []
    top = [c for c in cs if c.get("parent") in (None, "root")]
    top.sort(key=lambda c: (c.get("like_count") or 0), reverse=True)
    return top[:limit]


def ingest_video(video_url: str, out_root: Path, lang: str,
                 comments: int, want_comments: bool) -> dict[str, Any]:
    base = yt_dlp_base()
    # id заранее — чтобы папка была осмысленной (только stdout, warnings идут в stderr)
    rc, sout, _serr = run(base + ["--skip-download", "--print", "%(id)s", video_url], ROOT)
    vid = _last_id(sout) or "video"
    vdir = out_root / vid
    vdir.mkdir(parents=True, exist_ok=True)
    tmpl = "%(id)s.%(ext)s"

    result: dict[str, Any] = {"video_id": vid, "url": video_url, "dir": str(vdir.relative_to(ROOT))}

    # 1) субтитры (речь)
    run(base + ["--skip-download", "--write-auto-subs", "--sub-langs", lang,
                "--sub-format", "vtt", "-o", tmpl, video_url], vdir)
    vtt = vdir / f"{vid}.{lang}.vtt"
    if vtt.is_file():
        text = clean_vtt(vtt)
        (vdir / f"{vid}.transcript.txt").write_text(text, encoding="utf-8")
        result["transcript_words"] = len(text.split())
        result["transcript_file"] = f"{vdir.name}/{vid}.transcript.txt"
    else:
        result["transcript_words"] = 0
        result["transcript_note"] = f"нет авто-субтитров '{lang}' (см. --list-subs)"

    # 2) комментарии (язык клиентов)
    result["comments_written"] = 0
    if want_comments:
        run(base + ["--skip-download", "--write-comments",
                    "--extractor-args", f"youtube:max_comments={comments},all,{comments}",
                    "-o", tmpl, video_url], vdir)
        info_path = vdir / f"{vid}.info.json"
        if info_path.is_file():
            info = json.loads(info_path.read_text(encoding="utf-8", errors="replace"))
            top = top_comments(info, comments)
            lines = [f"# Комментарии — {info.get('title', vid)}", f"", f"URL: {video_url}", ""]
            for c in top:
                txt = WS_RE.sub(" ", (c.get("text") or "")).strip()
                lines.append(f"- [{c.get('like_count') or 0}♥] {c.get('author', '?')}: {txt}")
            (vdir / f"{vid}.comments.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
            result["comments_written"] = len(top)
            result["comments_file"] = f"{vdir.name}/{vid}.comments.md"
            result["title"] = info.get("title", "")

    write_candidates(vdir, vid, result)
    return result


def write_candidates(vdir: Path, vid: str, result: dict[str, Any]) -> None:
    """Черновики для оператора — НЕ карточки gold-set (human-anchor: промоутит человек)."""
    lines = [
        f"# Кандидаты gold-set / customer-voice — {result.get('title', vid)}",
        "",
        "> Черновик машины. Оператор отбирает живое → карточки в `human-gold/` вручную",
        "> (принцип human-anchor: gold-set курирует человек, не скрипт).",
        "",
    ]
    tr = vdir / f"{vid}.transcript.txt"
    if tr.is_file():
        text = tr.read_text(encoding="utf-8", errors="replace")
        sents = [s.strip() for s in SENT_SPLIT.split(text) if len(WORD_RE.findall(s)) >= 8]
        sents.sort(key=lambda s: len(WORD_RE.findall(s)), reverse=True)
        lines.append("## Транскрипт — длинные смысловые фразы (кандидаты в оси сцена/конкретика)")
        for s in sents[:8]:
            lines.append(f"- {s}")
        lines.append("")
    cm = vdir / f"{vid}.comments.md"
    if cm.is_file():
        lines.append("## Комментарии — топ по лайкам (кандидаты в разговорность + customer-voice)")
        lines.append(f"См. `{vid}.comments.md` (полный список).")
        lines.append("")
    (vdir / f"{vid}._candidates.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def list_channel_videos(channel_url: str, max_videos: int) -> list[str]:
    base = yt_dlp_base()
    rc, sout, _serr = run(base + ["--flat-playlist", "--skip-download", "--print", "%(id)s",
                                  "--playlist-end", str(max_videos), channel_url], ROOT)
    ids = [ln.strip() for ln in sout.splitlines() if re.fullmatch(r"[\w-]{6,}", ln.strip())]
    return [f"https://www.youtube.com/watch?v={i}" for i in ids[:max_videos]]


def main() -> int:
    ap = argparse.ArgumentParser(description="Skald YT ingest (LOCAL DEV): речь+комменты → gold-set сырьё")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--video", help="URL одного видео")
    g.add_argument("--channel", help="URL канала/плейлиста (последние N видео)")
    ap.add_argument("--max-videos", type=int, default=5, help="для --channel: сколько последних видео")
    ap.add_argument("--lang", default="ru", help="язык субтитров (default ru)")
    ap.add_argument("--comments", type=int, default=80, help="сколько топ-комментов забрать")
    ap.add_argument("--no-comments", action="store_true", help="не тянуть комментарии")
    ap.add_argument("-o", "--out", type=Path, default=DEFAULT_OUT, help="каталог выгрузки")
    args = ap.parse_args()

    out_root = args.out if args.out.is_absolute() else ROOT / args.out
    out_root.mkdir(parents=True, exist_ok=True)
    want_comments = not args.no_comments

    urls = [args.video] if args.video else list_channel_videos(args.channel, args.max_videos)
    if not urls:
        print("skald_yt_ingest: не нашёл видео по URL", file=sys.stderr)
        return 2

    results = []
    for u in urls:
        print(f"[ingest] {u}")
        r = ingest_video(u, out_root, args.lang, args.comments, want_comments)
        print(f"  words={r.get('transcript_words')} comments={r.get('comments_written')} -> {r['dir']}")
        results.append(r)

    payload = {
        "gate": "skald_yt_ingest",
        "dev_lane": "local-only",
        "out_root": str(out_root.relative_to(ROOT) if out_root.is_relative_to(ROOT) else out_root),
        "videos": results,
        "note_ru": "сырьё для gold-set/customer-voice; карточки промоутит оператор вручную",
    }
    (out_root / "ingest-summary.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"skald_yt_ingest error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
