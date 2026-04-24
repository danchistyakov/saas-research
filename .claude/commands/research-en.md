Запусти полный SaaS research pipeline для **EN-рынка** (глобальный англоязычный: US/UK/CA/AU/EU-en) автономно. Не останавливайся и не спрашивай пользователя.

**MARKET=en.** Все пути — под `research/en/` и `results/en/`. Валюта — USD (из `research/markets/en.json`). Рынок RU не трогаешь — у него свой пайплайн (`/research-ru`) и свои файлы.

Прочитай `CLAUDE.md`, `research/config.shared.json` и `research/markets/en.json` перед стартом. Все числовые пороги — из этих двух конфигов.

## Подготовка перед запуском

Прочитай `research/en/current_pipeline.json` (если существует). Проверь `metadata.stage`, `metadata.round`, `metadata.agents_completed`.

### Решение о точке старта (resume vs fresh)

`metadata.agents_completed` — массив имён агентов, завершивших работу в **текущем** раунде.

1. **Если файла нет, или `metadata.agents_completed` отсутствует/пуст, или `stage == "arbiter"`** — старт нового раунда (или fresh). Обычный путь, с ШАГ 1.
2. **Если `metadata.agents_completed` не пуст и stage ≠ "arbiter"** — **прерванный раунд**. Выведи: `"Обнаружен прерванный EN-раунд N. Завершены: [список]. Продолжаю с ШАГ [первый незавершённый]."` и стартуй с первого незавершённого.

**Mapping шагов:**
```
ШАГ 1 niche-finder      → completes: "niche-finder"
ШАГ 2 validator-scout   → completes: "validator-scout"
ШАГ 3 customer-voice    → completes: "customer-voice"
ШАГ 4 summarizer        → completes: "summarizer"
ШАГ 5 optimist+skeptic  → completes: "optimist" и "skeptic" (раздельно)
ШАГ 6 arbiter           → completes: "arbiter", очищает agents_completed
```

После **каждого** успешно завершённого агента лид пушит имя в `metadata.agents_completed` в `research/en/current_pipeline.json`.

### EXCLUDED для новых раундов

Только для случая 1:
1. **Если есть `research/en/next_round_hints.json`** — используй его. Главный путь.
2. Иначе:
   - Все `name` из `niches[]` → EXCLUDED_NICHES
   - Паттерны из `results/en/verdicts.json` + `raw.rejection_reason` → EXCLUDED_CATEGORIES
3. Выведи: `"Обнаружен предыдущий EN-прогон (round N). Исключено: N. Паттерны: [тэги]."`

**Cap на раунды:** `config.shared.json → rounds.max_without_result` (обычно 3). Если `metadata.round >= max_without_result` и 0 GO/CONDITIONAL за все раунды в `results/en/verdicts.json` — **остановись до ШАГ 1**. Проверка один раз. Выведи: "EN: N раундов без результата. Нужна смена постановки."

**Override cap:** если `CLAUDE.md` или `research/markets/en.json` изменены **после** `results/en/verdicts.json` — cap **снимается**. Сравни mtime через Bash: `stat -f %m <file>` (macOS) или `stat -c %Y <file>` (Linux). Если `results/en/verdicts.json` не существует — cap неприменим (нет истории). Если cap снят — выведи: "EN: обнаружена смена постановки — cap сброшен, запускаю Round N+1."

Передай EXCLUDED_NICHES, EXCLUDED_CATEGORIES и `MARKET=en` в niche-finder.

## Агенты

Каждого вызывай с `MARKET=en`.

```
ШАГ 1: niche-finder    → subagent type: niche-finder    (MARKET=en)
ШАГ 2: validator-scout → subagent type: validator-scout (MARKET=en)
ШАГ 3: customer-voice  → subagent type: customer-voice  (MARKET=en)
ШАГ 4: summarizer      → subagent type: summarizer      (MARKET=en)
ШАГ 5: optimist        → subagent type: optimist        (MARKET=en)  ┐ параллельно
ШАГ 5: skeptic         → subagent type: skeptic         (MARKET=en)  ┘
ШАГ 6: arbiter         → subagent type: arbiter         (MARKET=en)
```

Master-файл: `research/en/current_pipeline.json`. Схема: смысловые поля на верхнем уровне; `raw = {status, rejection_reason}`.

**Кто пишет в master:**
- niche-finder — новые ниши
- validator-scout — `raw.status` + `raw.rejection_reason` + `metadata.stage`
- customer-voice — `metadata.stage`
- summarizer — `metadata.stage`
- arbiter — `arbiter_verdict` + `metadata.{stage, updated_at}` + `agents_completed=[]`
- optimist / skeptic — **никогда**
- Лид (/research-en) — push имени в `agents_completed`

Ниши с `raw.status = "REJECTED"` пропускаются.

---

## Автономный сценарий

---

### ШАГ 1 → niche-finder (MARKET=en)
**Задача:** 6–8 новых EN-ниш (US/UK/CA/AU/EU-en). Фокус — creator economy / indie B2B SMB / workflow-утилиты, где Notion/Airtable/Zapier **не** закрывают боль шаблоном. WebSearch на английском. Обнови `research/en/current_pipeline.json`. Сообщи: "niche-finder done: MARKET=en, N ниш".

Передай: MARKET=en, EXCLUDED_NICHES, EXCLUDED_CATEGORIES.

**Schema-check:** `python3 research/validate_schema.py en`. Exit 0 — ок. Exit 1 — схема невалидна, пересписать. Exit 2 — файл не создан (niche-finder упал), перезапусти.

**После:** push `"niche-finder"`.

**→ переход:** "niche-finder done" И schema-check прошёл

---

### ШАГ 2 → validator-scout (MARKET=en)
**Задача:** для каждой CANDIDATE-ниши в `research/en/current_pipeline.json` — 5+ конкурентов + валидация (Google Ads CPC, Ahrefs/SemRush snippets, ecosystem-check против Notion/Airtable/Monday/HubSpot/Zapier, ICP по US/UK/CA/AU/EU-en). Файлы `research/en/competitors_{niche_id}.json`. В master — `raw.status`.

**После:** push `"validator-scout"`.

**Авто-стоп:** OK=0 → сразу к ШАГ 7.

---

### ШАГ 3 → customer-voice (MARKET=en)
**Задача:** реальные боли через WebSearch (приоритет Reddit/IndieHackers/ProductHunt/X, вторым эшелоном G2/Capterra/HN). Файлы `research/en/customer_voice_{niche_id}.json`. В master — `metadata.stage`.

**После:** push `"customer-voice"`.

---

### ШАГ 4 → summarizer (MARKET=en)
**Задача:** `research/en/pipeline_summary.json` только для OK-ниш раунда. Currency=USD, symbol=$.

**После:** push `"summarizer"`.

---

### ШАГ 5 → optimist + skeptic (MARKET=en, параллельно)

Одним сообщением — два Agent-вызова.

**optimist:** читает `research/en/pipeline_summary.json`. Файлы `research/en/optimist_{niche_id}.json`. revenue_ceiling_native в USD (целевой потолок $5–6k MRR как первая цель).

**skeptic:** читает `research/en/pipeline_summary.json`. WebSearch по giant_check из `markets/en.json` (Google/Notion/Zapier/ChatGPT/GitHub/ProductHunt dead). Файлы `research/en/skeptic_{niche_id}.json`.

**После каждого:** push имени раздельно.

---

### ШАГ 6 → arbiter (MARKET=en)
**Задача:** `research/en/pipeline_summary.json` + optimist_*/skeptic_*. Запускает `python3 -c "from research.arbiter_math import compute_all; compute_all('en')"`. Создаёт/обновляет `results/en/verdicts.json`, `results/en/final_cards.md`, `results/en/summary.md`.

Сообщи: "arbiter done: MARKET=en, GO=[N], CONDITIONAL=[N], NO-GO=[N]".

---

### ШАГ 7 — Завершение
1. Выведи `results/en/summary.md`
2. Выведи `results/en/final_cards.md`

**Если GO=0 и CONDITIONAL=0:**
- Собери `fatal_issues` из `results/en/verdicts.json` + `raw.rejection_reason` из `research/en/current_pipeline.json` с тэгами (`economics:` / `ecosystem_coverage:` / `market_ceiling:` / `competitors:` / `legal:` / `data:` / `marketplace_dependency:`). Сгруппируй → паттерны провала.
- Если arbiter не вызывался (auto-stop): лид сам ставит `metadata.stage = "arbiter"`, `metadata.agents_completed = []`. **`metadata.round` не инкрементируй**.
- **Запиши `research/en/next_round_hints.json`:**
  ```json
  {
    "generated_at": "YYYY-MM-DD",
    "market": "en",
    "round_completed": N,
    "excluded_niches": ["полный список name из всех EN-раундов"],
    "excluded_categories": {
      "ecosystem_coverage": [],
      "market_ceiling": [],
      "economics": [],
      "competitors": [],
      "legal": [],
      "data": [],
      "marketplace_dependency": []
    },
    "recommended_focus": ["направления для Round N+1"]
  }
  ```
- Выведи:
  ```
  ⚠️ EN Round N завершён. GO=0 / CONDITIONAL=0. Паттерны провала:
  - ecosystem_coverage: [кол-во]
  - market_ceiling:    [кол-во]
  - economics:         [кол-во]
  - competitors:       [кол-во]
  - legal:             [кол-во]

  При следующем /research-en эти категории + имена будут исключены.
  Рекомендуемый фокус: [направления]
  ```
- **Если Round N = rounds.max_without_result** и 0 GO/CONDITIONAL: "Это N-й раунд без результата. Следующий автоматический /research-en будет заблокирован. Чтобы снять cap — обнови `CLAUDE.md` или `markets/en.json`."

---

## Обработка ошибок
- Агент не отвечает 20 мин → запроси статус
- Ошибка → переформулируй и отправь снова
- Файл не создан → попроси повторить запись
- Застрял дважды → пропусти, запиши в summary
