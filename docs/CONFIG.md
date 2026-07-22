# Конфигурация Skald

**Онбординг с опросом всех пунктов:** [START-PROMPT.md](START-PROMPT.md) · команда Cursor `/skald-start`  
**Заглушки:** [`skald.config.example.json`](../skald.config.example.json) · [`.env.example`](../.env.example)

## Зависимости

```bash
pip install -r requirements.txt          # ядро (stdlib) — файл пустой намеренно
pip install -r requirements-natasha.txt  # ОПЦ. Natasha / НН
pip install -r requirements-ytdlp.txt    # ОПЦ. YouTube ingest
```

**Оригиналы репозиториев:** [DEPENDENCIES.md](DEPENDENCIES.md)

| Стек | Статус | Ссылка |
|------|--------|--------|
| Natasha (НН) | **опционально** · `verbless_prose` | https://github.com/natasha/natasha |
| Главред API | опц., sanity-only, **не KPI** | https://github.com/shvetsgroup/glvrd-http-api · https://glvrd.ru/ |
| yt-dlp | опц., YouTube ingest | https://github.com/yt-dlp/yt-dlp |

## Переменные окружения

| Env | Смысл |
|-----|--------|
| `EXCALIBUR_SKALD_INLINE=0` | выключить INLINE в хост-gates (если хост читает) |
| `EXCALIBUR_SKALD_CORPUS=0` | выключить CORPUS soft hop / trigger |
| `EXCALIBUR_SKALD_ALLOW_GIT=yes` | разрешить durable git норм (редко; по умолчанию нет) |
| `SKALD_OE_SOURCE` | opaque id хоста (см. `.env.example`) |

Имена с префиксом `EXCALIBUR_` совместимы с экосистемой Excalibur; хост может маппить свои.

## Model (LLM для CORPUS / reading_feel)

Машинный слой (`skald_inline.py`, `skald_corpus_scan.py`, aggregate, trigger) — **без LLM**.

| Где задать | Рекомендация |
|------------|--------------|
| `.cursor/agents/skald.md` → `model:` | **`claude-opus-4-8-thinking-low`** |
| Вызов `Task(skald, model: …)` | тот же slug |
| Хост Writer | **другая** модель — cross-model |

См. [MODEL-PREFERENCES.md](MODEL-PREFERENCES.md).

## Пороги (A3 / датчики)

Скопируйте `data/skald-state.example.json` → `data/skald-state.json`:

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
| `--verbless-p75` | ~0.30 | порог verbless_share (нужна Natasha) |
| `--long-ratio-p90` | 0.135 | доля длинных предложений |
| `--listish-p90` | 15.4 | списки на 1k слов |
| `--scope-mode` | `heuristic` | raw \| heuristic \| llm \| hybrid |

Полная карта knobs: `skald.config.example.json`.

## Пути по умолчанию

| Путь | Назначение |
|------|------------|
| `editorial-rules/rules.example.json` | шаблон accepted → копировать в `rules.json` |
| `editorial-rules/proposals.example.json` | шаблон proposed (LS-01 staging) |
| `examples/human-gold/` | формат карточек gold (обезличенный) |
| `data/human-gold/` | рабочие якоря хоста (в git не коммитить) |
| `data/articles/` | корпус HTML |
| `data/skald-state.json` | trigger A3 |

## Natasha (НН)

**Опциональна.** Без неё INLINE/CORPUS scan + regex-штампы работают; `verbless_prose` пропускается.

- Пакет: https://github.com/natasha/natasha  
- razdel / slovnet / navec / yargy — [DEPENDENCIES.md](DEPENDENCIES.md)
