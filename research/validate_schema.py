#!/usr/bin/env python3
"""Schema-validator для research/{market}/current_pipeline.json.

Проверяет:
- все смысловые поля на верхнем уровне
- raw содержит только {status, rejection_reason}
- billing_type, market_geo, raw.status — валидные enum-значения
- market_geo совпадает с аргументом market (RU-пайплайн содержит только RU-ниши и наоборот)
- estimated_avg_check — положительное число (валюта из markets/{market}.json)

С --fix нормализует старую схему: переносит поля из raw наверх и применяет алиасы.

Использование:
    python3 research/validate_schema.py ru           # проверка RU
    python3 research/validate_schema.py en           # проверка EN
    python3 research/validate_schema.py ru --fix     # нормализовать RU в месте
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent

TOP_LEVEL_REQUIRED = [
    "id", "name", "description", "target_client", "core_pain",
    "use_frequency", "estimated_avg_check", "round_added", "market_geo",
]
TOP_LEVEL_OPTIONAL = [
    "search_queries", "search_volume_estimate", "search_volume_unavailable",
    "billing_type", "arbiter_verdict",
]
ALLOWED_RAW = {"status", "rejection_reason"}

VALID_STATUS = {"CANDIDATE", "OK", "REJECTED"}
VALID_BILLING = {"monthly", "annual", "one_time"}
VALID_MARKET_GEO = {"RU", "EN"}
VALID_USE_FREQUENCY = {"daily", "several_times_week", "weekly"}

# Алиасы старой схемы → новое имя
ALIASES = {
    "client": "target_client",
    "pain": "core_pain",
    "avg_check_rub_estimate": "estimated_avg_check",
    "estimated_avg_check_rub": "estimated_avg_check",
    "wordstat_volume_estimate": "search_volume_estimate",
    "wordstat_unavailable": "search_volume_unavailable",
    "solution": None,
}


def normalize(niche: dict) -> list[str]:
    """Переносит поля из raw на верхний уровень. Возвращает список изменений."""
    changes = []
    raw = niche.get("raw", {})
    for key in list(raw.keys()):
        if key in ALLOWED_RAW:
            continue
        target = ALIASES.get(key, key)
        if target is None:
            del raw[key]
            changes.append(f"  - drop raw.{key}")
            continue
        if target not in niche or niche.get(target) in (None, ""):
            niche[target] = raw.pop(key)
            changes.append(f"  - moved raw.{key} → {target}")
        else:
            del raw[key]
            changes.append(f"  - drop raw.{key} (duplicate of {target})")
    # top-level aliases
    for old, new in ALIASES.items():
        if new and old in niche and old != new:
            if new not in niche or niche.get(new) in (None, ""):
                niche[new] = niche.pop(old)
                changes.append(f"  - renamed {old} → {new}")
            else:
                del niche[old]
                changes.append(f"  - drop {old} (duplicate of {new})")
    return changes


def validate(niche: dict, market: str) -> list[str]:
    errors = []
    status = niche.get("raw", {}).get("status", "")
    finalized = niche.get("arbiter_verdict") is not None
    required = TOP_LEVEL_REQUIRED
    if status == "REJECTED" or finalized:
        required = [f for f in TOP_LEVEL_REQUIRED if f != "description"]
    for field in required:
        if field not in niche:
            errors.append(f"missing required field: {field}")
    raw = niche.get("raw", {})
    extra = set(raw) - ALLOWED_RAW
    if extra:
        errors.append(f"raw has forbidden keys: {sorted(extra)}")
    if "status" not in raw:
        errors.append("raw.status missing")
    elif raw["status"] not in VALID_STATUS:
        errors.append(f"raw.status must be one of {sorted(VALID_STATUS)}, got {raw['status']!r}")

    billing = niche.get("billing_type")
    if billing is not None and billing not in VALID_BILLING:
        errors.append(f"billing_type must be one of {sorted(VALID_BILLING)}, got {billing!r}")

    mgeo = niche.get("market_geo")
    if mgeo is not None:
        if mgeo not in VALID_MARKET_GEO:
            errors.append(f"market_geo must be one of {sorted(VALID_MARKET_GEO)}, got {mgeo!r}")
        elif mgeo.lower() != market:
            errors.append(
                f"market_geo={mgeo!r} does not match pipeline market={market!r} — niche in wrong file"
            )

    freq = niche.get("use_frequency")
    if freq is not None and freq not in VALID_USE_FREQUENCY:
        errors.append(
            f"use_frequency must be one of {sorted(VALID_USE_FREQUENCY)}, got {freq!r}"
        )

    check = niche.get("estimated_avg_check")
    if check is not None:
        if not isinstance(check, (int, float)):
            errors.append(
                f"estimated_avg_check must be number, got {type(check).__name__}"
            )
        elif check <= 0:
            errors.append(f"estimated_avg_check must be > 0, got {check}")
    return errors


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = [a for a in sys.argv[1:] if a.startswith("--")]
    fix = "--fix" in flags
    if len(args) < 1 or args[0] not in ("ru", "en"):
        print("usage: validate_schema.py ru|en [--fix]", file=sys.stderr)
        sys.exit(2)
    market = args[0]
    pipeline = ROOT / market / "current_pipeline.json"
    if not pipeline.exists():
        # Missing file is NOT "ok": if caller expected a pipeline to exist (e.g. schema-check
        # after niche-finder), silently passing would mask an upstream bug. Exit 2 so the
        # lead can distinguish "schema invalid" (1) from "file missing" (2).
        print(
            f"{pipeline} does not exist — niche-finder must have failed to write master. "
            f"Re-run niche-finder or create empty master manually.",
            file=sys.stderr,
        )
        sys.exit(2)

    data = json.loads(pipeline.read_text(encoding="utf-8"))
    total_errors = 0
    total_changes = 0
    for niche in data.get("niches", []):
        nid = niche.get("id", "?")
        if fix:
            changes = normalize(niche)
            if changes:
                print(f"[{nid}] normalized:")
                for c in changes:
                    print(c)
                total_changes += len(changes)
        errors = validate(niche, market)
        if errors:
            total_errors += len(errors)
            print(f"[{nid}] ERRORS:")
            for e in errors:
                print(f"  - {e}")
    if fix and total_changes:
        pipeline.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"\nWrote {pipeline} ({total_changes} changes)")
    if total_errors:
        print(f"\n{total_errors} validation error(s)")
        sys.exit(1)
    print(f"\nOK — {market}/current_pipeline.json schema valid")


if __name__ == "__main__":
    main()
