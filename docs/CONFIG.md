# Конфигурация Skald

## Зависимости

```bash
pip install -r requirements.txt   # natasha — живостный датчик
pip install yt-dlp                # только для skald_yt_ingest.py
```

**Оригиналы репозиториев (не искать вручную):** [docs/DEPENDENCIES.md](DEPENDENCIES.md)

| Стек | Статус в Skald | Быстрая ссылка |
|------|----------------|----------------|
| Natasha (НН) | нужна для `verbless_prose` | https://github.com/natasha/natasha |
| Главред API | опц., sanity-only, **не KPI** | https://github.com/shvetsgroup/glvrd-http-api · https://glvrd.ru/ |
| yt-dlp | опц., YouTube ingest | https://github.com/yt-dlp/yt-dlp |

**Главред** не требуется для работы INLINE/CORPUS. Если появится клиент у хоста — только sanity-сенсор, не блокер.

## Переменные окружения

| Env | Смысл |
|-----|--------|
| `EXCALIBUR_SKALD_INLINE=0` | выключить INLINE в хост-gates (если хост читает) |
| `EXCALIBUR_SKALD_CORPUS=0` | выключить CORPUS soft hop / trigger |
| `EXCALIBUR_SKALD_ALLOW_GIT=yes` | разрешить durable git норм (редко; по умолчанию нет) |

Имена с префиксом `EXCALIBUR_` совместимы с экосистемой Excalibur; хост может маппить свои.

## Model (LLM для CORPUS / reading_feel)

Машинный слой (`skald_inline.py`, `skald_corpus_scan.py`, aggregate, trigger) — **без LLM**.

LLM нужен только для:

- `reading_feel` (судья живости)
- CORPUS: ANOM → текст proposals / handoff

| Где задать | Рекомендация |
|------------|--------------|
| `.cursor/agents/skald.md` → `model:` | **`claude-opus-4-8-thinking-low`** (дефолт репо) |
| Вызов `Task(skald, model: …)` | тот же slug; перекрывает frontmatter |
| Хост Writer | **другая** модель (`inherit` / sonnet / …) — cross-model |

Приоритет: **параметр Task > frontmatter агента > inherit от Director**.

Сменить модель у себя: поменяй оба места (agent + cron/prompt хоста), иначе останется старый дефолт.

**По режимам (inline / corpus / rule-merge / article):** см. [MODEL-PREFERENCES.md](MODEL-PREFERENCES.md).

## Пороги (A3 / датчики)

В `data/skald-state.json`:

```json
{
  "min_articles": 7,
  "min_days": 7,
  "articles_at_last_corpus": 0,
  "last_corpus_at": null
}
```

INLINE CLI:

| Флаг | Default | Смысл |
|------|---------|--------|
| `--verbless-p75` | ~0.30 | порог verbless_share |
| `--long-ratio-p90` | 0.135 | доля длинных предложений |
| `--listish-p90` | 15.4 | списки на 1k слов |
| `--scope-mode` | `heuristic` | raw \| heuristic \| llm \| hybrid |

## Пути по умолчанию (в этом репо)

| Путь | Назначение |
|------|------------|
| `editorial-rules/rules.json` | действующие (accepted) — у хоста свой файл |
| `editorial-rules/proposals.json` | кандидаты CORPUS |
| `data/articles/` | корпус HTML |
| `data/typical-errors-log.md` | лог INLINE |
| `data/anomaly-queue.md` | ANOM CORPUS |
| `data/human-gold/` | человеческие якоря |
| `data/yt-ingest/` | сырьё YouTube (не auto-promote) |
| `data/skald-state.json` | trigger state |

Хост-OE подставляет свои абсолютные/относительные пути через CLI-флаги.

## Natasha (НН)

Нужна для `verbless_prose` / syntax. Без неё INLINE/CORPUS scan + regex-штампы работают; живостный датчик пропускается.

- Пакет: https://github.com/natasha/natasha  
- razdel / slovnet / navec / yargy — см. [DEPENDENCIES.md](DEPENDENCIES.md)

Первый запуск может скачать модели Navec/Slovnet (нужен сеть в Cloud VM).
