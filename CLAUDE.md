# SaaS Research Project

## Цель
Найти нишу для bootstrapped SaaS с выходом на 100k–500k руб MRR (≈ $1.5–6k MRR) без инвестиций.

## Параметры фаундера
- Стек: Python + JS, 4.5 года опыта
- Бюджет на рекламу: до 50 000 ₽/мес (RU-пайплайн) / до $550/мес (EN-пайплайн)
- Формат: один продукт, 1–2 конкретные задачи
- **Рынки:** RU и EN (глобальный US/UK/CA/AU/EU-en) — раздельные пайплайны.
  - **RU:** приём платежей через ЮKassa / CloudPayments / Tinkoff / Stripe (если доступен через US LLC или партнёра). Каналы: Яндекс.Директ, SEO, Telegram, vc.ru.
  - **EN:** приём платежей через Stripe (с US LLC или партнёром) / Paddle / Lemon Squeezy / Payoneer / Gumroad. Каналы: Product Hunt, Reddit, Indie Hackers, SEO, X.

## Два пайплайна — две команды

- **`/research-ru`** — RU-рынок. Master: `research/ru/current_pipeline.json`, results: `results/ru/`, валюта RUB.
- **`/research-en`** — EN-рынок. Master: `research/en/current_pipeline.json`, results: `results/en/`, валюта USD.

Round-counter, EXCLUDED_NICHES, cap — независимые per-market. Прогон одного рынка не влияет на состояние другого.

## Источник числовых порогов

**Два файла конфигурации, читаются вместе:**

- **`research/config.shared.json`** — universal формулы: funnel-коэффициенты, confidence_multiplier, LTV формулы, viability правила, rounds.max_without_result, weighted_score, research_budget. Не зависит от рынка.
- **`research/markets/{market}.json`** (ru.json / en.json) — market-specific: валюта, symbol, thresholds (min_avg_check, min_icp_count, max_cpc, min_search_volume), funnel.monthly_budget, ecosystem_blockers, marketplace_dependency_blockers, payment_rails, legal_blockers, customer_voice_sources.

При конфликте с текстом ниже — побеждают эти два файла. Все пороги в тексте ссылаются на них по ключу (`thresholds.min_avg_check`, `ecosystem_blockers.list` и т.д.). Агенты не хардкодят числа.

## Жёсткие критерии допуска ниши (все обязательны)

1. Минимум 5 конкурентов — только инди/соло/bootstrapped/micro-SaaS
2. Конкуренты льют платную рекламу (RU — Яндекс.Директ обязательно; EN — Google Ads / Meta / Reddit)
3. Есть частотный поисковый запрос ≥ `thresholds.min_search_volume` (Яндекс.Wordstat для RU / Google Keyword Planner/Ahrefs для EN)
4. Покупают без долгих согласований (B2B SMB, профессионалы, creator economy)
5. Частота использования: минимум несколько раз в неделю (`use_frequency ∈ {daily, several_times_week, weekly}`)
6. Нет венчурного доминирования / монополии
7. Средний чек ≥ `thresholds.min_avg_check` в native-валюте рынка
8. **CAC ≤ LTV_реалистичный × `viability_rule.ltv_coefficient`** — жёсткий стоп. Воронка — из `funnel.click_to_paid_*`; confidence-multiplier CPC — из `confidence_multiplier`; LTV — из `ltv.*`. Математику считает **только** арбитр, остальные агенты цифры не придумывают.
9. Размер ICP ≥ `thresholds.min_icp_count` на целевом рынке (RU — РФ; EN — US/UK/CA/AU/EU-en совокупно)

## Автоматические причины отклонения

- Среди конкурентов: Notion / Airtable / Google / Microsoft / Яндекс / любой VC-funded >$5M ARR
- Меньше 5 bootstrapped конкурентов с платной рекламой
- Юридическое регулирование — из `markets/{market}.json → legal_blockers`:
  - RU: 152-ФЗ ПДн, финансовая лицензия, медицина, работа с детьми, ГИБДД/ФНС регуляторика
  - EN: HIPAA, PCI-DSS, COPPA, CCPA-sensitive, SOC2-required segments
- Нет понятного клиента с конкретной болью
- Перегретые ключи (CPC > `thresholds.max_cpc` — cheap-check на niche-finder)
- Ниша уже закрыта экосистемным игроком — из `markets/{market}.json → ecosystem_blockers.list`:
  - RU: Bitrix24 / 1С-франчайзи / YCLIENTS / amoCRM / Аспро.Cloud / МойСклад / RetailCRM / HelloClient, Upservice, MegaCRM
  - EN: Notion / Airtable / Monday / HubSpot / Zapier / ClickUp / Asana / Google Workspace / Microsoft 365 с готовым template / решением
- Приём платежей от целевого сегмента невозможен ни одним из `payment_rails` из markets-файла
- Marketplace-dependency — из `markets/{market}.json → marketplace_dependency_blockers`:
  - RU: WB, Ozon, Яндекс.Маркет, Авито, HH, Telegram-боты, VK
  - EN: Shopify, Etsy, eBay, Amazon, Meta/Instagram, X, Slack app directory, Chrome Web Store (single-platform)

## Структура файлов

**Per-market данные и результаты:**
- `research/{market}/current_pipeline.json` — master: ниши + статусы (лёгкий индекс, без данных)
- `research/{market}/competitors_{niche_id}.json` — конкуренты + validated (validator-scout)
- `research/{market}/customer_voice_{niche_id}.json` — реальные боли клиентов
- `research/{market}/pipeline_summary.json` — ephemeral сводка текущего раунда (перезаписывается summarizer каждый раунд)
- `research/{market}/optimist_{niche_id}.json` — оценка Оптимиста
- `research/{market}/skeptic_{niche_id}.json` — оценка Скептика
- `research/{market}/next_round_hints.json` — hints для следующего раунда (EXCLUDED + recommended focus)
- `results/{market}/verdicts.json` — финальные вердикты Арбитра (накопление между раундами)
- `results/{market}/final_cards.md` — карточки идей для фаундера
- `results/{market}/summary.md` — человекочитаемая сводка раунда

**Shared (не зависит от рынка):**
- `research/config.shared.json` — universal формулы
- `research/markets/ru.json`, `research/markets/en.json` — market-specific пороги
- `research/arbiter_math.py` — currency-neutral модуль математики (принимает market)
- `research/validate_schema.py` — schema-validator (вызов: `python3 research/validate_schema.py ru|en [--fix]`)

## Формат карточки финальной идеи

Используется `{currency_symbol}` из `markets/{market}.json` (₽ для RU, $ для EN).

```
### [Название ниши]
**Клиент**: [одно предложение — кто, чем занимается]
**Боль**: [одно предложение — что теряет]
**Решение**: [1–2 функции, не больше]
**Конкуренты**: [5 ссылок с MRR-диапазоном]
**Ключи**: [4 запроса + CPC в {currency_symbol}]
**Почему окупается**: CAC [Y]{currency_symbol} ≤ LTV × coeff [T]{currency_symbol}
```
