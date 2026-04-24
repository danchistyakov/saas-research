Запусти полный SaaS research pipeline для **RU-рынка** автономно. Не останавливайся и не спрашивай пользователя — выполни все шаги самостоятельно от начала до конца.

**MARKET=ru.** Все пути — под `research/ru/` и `results/ru/`. Валюта — RUB (из `research/markets/ru.json`). Рынок EN не трогаешь — у него свой пайплайн (`/research-en`) и свои файлы.

Прочитай `CLAUDE.md`, `research/config.shared.json` и `research/markets/ru.json` перед стартом. Все числовые пороги — из этих двух конфигов.

## Подготовка перед запуском

Прочитай `research/ru/current_pipeline.json` (если существует). Проверь `metadata.stage`, `metadata.round`, `metadata.agents_completed`.

### Решение о точке старта (resume vs fresh)

`metadata.agents_completed` — массив имён агентов, завершивших работу в **текущем** раунде.

1. **Если файла нет, или `metadata.agents_completed` отсутствует/пуст, или `stage == "arbiter"`** — старт нового раунда (или fresh). Обычный путь, с ШАГ 1.
2. **Если `metadata.agents_completed` не пуст и stage ≠ "arbiter"** — **прерванный раунд**. Выведи: `"Обнаружен прерванный RU-раунд N. Завершены: [список]. Продолжаю с ШАГ [первый незавершённый]."` и стартуй с первого незавершённого. Не запускай уже завершённые агенты повторно — их outputs уже на диске.

**Mapping шагов:**
```
ШАГ 1 niche-finder      → completes: "niche-finder"
ШАГ 2 validator-scout   → completes: "validator-scout"
ШАГ 3 customer-voice    → completes: "customer-voice"
ШАГ 4 summarizer        → completes: "summarizer"
ШАГ 5 optimist+skeptic  → completes: "optimist" и "skeptic" (раздельно по факту)
ШАГ 6 arbiter           → completes: "arbiter", после чего agents_completed очищается arbiter'ом
```

После **каждого** успешно завершённого агента лид делает маленький write: push имени в `metadata.agents_completed` в `research/ru/current_pipeline.json`. Больше ничего не трогай.

### EXCLUDED для новых раундов

Только для случая 1 (старт нового раунда):
1. **Если есть `research/ru/next_round_hints.json`** — используй его (готовые EXCLUDED_NICHES и EXCLUDED_CATEGORIES от арбитра). Главный путь.
2. Иначе собери вручную:
   - Список всех `name` из `niches[]` → EXCLUDED_NICHES
   - Паттерны провала из `results/ru/verdicts.json` (fatal_issues + `raw.rejection_reason` по тэгам) → EXCLUDED_CATEGORIES
3. Выведи: `"Обнаружен предыдущий RU-прогон (round N). Исключено ниш: N. Паттерны провала: [список тэгов]."`

**Cap на раунды:** `config.shared.json → rounds.max_without_result` (по умолчанию 3). Если `metadata.round >= max_without_result` и в `results/ru/verdicts.json` 0 GO/CONDITIONAL за все раунды — **остановись до ШАГ 1**. Проверка один раз, не переспрашивается. Выведи: "RU: N раундов без результата. Нужна смена постановки." Новый прогон не запускать.

**Override cap:** если `CLAUDE.md` или `research/markets/ru.json` изменены **после** последнего `results/ru/verdicts.json` — cap **снимается** (правила/постановка поменялись; старая статистика не применима). Сравни mtime через Bash: `stat -f %m <file>` (macOS) или `stat -c %Y <file>` (Linux). Если `results/ru/verdicts.json` не существует — cap неприменим (нет истории для сравнения). Если cap снят — выведи: "RU: обнаружена смена постановки с последнего раунда — cap сброшен, запускаю Round N+1."

Передай EXCLUDED_NICHES и EXCLUDED_CATEGORIES в промпт niche-finder (ШАГ 1) вместе с `MARKET=ru`.

## Агенты (запускай строго последовательно, кроме ШАГ 5)

Каждого агента вызываешь с указанием `MARKET=ru` в начале промпта.

```
ШАГ 1: niche-finder    → subagent type: niche-finder    (MARKET=ru)
ШАГ 2: validator-scout → subagent type: validator-scout (MARKET=ru)
ШАГ 3: customer-voice  → subagent type: customer-voice  (MARKET=ru)
ШАГ 4: summarizer      → subagent type: summarizer      (MARKET=ru)
ШАГ 5: optimist        → subagent type: optimist        (MARKET=ru)  ┐ параллельно
ШАГ 5: skeptic         → subagent type: skeptic         (MARKET=ru)  ┘
ШАГ 6: arbiter         → subagent type: arbiter         (MARKET=ru)
```

Основной master-файл: `research/ru/current_pipeline.json`. Схема: все смысловые поля на верхнем уровне; `raw` содержит строго `{status, rejection_reason}`.

**Оркестрация — только в этой команде.** Агенты идемпотентны per-niche: они не знают про early-stop, round-cap, dedup EXCLUDED_NICHES. Логику «когда перейти / остановиться / собрать hints» описывает только этот файл.

**Кто пишет в master-файл (строго):**
- `niche-finder` — добавляет ниши
- `validator-scout` — меняет только `raw.status` + `raw.rejection_reason` + `metadata.stage`
- `customer-voice` — меняет только `metadata.stage`
- `summarizer` — меняет только `metadata.stage`
- `arbiter` — добавляет `arbiter_verdict` + `metadata.{stage, updated_at}` + очищает `metadata.agents_completed = []`
- `optimist` и `skeptic` — **никогда** в master
- **Лид (/research-ru)** — push имени агента в `metadata.agents_completed` после каждого шага

Ниши с `raw.status = "REJECTED"` — все агенты пропускают автоматически.

---

## Автономный сценарий

Ты — лид. Переходи к следующему шагу сразу при сигнале завершения.

---

### ШАГ 1 → niche-finder (MARKET=ru)
**Задача:** 6–8 новых ниш для RU-рынка (vertical micro-niches). WebSearch обязателен. Обнови `research/ru/current_pipeline.json`. Сообщи: "niche-finder done: MARKET=ru, N ниш".

Передай агенту: MARKET=ru, EXCLUDED_NICHES, EXCLUDED_CATEGORIES.

**Schema-check после:** `python3 research/validate_schema.py ru`. Exit 0 — ок. Exit 1 — схема невалидна, попроси niche-finder переписать файл согласно схеме и повтори. Exit 2 — файл не создан, niche-finder упал; перезапусти его.

**После успеха:** push `"niche-finder"` в `metadata.agents_completed`.

**→ переход:** "niche-finder done" И schema-check прошёл

---

### ШАГ 2 → validator-scout (MARKET=ru)
**Задача:** для каждой CANDIDATE-ниши в `research/ru/current_pipeline.json` — 5+ конкурентов + валидация через WebSearch. Результаты в `research/ru/competitors_{niche_id}.json`. В master — только `raw.status`.

**После успеха:** push `"validator-scout"` в `metadata.agents_completed`.

**Авто-стоп:** если OK=0 — сразу к ШАГ 7, не запускай customer-voice.

---

### ШАГ 3 → customer-voice (MARKET=ru)
**Задача:** реальные боли через WebSearch (приоритет vc.ru/Telegram/форумы). Файлы `research/ru/customer_voice_{niche_id}.json`. В master — только `metadata.stage`.

**После успеха:** push `"customer-voice"`.

---

### ШАГ 4 → summarizer (MARKET=ru)
**Задача:** компактный `research/ru/pipeline_summary.json` только для OK-ниш текущего раунда.

**После успеха:** push `"summarizer"`.

---

### ШАГ 5 → optimist + skeptic (MARKET=ru, параллельно)

Одним сообщением — два Agent-вызова. Не жди первого перед вторым.

**optimist:** читает `research/ru/pipeline_summary.json`. Файлы `research/ru/optimist_{niche_id}.json`. НЕ читает файлы skeptic_*.

**skeptic:** читает `research/ru/pipeline_summary.json`. WebSearch по giant_check из `markets/ru.json` (Яндекс/Telegram/Avito/GitHub). Файлы `research/ru/skeptic_{niche_id}.json`. НЕ читает файлы optimist_*.

**После успеха каждого:** push имени раздельно.

---

### ШАГ 6 → arbiter (MARKET=ru)
**Задача:** читает `research/ru/pipeline_summary.json` + optimist_*/skeptic_*. Запускает `python3 -c "from research.arbiter_math import compute_all; compute_all('ru')"`. Вердикты. Создаёт/обновляет `results/ru/verdicts.json`, `results/ru/final_cards.md`, `results/ru/summary.md`.

Сообщи: "arbiter done: MARKET=ru, GO=[N], CONDITIONAL=[N], NO-GO=[N]".

---

### ШАГ 7 — Завершение
1. Выведи `results/ru/summary.md`
2. Выведи `results/ru/final_cards.md`

**Если GO=0 и CONDITIONAL=0:**
- Собери `fatal_issues` из `results/ru/verdicts.json` + `raw.rejection_reason` из `research/ru/current_pipeline.json` с тэгами (`economics:` / `ecosystem_coverage:` / `market_ceiling:` / `competitors:` / `legal:` / `data:` / `marketplace_dependency:`).
- Сгруппируй → паттерны провала текущего раунда.
- Если arbiter не вызывался (auto-stop на validator): установи сам `metadata.stage = "arbiter"`, `metadata.agents_completed = []`. **`metadata.round` не инкрементируй** — это задача niche-finder следующего раунда.
- **Запиши `research/ru/next_round_hints.json`:**
  ```json
  {
    "generated_at": "YYYY-MM-DD",
    "market": "ru",
    "round_completed": N,
    "excluded_niches": ["полный список name из всех RU-раундов"],
    "excluded_categories": {
      "ecosystem_coverage": [],
      "market_ceiling": [],
      "economics": [],
      "competitors": [],
      "legal": [],
      "data": [],
      "marketplace_dependency": []
    },
    "recommended_focus": ["направления для Round N+1 из summary.md"]
  }
  ```
- Выведи:
  ```
  ⚠️ RU Round N завершён. GO=0 / CONDITIONAL=0. Паттерны провала:
  - ecosystem_coverage: [кол-во]
  - market_ceiling:    [кол-во]
  - economics:         [кол-во]
  - competitors:       [кол-во]
  - legal:             [кол-во]

  При следующем /research-ru эти категории + имена будут исключены автоматически.
  Рекомендуемый фокус: [направления из summary.md]
  ```
- **Если Round N = rounds.max_without_result** и 0 GO/CONDITIONAL за все раунды: "Это N-й раунд без результата. Следующий автоматический /research-ru будет заблокирован (cap). Чтобы снять — обнови `CLAUDE.md` или `markets/ru.json`."

---

## Обработка ошибок
- Агент не отвечает 20 мин → запроси статус
- Агент вернул ошибку → переформулируй и отправь снова
- Файл не создан → попроси агента повторить запись
- Агент застрял дважды → пропусти, запиши в summary, иди дальше
