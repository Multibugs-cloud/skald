# Editorial rules registry

| File | Status | Who writes | Who reads |
|------|--------|------------|-----------|
| `rules.example.json` | template → copy to `rules.json` | maintainers | host onboarding |
| `proposals.example.json` | template staging (LS-01) | maintainers | operator review demo |
| `rules.json` | `accepted` (local, gitignored) | operator | OE Writer + Skald INLINE |
| `proposals.json` | `proposed` (local, gitignored) | Skald CORPUS | operator review |

Canonical copies also under `shared/editorial-rules/*.example.json`.

## Flow

```text
CORPUS → proposals.json (proposed)
            │  operator OK
            ▼
       rules.json (accepted)
OE Writer / INLINE ← only accepted
```

Onboarding: [docs/START-PROMPT.md](../docs/START-PROMPT.md).

## Render

```bash
python3 scripts/render_editorial_rules.py \
  --rules editorial-rules/rules.example.json \
  --scope writer --channel blog
```

Reads **only** `accepted`.
