# Встройка Skald в хост-OE (Excalibur-compatible)

Skald **не** заменяет Writer / Voice / Publish. Это судья живости + фабрика запретов.

**Сначала настрой:** [START-PROMPT.md](START-PROMPT.md) · заглушки `skald.config.example.json` / `.env.example`.

## Минимальный контракт хоста

| Вход | Выход |
|------|--------|
| `article.html` (одна статья) | `verdict: pass\|rewrite` + `rewrite_hints` |
| каталог статей (CORPUS) | `proposals.json` + anomaly queue |
| `rules.json` (accepted) | критерии для INLINE / рендер в Writer |

Хост **обязан**:

1. Держать свой `rules.json` (скопировать `editorial-rules/rules.example.json` и править).
2. Промоутить `proposed → accepted` **только руками** (operator-gate).
3. Не коммитить секреты и URL бренда в форк Skald.
4. Natasha **опциональна** — см. [DEPENDENCIES.md](DEPENDENCIES.md).

## INLINE в пайплайне статьи

После Writer (и обычно после Voice / humanize), до publish:

```bash
python3 scripts/skald_inline.py \
  --article-dir <path-to-article> \
  --rules <host>/editorial-rules/rules.json \
  --log <host>/data/typical-errors-log.md \
  --oe-source <your-oe-id> \
  -o <article-dir>/skald-inline.json
```

Рекомендация для Director:

- hard-флаги (`stamp`, `hybrid_stamp`, …) → **fail** publish_ready;
- Writer чинит по `rewrite_hints`;
- не дублировать анти-слоп Voice (INLINE ловит сухость/штамп/потерю сцены).

В Cursor Cloud / cron: вызывать из `run-article-gates` или отдельным shell-шагом.

## CORPUS soft hop (опционально)

Не в каждом nightly-write. Паттерн:

```text
после успешного publish
  → python3 scripts/skald_trigger_gate.py -o /tmp/skald-trigger.json
  → if should_run: Task(skald, model: claude-opus-4-8-thinking-low) mode=corpus
  → пишет только proposals.json
  → python3 scripts/skald_trigger_gate.py --record-corpus
  → fail CORPUS ≠ BLOCKER статьи
```

Порог A3 по умолчанию: **7 статей или 7 дней** (`data/skald-state.json`).

Отключить: `EXCALIBUR_SKALD_CORPUS=0`.

**Модель CORPUS / reading_feel:** см. [CONFIG.md § Model](CONFIG.md) — дефолт `claude-opus-4-8-thinking-low` (cross-model ≠ Writer).

## Рендер правил в промпт Writer

```bash
python3 scripts/render_editorial_rules.py \
  --rules <host>/editorial-rules/rules.json \
  --scope writer --channel blog
```

Вставить блок «Действующие правила» в system/prompt Writer.

## Cursor Task

```text
Task(skald, model: claude-opus-4-8-thinking-low)
mode: corpus | inline
article_dir / articles_dir: …
oe_source: <host-oe-id>
```

См. `.cursor/agents/skald.md` и `.cursor/skills/skald/SKILL.md`.

## Что не тащить из хоста

- URL магазина / WP / Bitrix
- credentials, `.env`, API keys
- статьи и медиа конкретного бренда
- плагины темы и деплой-скрипты сайта

Skald — библиотека + агент. Хост-OE подключает пути и свой канон живого слога.
