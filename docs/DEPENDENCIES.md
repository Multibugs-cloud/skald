# Внешние зависимости — оригинальные репозитории

Чтобы не искать при встройке в Excalibur / хост-OE. Skald **не вендорит** эти проекты — ставятся через pip / вызываются опционально.

## Natasha (НН) — обязательна для живостного датчика

Мета-пакет `natasha` тянет стек сам; ниже — канонические репо на случай отладки/пиннинга.

| Компонент | Роль в Skald | Оригинал |
|-----------|--------------|----------|
| **natasha** | morph/syntax wrapper, `verbless_prose` | https://github.com/natasha/natasha |
| **razdel** | сегментация предложений | https://github.com/natasha/razdel |
| **slovnet** | morph + syntax модели | https://github.com/natasha/slovnet |
| **navec** | embeddings для Slovnet | https://github.com/natasha/navec |
| **yargy** | правила (тянется с natasha) | https://github.com/natasha/yargy |
| обзор стека | статья | https://habr.com/ru/articles/516098/ |

Установка (как в Cloud OE):

```bash
pip install -r requirements.txt
# эквивалент: pip install "natasha>=1.6.0"
```

Без НН: INLINE/CORPUS regex-штампы работают; датчик `verbless_prose` пропускается.

## Главред (Glvrd) — опционально, sanity-only

**Не KPI и не блокер.** Высокий балл Главреда ≠ «живо» (см. [ANTI-COLLAPSE.md](ANTI-COLLAPSE.md) принцип Anti-perplexity).

| Что | Ссылка |
|-----|--------|
| Сайт / редактор | https://glvrd.ru/ |
| HTTP API (open source proxy/client) | https://github.com/shvetsgroup/glvrd-http-api |
| Инфостиль (контекст) | https://pishisokrashai.ru/ |

Если хост подключает клиент к `api.glvrd.ru` / своему proxy — только как дополнительный сенсор в CORPUS/sensors, не как цель оптимизации.

## Прочее (тоже по ссылке)

| Инструмент | Зачем | Оригинал |
|------------|-------|----------|
| **yt-dlp** | `skald_yt_ingest.py` — субтитры + комменты | https://github.com/yt-dlp/yt-dlp |

```bash
pip install yt-dlp
```
