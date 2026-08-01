# Skald-Form — контракт (1 страница)

**Статус:** draft spec · без кода  
**Связь:** [ANTI-COLLAPSE](ANTI-COLLAPSE.md) · [INTEGRATION](INTEGRATION.md) · [SGGA](SGGA.md) · уровни детекции 1–5  
**Роль:** надстройка Скальда на **форму речи** (каркасы, масштаб рассуждения, ротация жанров) — не второй Writer.

> **Одной фразой.** Skald-Form следит, чтобы корпус не схлопывался в один смысловой скелет («сцена → ловушка → чек-лист»), накапливает опыт только через human-якоря + operator-gate, и отдаёт Excalibur **ограничения формы** при сохранённых целях **SGGA** (SEO · Geo · GenEO · AI).

---

## 1. Агенты (или режимы одного `skald`)

| ID | Вызов | Когда | Пишет | Не пишет |
|----|--------|-------|-------|----------|
| **skald-form** `inline` | после Writer / рядом с phrase-INLINE | одна статья | `skald-form-inline.json` + hints | HTML, `rules.json` |
| **skald-form** `corpus` | soft hop (как A3) / по запросу | корпус | `form-proposals.json` | `form-registry.json` (accepted) |
| **skald-form** `ingest` | по запросу оператора | YT/комменты/отзывы | кандидаты `human-gold` / voice | auto-promote в gold |

**Рекомендация упаковки:** сначала **режимы** существующего `Task(skald)` (`form-inline` \| `form-corpus` \| `form-ingest`); отдельные agent-карточки — если нагрузка разрастётся.

**Модель:** судья ≠ Writer (cross-model), как у `reading_feel`.  
**Маркер handoff:** `=== SKALD FORM ===`.

---

## 2. Пять уровней → зона ответственности

| # | Уровень | Владелец | Skald-Form |
|---|---------|----------|------------|
| 1 | Фраза / словосочетание | phrase-INLINE / CORPUS (есть) | не дублирует; читает flags |
| 2 | Лид / скелет открытия | diversity (частично) | усиливает: «одна колодка сцены» |
| 3 | Абзацный смысловой штамп | — | **ядро**: каркас абзаца/блока |
| 4 | Архитектура статьи / жанровый скелет | — | **ядро**: доля форм в корпусе |
| 5 | Живость vs «не по-человечески» | reading_feel + gold | калибровка осей формы по gold |

---

## 3. `form-registry` (схема смысла)

Файл хоста (пример пути): `editorial-rules/form-registry.json`  
Параллель `rules.json`: **proposed → accepted только оператор**.

### 3.1 Каталог форм (`forms[]`)

| Поле | Смысл |
|------|--------|
| `id` | напр. `FORM-SCENE-TRAP-CHECKLIST`, `FORM-SLOW-PHYSICS`, `FORM-SHORT-MEMO`, `FORM-DEBATE-TWO-OPTIONS`, `FORM-ESSAY-NO-LIST` |
| `title` | человекочитаемо |
| `skeleton` | упорядоченные moves: `scene → trap → choose → checklist → faq` |
| `scale` | `short` \| `standard` \| `wide` (ожидаемый масштаб рассуждения) |
| `status` | `accepted` \| `proposed` \| `archived` |
| `target_share` | доля корпуса 0–1 (ротация; сумма accepted ≈ 1) |
| `ban_if_share_above` | порог алярма концентрации |
| `evidence` | slug'и статей / карточки gold |
| `added_by` | `skald-form` \| `operator` |
| `since` | дата |

### 3.2 Запреты каркаса (`banned_skeletons[]`)

Только **баны** из своего корпуса (anti-collapse §1):  
`id`, `skeleton`, `min_articles` (≥3), `status: proposed|accepted`, `evidence[]`.  
**Нельзя** выводить позитивный эталон красоты из LLM-статей.

### 3.3 Политика ротации (`policy`)

```text
min_distinct_forms_per_N_articles: 3   # напр. на последних 10
max_dominant_form_share: 0.45
require_wide_scale_every_M: 5         # хотя бы 1 wide на M статей
sgga_invariant: true                  # форма не режет SEO/Geo/GenEO/AI
```

---

## 4. Контракт выходов

### INLINE (`skald-form-inline.json`)

| Поле | Смысл |
|------|--------|
| `detected_form_id` | ближайшая форма из registry |
| `skeleton_moves` | фактические moves статьи |
| `scale_observed` | short / standard / wide |
| `form_verdict` | `pass` \| `rotate` \| `rewrite_form` |
| `form_hints` | что сменить Writer'у **без** ломания фактов/SGGA |
| `phrase_flags_ref` | ссылка на `skald-inline.json` (уровень 1) |
| `reading_feel_form` | оси: разнообразие каркаса / ширина рассуждения / «не та же сцена» |

Правило вердикта:  
`rewrite_form` — если skeleton ∈ banned **или** dominant form выше порога **и** статья снова в доминанте;  
`rotate` — мягкий совет другой `form_id` на rewrite-лупе;  
иначе `pass`. Жанр-справочник с живым лидом и допустимой формой → `pass`.

### CORPUS (`form-proposals.json`)

Только `status: proposed`: новые `banned_skeletons`, сдвиги `target_share`, алярмы концентрации.  
Не auto-merge в `form-registry.json`.

---

## 5. Точка врезки в Excalibur handoff

Runtime: `.cursor/excalibur-blog-handoff.md`  
Цели статьи всегда помечаются: `цели: SGGA` (не голое GEO).

```text
Research → Writer  ←── render: accepted forms + banned_skeletons
                         + form_constraint из registry
         → [Skald phrase INLINE]     === SKALD ===
         → [Skald-Form INLINE]       === SKALD FORM ===
         → GEO QA / human-voice …
         → cover || schema → … → publish
         → (soft) Skald CORPUS + Skald-Form CORPUS
```

| Шаг Director | Действие |
|--------------|----------|
| **До Writer** | В промпт: блок «Формы речи» = accepted `forms` + `banned_skeletons` + выбранный `assigned_form_id` (ротация) + инвариант SGGA |
| **После Writer** | `Task(skald)` phrase-inline → затем `form-inline` (или один Task с двумя секциями JSON) |
| **Fail publish_ready** | hard phrase **или** `form_verdict=rewrite_form` при accepted ban |
| **После publish** | trigger A3: phrase CORPUS \|\| form CORPUS → только proposals |
| **Handoff блок** | `=== SKALD FORM ===` : form_id, verdict, hints, incident_report |

Writer / QA **не** пишут form-registry. Form не подменяет GEO QA и не отменяет utility/research gates.

---

## 6. Самообучение (только с якорями)

```text
INLINE form evidence → CORPUS aggregate (≥3)
  → form-proposals.json
  → operator ✓ → form-registry accepted
  → human-gold / YT ingest (form-ingest) калибрует «широкую» речь
  → снова Writer constraint + INLINE
```

| Разрешено | Запрещено |
|-----------|-----------|
| Баны каркасов, ротация shares | «наш корпус нравится → эталон формы» |
| Позитив из human-gold / транскриптов / комментов | Позитив только из LLM-статей |
| Судья cross-model | Писатель = судья |

---

## 7. Инварианты (не ломать)

1. **SGGA** цели статьи сохраняются; форма — *как* рассказать, не *зачем* в выдаче.  
2. Факты, цифры, FAQ/schema-интент — не вычищать ради «красоты».  
3. Operator-gate на любой accepted.  
4. Agent-agnostic пакет: без хостовых URL/секретов в Skald-репо.  
5. Phrase-слой и Form-слой дополняют друг друга; Voice/anti-slop не дублировать слепо.

---

## 8. MVP → дальше

| Фаза | Поставка |
|------|----------|
| **M1** | registry stub (5 forms) + handoff-блок + form-hints в Writer prompt |
| **M2** | form-inline JSON + вердикт рядом с phrase-INLINE |
| **M3** | form-corpus proposals + diversity form-share alarm |
| **M4** | form-ingest из YT/комментов → gold-кандидаты |

**Критерий успеха M2:** на корпусе «один скелет» Director видит `rotate`/`rewrite_form` и Writer получает другую `assigned_form_id` без потери SGGA.
