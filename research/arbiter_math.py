#!/usr/bin/env python3
"""Единственный источник математики арбитра.

Currency-neutral: формулы работают в native-валюте рынка (RUB для RU, USD для EN).
Никаких конверсий — каждый пайплайн считает в своей валюте со своими market-thresholds.

Использование:
    python3 -c "from research.arbiter_math import compute_all; compute_all('ru')"
    python3 -c "from research.arbiter_math import compute_all; compute_all('en')"

compute_all(market) читает:
    - research/config.shared.json (universal formulas)
    - research/markets/{market}.json (currency, budget, thresholds)
    - research/{market}/arbiter_input.json (per-niche numbers)

Печатает результат как JSON на stdout. Арбитр парсит и использует.

Арбитр должен подготовить research/{market}/arbiter_input.json перед вызовом:
  {
    "niches": [
      {
        "id": "niche_XX",
        "avg_cpc_native": 95,
        "avg_check_native": 3500,
        "churn_monthly_pct": 10,
        "data_quality": "HIGH|MEDIUM|LOW",
        "billing_type": "monthly|annual|one_time",
        "optimist_score": 7.5,
        "optimist_confidence": "HIGH|MEDIUM|LOW",
        "skeptic_risk_score": 4.0,
        "skeptic_confidence": "HIGH|MEDIUM|LOW"
      }
    ]
  }

Все константы берутся из config.shared.json + markets/{market}.json — ничего не хардкодить.
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).parent
SHARED_CONFIG = ROOT / "config.shared.json"
MARKETS_DIR = ROOT / "markets"


def load_config(market: str) -> dict:
    """Merge shared formulas + market-specific thresholds/currency/budget."""
    if market not in ("ru", "en"):
        raise ValueError(f"market must be 'ru' or 'en', got {market!r}")
    shared = json.loads(SHARED_CONFIG.read_text(encoding="utf-8"))
    mkt = json.loads((MARKETS_DIR / f"{market}.json").read_text(encoding="utf-8"))

    churn_opt = shared["ltv"]["monthly_churn_optimistic"]
    cap = shared["ltv"]["max_lifetime_months_cap"]
    if churn_opt > 0 and (1 / churn_opt) > cap:
        print(
            f"[arbiter_math] warn: 1/monthly_churn_optimistic ({1/churn_opt:.1f} мес) "
            f"> max_lifetime_months_cap ({cap}) — ltv_opt будет clamped к cap.",
            file=sys.stderr,
        )

    return {
        "market": market,
        "currency": mkt["currency"],
        "currency_symbol": mkt["currency_symbol"],
        "thresholds": mkt["thresholds"],
        "funnel": {**shared["funnel"], "monthly_budget": mkt["funnel"]["monthly_budget"]},
        "confidence_multiplier": shared["confidence_multiplier"],
        "ltv": shared["ltv"],
        "viability_rule": shared["viability_rule"],
        "weighted_score": shared["weighted_score"],
    }


def _validate_niche_input(niche: dict, min_check: float, currency: str) -> None:
    """Падает громко на невалидных входных данных (лучше, чем inf-CAC и viable=True)."""
    nid = niche.get("id", "?")
    cpc = niche.get("avg_cpc_native")
    check = niche.get("avg_check_native")
    if cpc is None or not isinstance(cpc, (int, float)) or cpc <= 0:
        raise ValueError(
            f"[{nid}] avg_cpc_native must be positive number in {currency}, got {cpc!r}"
        )
    if check is None or not isinstance(check, (int, float)) or check < min_check:
        raise ValueError(
            f"[{nid}] avg_check_native must be >= {min_check} {currency}, got {check!r}"
        )
    billing = niche.get("billing_type")
    if billing not in ("monthly", "annual", "one_time"):
        raise ValueError(f"[{nid}] billing_type must be monthly|annual|one_time, got {billing!r}")
    dq = niche.get("data_quality")
    if dq not in ("HIGH", "MEDIUM", "LOW"):
        raise ValueError(f"[{nid}] data_quality must be HIGH|MEDIUM|LOW, got {dq!r}")


def compute(niche: dict, cfg: dict) -> dict:
    """Считает юнит-экономику одной ниши в native-валюте. Возвращает math-блок для arbiter_verdict."""
    _validate_niche_input(niche, cfg["thresholds"]["min_avg_check"], cfg["currency"])
    budget = cfg["funnel"]["monthly_budget"]
    conv_pess = cfg["funnel"]["click_to_paid_pessimistic"]
    conv_real = cfg["funnel"]["click_to_paid_realistic"]
    conv_opt = cfg["funnel"]["click_to_paid_optimistic"]
    cm = cfg["confidence_multiplier"]
    ltv_cons_m = cfg["ltv"]["monthly_retention_months_conservative"]
    churn_opt = cfg["ltv"]["monthly_churn_optimistic"]
    ann_churn = cfg["ltv"]["annual_churn_default"]
    lifetime_cap = cfg["ltv"]["max_lifetime_months_cap"]
    coef = cfg["viability_rule"]["ltv_coefficient"]
    coef_one_time = cfg["viability_rule"].get("ltv_coefficient_one_time", coef)
    ws_cw = cfg["weighted_score"]["confidence_weight"]

    dq = niche["data_quality"]
    multiplier = cm.get(dq, cm["MEDIUM"])
    cpc_adj = niche["avg_cpc_native"] * multiplier
    clicks = budget / cpc_adj if cpc_adj > 0 else 0

    clients_pess = clicks * conv_pess
    clients_real = clicks * conv_real
    clients_opt = clicks * conv_opt

    def safe_cac(clients):
        return budget / clients if clients > 0 else float("inf")

    cac_pess = safe_cac(clients_pess)
    cac_real = safe_cac(clients_real)
    cac_opt = safe_cac(clients_opt)

    months_to_10_real = math.ceil(10 / clients_real) if clients_real > 0 else 999
    months_to_10_opt = math.ceil(10 / clients_opt) if clients_opt > 0 else 999

    check = niche["avg_check_native"]
    billing = niche["billing_type"]
    churn_monthly = niche["churn_monthly_pct"] / 100 if niche.get("churn_monthly_pct") else None

    if billing == "monthly":
        ltv_cons = check * ltv_cons_m
        raw_ltv_real = check / churn_monthly if churn_monthly and churn_monthly > 0 else float("inf")
        ltv_real = min(raw_ltv_real, check * lifetime_cap)
        ltv_opt = min(check / churn_opt, check * lifetime_cap)
        effective_coef = coef
    elif billing == "annual":
        ltv_cons = check
        ltv_real = check / ann_churn
        ltv_opt = check * 2
        effective_coef = coef
    else:  # one_time
        ltv_cons = ltv_real = ltv_opt = check
        effective_coef = coef_one_time

    threshold = ltv_real * effective_coef
    viable = cac_real <= threshold

    cw_dq = ws_cw.get(dq, ws_cw["MEDIUM"])
    cw_opt = ws_cw.get(niche.get("optimist_confidence", "MEDIUM"), ws_cw["MEDIUM"])
    cw_skep = ws_cw.get(niche.get("skeptic_confidence", "MEDIUM"), ws_cw["MEDIUM"])
    cw = cw_dq * min(cw_opt, cw_skep)
    raw_score = ((niche["optimist_score"] - niche["skeptic_risk_score"]) / 2) * cw + 5
    weighted_score = max(0, min(10, round(raw_score, 2)))

    def fmt(x):
        return round(x, 2) if x != float("inf") else None

    return {
        "niche_id": niche["id"],
        "currency": cfg["currency"],
        "currency_symbol": cfg["currency_symbol"],
        "funnel": {
            "clicks_per_month": round(clicks),
            "clients_pessimistic": round(clients_pess, 1),
            "clients_realistic": round(clients_real, 1),
            "clients_optimistic": round(clients_opt, 1),
        },
        "cac_pessimistic_native": fmt(cac_pess),
        "cac_realistic_native": fmt(cac_real),
        "cac_optimistic_native": fmt(cac_opt),
        "ltv_conservative_native": fmt(ltv_cons),
        "ltv_realistic_native": fmt(ltv_real),
        "ltv_optimistic_native": fmt(ltv_opt),
        "ltv_threshold_native": fmt(threshold),
        "ltv_real_capped_at_cap": (billing == "monthly"
                                   and churn_monthly is not None
                                   and churn_monthly > 0
                                   and (check / churn_monthly) > check * lifetime_cap),
        "viable": viable,
        "months_to_10_clients_real": months_to_10_real,
        "months_to_10_clients_opt": months_to_10_opt,
        "churn_monthly_pct_used": niche.get("churn_monthly_pct"),
        "confidence_multiplier_used": multiplier,
        "cpc_adjusted_native": round(cpc_adj, 2),
        "weighted_score": weighted_score,
        "weighted_score_components": {
            "cw_data_quality": cw_dq,
            "cw_optimist_confidence": cw_opt,
            "cw_skeptic_confidence": cw_skep,
            "cw_effective": round(cw, 4),
        },
    }


def _resolve_market(market: str | None) -> str:
    if market is None:
        if len(sys.argv) >= 2 and sys.argv[1] in ("ru", "en"):
            market = sys.argv[1]
        else:
            raise ValueError("market is required: pass 'ru' or 'en' as arg to compute_all()")
    return market


def compute_all(market: str | None = None):
    market = _resolve_market(market)
    cfg = load_config(market)
    input_file = ROOT / market / "arbiter_input.json"
    try:
        data = json.loads(input_file.read_text(encoding="utf-8"))
        results = [compute(n, cfg) for n in data["niches"]]
        print(json.dumps({
            "market": market,
            "currency": cfg["currency"],
            "currency_symbol": cfg["currency_symbol"],
            "results": results,
        }, ensure_ascii=False, indent=2))
    finally:
        if input_file.exists():
            input_file.unlink()


if __name__ == "__main__":
    compute_all()
