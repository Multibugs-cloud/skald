# Skald

<p align="center">
  <img src="design/skald-hero-scandinavian.png" alt="Скальд — судья живости текста" width="100%">
</p>

**Скальд** — agent-agnostic судья живости текста для OE (Excalibur и совместимые пайплайны).

Один мозг, два адаптера:

| Адаптер | Роль |
|---------|------|
| **INLINE** | одна свежая статья → `pass` / `rewrite` + hints |
| **CORPUS** | весь корпус → дрейф / штампы → `proposals` (не auto-merge в rules) |

Петля обучения (с человеческим якорем):

```text
INLINE → typical-errors-log
  → CORPUS агрегирует (≥3)
  → proposals.json
  → оператор ОК → rules.json
  → снова кормит INLINE / Writer
```

> Не самообучающийся писатель. Банит свои штампы, сверяет с человеческим якорем.  
> Подробно: [docs/ANTI-COLLAPSE.md](docs/ANTI-COLLAPSE.md).

Краткий one-pager (без бренда хоста): [design/skald-presentation.html](design/skald-presentation.html).

## Для кого

- Хост-OE на базе **Excalibur** (в т.ч. пайплайн Хорошева)
- Любой блог/контент-завод, где есть `article.html` + реестр правил

**Этот репозиторий не содержит** настроек, контента и секретов конкретного сайта (магазин, WP, Bitrix, ключи API).

## Быстрый старт

```bash
pip install -r requirements.txt
# опц. для YouTube-ingest живой речи:
pip install yt-dlp

# машинный INLINE по одной статье
python3 scripts/skald_inline.py \
  --article-html examples/articles/sample.html \
  --rules editorial-rules/rules.example.json \
  --oe-source host-oe \
  --dry-run

# рендер accepted-правил в блок для Writer
python3 scripts/render_editorial_rules.py \
  --rules editorial-rules/rules.example.json \
  --scope writer --channel blog
```

## Документация

| Док | Содержание |
|-----|------------|
| [docs/INTEGRATION.md](docs/INTEGRATION.md) | встройка в Excalibur / хост-OE |
| [docs/ADAPTERS.md](docs/ADAPTERS.md) | INLINE, CORPUS, trigger A3 |
| [docs/CONFIG.md](docs/CONFIG.md) | env, пороги, Natasha, Главред |
| [docs/MODEL-PREFERENCES.md](docs/MODEL-PREFERENCES.md) | **модели по режимам** inline / corpus / rule-merge / article |
| [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md) | **ссылки на оригиналы НН / Главред API / yt-dlp** |
| [docs/YOUTUBE-INGEST.md](docs/YOUTUBE-INGEST.md) | забор живой речи с YouTube → gold-set |
| [docs/ANTI-COLLAPSE.md](docs/ANTI-COLLAPSE.md) | принципы anti-collapse / human-anchor |
| [editorial-rules/README.md](editorial-rules/README.md) | реестр правил proposed → accepted |

## Cursor

- Agent: [`.cursor/agents/skald.md`](.cursor/agents/skald.md)
- Skill: [`.cursor/skills/skald/SKILL.md`](.cursor/skills/skald/SKILL.md)

Вызов: `Task(skald, model: claude-opus-4-8-thinking-low)` с `mode: inline|corpus`.  
Модель CORPUS/reading_feel: **`claude-opus-4-8-thinking-low`** (см. [docs/CONFIG.md](docs/CONFIG.md) § Model) — должна отличаться от Writer.

## Структура

```text
scripts/           машинный слой (stdlib + опц. Natasha)
editorial-rules/   пример rules / proposals
schemas/           JSON Schema
data/              рабочие пути по умолчанию (пусто в git)
examples/          образец article.html
design/            hero + presentation HTML
docs/              интеграция и принципы
.cursor/           agent + skill
```

## Лицензия

MIT — см. [LICENSE](LICENSE).
