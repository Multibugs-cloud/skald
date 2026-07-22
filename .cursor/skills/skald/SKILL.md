---
name: skald
description: "Skald — judge of living prose; INLINE gate + CORPUS proposals for Excalibur OE. Agent-agnostic."
---

# Skald (Excalibur-compatible)

**Agent:** `.cursor/agents/skald.md` (`model: claude-opus-4-8-thinking-low`)  
**Onboarding:** `docs/START-PROMPT.md` · Cursor `/skald-start`  
**Docs:** `docs/INTEGRATION.md`, `docs/ADAPTERS.md`, `docs/CONFIG.md`, `docs/DEPENDENCIES.md` (Natasha optional), `docs/ANTI-COLLAPSE.md`

## When to call

| Situation | Mode |
|-----------|------|
| First-time host setup | follow `docs/START-PROMPT.md` |
| After Writer in host OE | `inline` |
| Soft hop after publish (A3 trigger) | `corpus` |
| Operator asks to merge duplicate bans | `rule-merge` |

## Optional stacks

- Natasha: `pip install -r requirements-natasha.txt` · https://github.com/natasha/natasha
- yt-dlp: `pip install -r requirements-ytdlp.txt` · https://github.com/yt-dlp/yt-dlp
- Glavred: not via pip · sanity-only · docs/DEPENDENCIES.md

## Model

CORPUS / optional LLM `reading_feel`: **`claude-opus-4-8-thinking-low`** (cross-model ≠ host Writer).  
Override: `Task(skald, model: <slug>)`. Machine scripts have no LLM.

## Commands

```bash
python3 scripts/skald_inline.py --article-dir <dir> -o <dir>/skald-inline.json
python3 scripts/skald_trigger_gate.py -o /tmp/skald-trigger.json
python3 scripts/skald_corpus_scan.py --articles-dir data/articles --dry-run
python3 scripts/skald_yt_ingest.py --video <URL> -o data/yt-ingest
python3 scripts/render_editorial_rules.py --scope writer --channel blog
```

## Forbidden

- Writing `rules.json` from CORPUS
- Auto-promoting YouTube candidates to gold-set
- Shipping host secrets into this package
- Nested Task
