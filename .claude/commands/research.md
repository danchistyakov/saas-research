Запусти полный SaaS research pipeline автономно. Не останавливайся и не спрашивай пользователя — выполни все шаги самостоятельно от начала до конца.

Прочитай CLAUDE.md перед стартом.

## Команда (создай всех 7 агентов сразу)

```
niche-finder    → subagent type: niche-finder
validator-scout → subagent type: validator-scout
customer-voice  → subagent type: customer-voice
summarizer      → subagent type: summarizer
optimist        → subagent type: optimist
skeptic         → subagent type: skeptic
arbiter         → subagent type: arbiter
```

Основной master-файл: `research/current_pipeline.json`.
Optimist и Skeptic пишут в отдельные файлы `research/optimist_{niche_id}.json` / `research/skeptic_{niche_id}.json`.
Ниши с `raw.status = REJECTED` — все агенты пропускают автоматически.

---

## Автономный сценарий выполнения

Ты — лид. Переходи к следующему шагу сразу при получении сигнала завершения. Никаких пауз.

---

### ШАГ 1 → niche-finder
**Задача:** Найди 8–12 ниш-кандидатов (фокус на vertical micro-niches). WebSearch обязателен. Создай research/current_pipeline.json. Сообщи: "niche-finder done: N ниш".

**→ переход:** получено "niche-finder done"

---

### ШАГ 2 → validator-scout
**Задача:** Прочитай current_pipeline.json. Для каждой CANDIDATE-ниши найди 5+ конкурентов и сразу валидируй их данные через WebSearch (Яндекс.Директ CPC обязателен). Запиши секции competitors + validated. Пометь REJECTED. Сообщи: "validator-scout done: OK=[список], REJECTED=[список]".

**→ переход:** получено "validator-scout done"
**Авто-стоп:** если OK < 3 ниш — сообщи пользователю и останови pipeline.

---

### ШАГ 3 → customer-voice
**Задача:** Прочитай current_pipeline.json. Собери реальные боли через WebSearch для OK-ниш (G2, Reddit, vc.ru, Telegram, форумы). Добавь секцию customer_voice. Сообщи: "customer-voice done".

**→ переход:** получено "customer-voice done"

---

### ШАГ 4 → summarizer
**Задача:** Прочитай current_pipeline.json. Создай компактный pipeline_summary.json только для OK-ниш. Сообщи: "summarizer done: N ниш".

**→ переход:** получено "summarizer done"

---

### ШАГ 5 → optimist + skeptic (одновременно)

**optimist:** Прочитай pipeline_summary.json. Оцени потенциал. НЕ читай файлы skeptic_*.json. Создай отдельный файл `research/optimist_{niche_id}.json` для каждой ниши. Сообщи: "optimist done".

**skeptic:** Прочитай pipeline_summary.json. Атакуй ниши, проверь скрытых гигантов через WebSearch, оцени SEO-сложность. НЕ читай файлы optimist_*.json. Создай отдельный файл `research/skeptic_{niche_id}.json` для каждой ниши. Сообщи: "skeptic done".

**→ переход:** получены оба "optimist done" И "skeptic done"

---

### ШАГ 6 → arbiter
**Задача:** Прочитай pipeline_summary.json + файлы `research/optimist_{niche_id}.json` и `research/skeptic_{niche_id}.json` для каждой ниши. Запусти Python через Bash (с confidence-weighting по data_quality). Вынеси вердикты. Создай results/verdicts.json, results/final_cards.md, results/summary.md. Сообщи: "arbiter done: GO=[N], CONDITIONAL=[N], NO-GO=[N]".

**→ переход:** получено "arbiter done"

---

### ШАГ 7 — Завершение
1. Выведи `results/summary.md`
2. Выведи `results/final_cards.md`
3. Выполни `clean up the team`

---

## Обработка ошибок
- Агент не отвечает 20 мин → запроси статус
- Агент вернул ошибку → переформулируй и отправь снова
- Файл не создан → попроси агента повторить только запись файла
- Агент застрял дважды → пропусти, запиши причину в summary, иди дальше
