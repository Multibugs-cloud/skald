# Внешние зависимости — оригинальные репозитории

Skald **не вендорит** эти проекты. Ставятся опционально через отдельные requirements-файлы.

| Файл | Что ставит |
|------|------------|
| `requirements.txt` | пусто (ядро = stdlib) |
| `requirements-natasha.txt` | Natasha / НН |
| `requirements-ytdlp.txt` | yt-dlp |

Полный опрос настроек: [START-PROMPT.md](START-PROMPT.md).

## Natasha (НН) — **опционально**

Нужна только для живостного датчика `verbless_prose` (morph/syntax).  
Без НН: INLINE/CORPUS **работают** (regex-штампы, listish, long sentence); датчик verbless пропускается.

| Компонент | Роль в Skald | Оригинал |
|-----------|--------------|----------|
| **natasha** | morph/syntax wrapper | https://github.com/natasha/natasha |
| **razdel** | сегментация предложений | https://github.com/natasha/razdel |
| **slovnet** | morph + syntax модели | https://github.com/natasha/slovnet |
| **navec** | embeddings для Slovnet | https://github.com/natasha/navec |
| **yargy** | правила (тянется с natasha) | https://github.com/natasha/yargy |
| обзор стека | статья | https://habr.com/ru/articles/516098/ |

```bash
pip install -r requirements-natasha.txt
# эквивалент: pip install "natasha>=1.6.0"
```

Первый запуск может скачать модели Navec/Slovnet (нужен сеть).

## Главред (Glvrd) — опционально, sanity-only

**Не KPI и не блокер.** Высокий балл Главреда ≠ «живо» (см. [ANTI-COLLAPSE.md](ANTI-COLLAPSE.md)).

| Что | Ссылка |
|-----|--------|
| Сайт / редактор | https://glvrd.ru/ |
| HTTP API (open source proxy/client) | https://github.com/shvetsgroup/glvrd-http-api |
| Инфостиль (контекст) | https://pishisokrashai.ru/ |

В pip Skald **не** ставится. Хост подключает клиент сам, если нужно.

## yt-dlp — опционально (YouTube → кандидаты gold)

| Инструмент | Зачем | Оригинал |
|------------|-------|----------|
| **yt-dlp** | `skald_yt_ingest.py` | https://github.com/yt-dlp/yt-dlp |

```bash
pip install -r requirements-ytdlp.txt
```

Скрипт **не** пишет карточки в `human-gold/` сам — только сырьё + `_candidates.md`.
