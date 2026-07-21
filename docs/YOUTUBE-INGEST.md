# YouTube ingest — живая речь для human-gold

Скрипт: `scripts/skald_yt_ingest.py`.

## Зачем

Принцип **human-anchor** (см. ANTI-COLLAPSE): позитивные критерии живости нельзя выводить из LLM-статей. Нужна **человеческая** речь — транскрипты, комментарии зрителей, отзывы.

Скрипт **не** пишет карточки в `data/human-gold/` сам. Он готовит сырьё + `_candidates.md`; оператор вручную промоутит достойное в gold-set.

## Зависимости

```bash
pip install yt-dlp
# или: yt-dlp на PATH
```

API-ключ YouTube **не нужен** (субтитры + комменты через yt-dlp).

## Примеры

```bash
# одно видео: авто-субтитры + топ-комменты
python3 scripts/skald_yt_ingest.py \
  --video "https://www.youtube.com/watch?v=<ID>" \
  -o data/yt-ingest

# канал / плейлист: последние N видео
python3 scripts/skald_yt_ingest.py \
  --channel "<channel_or_playlist_url>" \
  --max-videos 5 \
  -o data/yt-ingest

# только речь, без комментов
python3 scripts/skald_yt_ingest.py --video <URL> --no-comments --lang ru
```

## Что получается

```text
data/yt-ingest/<video-id>/
  transcript.txt      # очищенный VTT
  comments.json       # топ по лайкам
  _candidates.md      # черновики для ручного отбора в gold-set
  meta.json           # title, url, lang
```

## Политика

1. Не класть в публичный форк приватные/клиентские ролики без права.  
2. Не автопромоутить `_candidates` в rules или human-gold.  
3. Помечать источник в карточке gold-set: `youtube_transcript` / `youtube_comment`.  
4. Gold-set ≥10 человеческих фрагментов — рабочий минимум для cross-model judge.

Связанные скрипты: `skald_reading_feel.py` (якоря), `skald_corpus_distance.py` (дистанция к gold).
