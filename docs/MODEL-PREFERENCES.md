# Model preferences — по режимам Skald

Agent-agnostic рекомендации для хост-OE (Cursor Task).  
**Не** таблица всего пайплайна сайта (Writer / Dzen / Social) — только задачи Скальда.

Машинный слой (`skald_inline.py`, `skald_corpus_scan.py`, aggregate, trigger, yt-ingest) — **без LLM**.

## Рекомендуемые slug (Cursor, 2026-07)

| Mode | LLM? | Рекомендуемая модель | Зачем |
|------|------|----------------------|--------|
| **inline** (machine в gates) | нет | — | только Python |
| **inline** + optional `reading_feel` | да | `claude-opus-4-8-thinking-low` | судья ≠ Writer; low = дешевле Opus |
| **corpus** | да (feel + proposals) | `claude-opus-4-8-thinking-low` | дрейф / ANOM / proposals |
| **rule-merge** | да | `claude-opus-4-8-thinking-low` | сжатие дублей норм (как CORPUS) |
| **article** (local scorecard) | да | `claude-opus-4-8-thinking-low` | тот же судья; не production hot-path |

Дефолт агента: `.cursor/agents/skald.md` → `model: claude-opus-4-8-thinking-low`.

Вызов:

```text
Task(skald, model: claude-opus-4-8-thinking-low)
mode: corpus | inline | rule-merge | article
```

## Жёсткие правила

1. **Cross-model:** модель Скальда (LLM) ≠ модель хост-Writer.  
   Пример: Writer `claude-sonnet-5-thinking-high` → Skald `claude-opus-4-8-thinking-low`.
2. Не ставить Скальда на `composer-*-fast` / `gemini-*-flash` — это оркестрация и короткие тексты, не судья живости.
3. Не ставить Скальда на ту же Sonnet, что пишет статью «для экономии одного семейства».
4. Промпшен `proposals → rules` — оператор, не модель.

## Что хост настраивает у себя

Полная матрица ролей сайта (Research, Dzen, Social, Fixer…) — **в репозитории хоста**, не здесь.  
В этом пакете — только режимы Skald выше + [CONFIG.md](CONFIG.md) § Model.
