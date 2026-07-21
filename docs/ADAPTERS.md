# Адаптеры INLINE и CORPUS

## INLINE

Машинный пред-скрин одной статьи по **accepted** правилам.

```bash
python3 scripts/skald_inline.py --article-html examples/articles/sample.html \
  --rules editorial-rules/rules.example.json --dry-run
```

| Поле JSON | Смысл |
|-----------|--------|
| `verdict` | `pass` \| `rewrite` (machine pre-verdict) |
| `flags` | сработавшие error_type |
| `rewrite_hints` | что отдать Writer |
| `reading_feel` | scaffold для LLM-судьи (опционально) |

Живостный датчик `verbless_prose` — через **Natasha (НН)**, если установлена; иначе датчик пропускается (ядро остаётся валидным).

## CORPUS

Ретроспектива корпуса → аномалии → кандидаты правил.

Типичный цикл агента:

1. `skald_corpus_scan.py` — штампы / клише по HTML  
2. `skald_corpus_aggregate.py` — error_type в ≥3 статьях → ANOM  
3. LLM `reading_feel` (**иная** модель, чем Writer; дефолт репо: `claude-opus-4-8-thinking-low`, см. [CONFIG.md](CONFIG.md))  
4. запись в `proposals.json` (`status: proposed`)  
5. dry-run на эталонах (хост: voice/humanize — опционально)  
6. `--record-corpus` обновляет порог A3  

Вызов в Cursor:

```text
Task(skald, model: claude-opus-4-8-thinking-low)
mode: corpus
```

**Запрет:** CORPUS не пишет в `rules.json`.

## Trigger A3

```bash
python3 scripts/skald_trigger_gate.py -o /tmp/skald-trigger.json
```

`should_run` = (статей с last_corpus ≥ `min_articles`) **или** (дней ≥ `min_days`).

Состояние: `data/skald-state.json` (см. example).

## Вспомогательные скрипты

| Скрипт | Назначение |
|--------|------------|
| `skald_diversity.py` | diversity-alarm по корпусу |
| `skald_corpus_distance.py` | дистанция к human-gold |
| `skald_reading_feel.py` | пакет судьи + gold-set |
| `skald_yt_ingest.py` | YouTube → сырьё для human-gold |
| `skald_sensors.py` | опц. сенсоры (Natasha) |
| `render_editorial_rules.py` | блок правил для Writer |
