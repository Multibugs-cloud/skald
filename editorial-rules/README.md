# Editorial rules registry

| File | Status | Who writes | Who reads |
|------|--------|------------|-----------|
| `rules.json` | `accepted` | operator (promotion) | OE Writer + Skald INLINE |
| `proposals.json` | `proposed` | Skald CORPUS | operator review |
| `../schemas/editorial-rule.schema.json` | schema | — | validator |

Copy `*.example.json` → `rules.json` / `proposals.json` in the host OE (or keep paths via CLI).

## Flow

```text
CORPUS → proposals.json (proposed)
            │  operator OK
            ▼
       rules.json (accepted)
OE Writer / INLINE ← only accepted
```

## Render

```bash
python3 scripts/render_editorial_rules.py --scope writer --channel blog
```

Reads **only** `accepted`.
