# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 GAYI Komi Selassi and SANOUSSI Moudjibou

"""Indicators attached to the results framework.

An indicator is computed from a dataset column:
- percent: share of observations whose `column` takes one of `success_values`;
- mean:    mean of the numeric `column`;
- count:   number of observations meeting the conditions, or sum of a column
           (with sampling weights, the estimated number in the population);
- ratio:   sum of `numerator` / sum of `denominator`, times `multiplier`.
Percent and count indicators may combine several conditions (all or any).
Baseline and endline values come from the datasets of those rounds when they
exist; otherwise from the values typed by the user. Targets are always typed.
Percent values are stored as shares (0.62 for 62 %).
"""

from __future__ import annotations

from typing import Any

from . import custom_types
from .rpc import INVALID_PARAMS, RpcError

# Types of section 6.1. The last five are for values entered period by period.
# "custom": a type the user defined with its own formula (custom_types.py), computed from imported data.
UNITS = ("percent", "mean", "count", "ratio", "rate", "median", "score", "milestone", "scale", "custom")
SURVEY_UNITS = ("percent", "mean", "count", "ratio", "custom")
DIRECTIONS = ("increase", "decrease")
# survey: computed from imported data; routine: entered period by period;
# secondary: taken from another source (statistics, report), with its reference.
# dhis2: read from a DHIS2 server, then checked and validated like entered values.
SOURCES = ("survey", "routine", "secondary", "dhis2")
# Values received period by period, rather than computed from imported data.
ENTRY_SOURCES = ("routine", "secondary", "dhis2")
FREQUENCIES = ("", "monthly", "quarterly", "semiannual", "annual", "rounds", "other")


def _err(message: str, key: str) -> RpcError:
    return RpcError(message, INVALID_PARAMS, data={"key": key})


def _text(spec: dict[str, Any], name: str, required: bool = False, max_len: int = 2000) -> str:
    v = spec.get(name, "")
    if v is None:
        v = ""
    if not isinstance(v, str):
        raise _err(f"{name} must be text", "invalid_params")
    v = v.strip()
    if required and not v:
        raise _err(f"{name} is required", "field_required")
    if len(v) > max_len:
        raise _err(f"{name} is too long", "field_too_long")
    return v


def _num(spec: dict[str, Any], name: str) -> float | None:
    v = spec.get(name)
    if v is None or v == "":
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise _err(f"{name} must be a number", "invalid_number")
    return float(v)


def _conditions(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Conditions [{column, values}] of a percent or count indicator.

    Older indicators store a single condition as `column` and `success_values`.
    """
    raw = spec.get("conditions")
    if not raw and spec.get("column"):
        raw = [{"column": spec.get("column"), "values": spec.get("success_values") or []}]
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > 6:
        raise _err("conditions must be a list of at most 6 items", "invalid_params")
    out = []
    for c in raw:
        if not isinstance(c, dict):
            raise _err("Invalid condition", "invalid_params")
        column = c.get("column")
        values = c.get("values") or []
        if not isinstance(column, str) or not column.strip():
            continue
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            raise _err("Condition values must be text", "invalid_params")
        out.append({"column": column.strip(), "values": values})
    return out


def validate(spec: dict[str, Any]) -> dict[str, Any]:
    unit = spec.get("unit", "percent")
    if unit not in UNITS:
        raise _err(f"unit must be one of {UNITS}", "invalid_params")
    direction = spec.get("direction", "increase")
    if direction not in DIRECTIONS:
        raise _err(f"direction must be one of {DIRECTIONS}", "invalid_params")
    combine = spec.get("combine", "all")
    if combine not in ("all", "any"):
        raise _err("combine must be all or any", "invalid_params")
    count_mode = spec.get("count_mode", "rows")
    if count_mode not in ("rows", "sum"):
        raise _err("count_mode must be rows or sum", "invalid_params")
    source_type = spec.get("source_type") or "survey"
    if source_type not in SOURCES:
        raise _err(f"source_type must be one of {SOURCES}", "invalid_params")
    if source_type == "survey" and unit not in SURVEY_UNITS:
        raise _err("This type is for values entered period by period", "unit_entry_only")
    aggregation = spec.get("aggregation") or ("sum" if unit == "count" else "last")
    if aggregation not in ("sum", "last", "mean", "max"):
        raise _err("aggregation must be sum, last, mean or max", "invalid_params")
    bounds: dict[str, float] = {}
    raw_bounds = spec.get("bounds") if isinstance(spec.get("bounds"), dict) else {}
    for key in ("min", "max"):
        v = _num(raw_bounds, key)
        if v is not None:
            bounds[key] = v
    categories = spec.get("categories") or []
    if not isinstance(categories, list) or len(categories) > 12:
        raise _err("categories must be a list of at most 12 names", "invalid_params")
    categories = list(dict.fromkeys(str(c).strip()[:40] for c in categories if str(c).strip()))
    conditions = _conditions(spec) if unit in ("percent", "count") and source_type == "survey" else []
    column = _text(spec, "column", max_len=300) or None
    if unit == "percent" or (unit == "count" and count_mode == "rows"):
        column = conditions[0]["column"] if conditions else None
    multiplier = _num(spec, "multiplier")
    out = {
        "name": _text(spec, "name", required=True, max_len=300),
        # survey: computed from the datasets; routine: values typed period by period (routine.py).
        "source_type": source_type,
        "aggregation": aggregation,
        "categories": categories if source_type == "routine" else [],
        "definition": _text(spec, "definition"),
        "unit": unit,
        "direction": direction,
        # `column` is the main column: first condition, mean or sum column, or numerator.
        "column": column if unit != "ratio" else (_text(spec, "numerator", max_len=300) or None),
        "success_values": conditions[0]["values"] if conditions and unit == "percent" else [],
        "conditions": conditions,
        "combine": combine,
        "count_mode": count_mode,
        "numerator": _text(spec, "numerator", max_len=300) or None if unit == "ratio" else None,
        "denominator": _text(spec, "denominator", max_len=300) or None if unit == "ratio" else None,
        "multiplier": multiplier if unit in ("ratio", "rate", "custom") and multiplier not in (None, 0) else 1.0,
        # A type defined by the user: its id and, for each of its quantities, the columns and values meant
        # (checked against the type when the indicator is saved, see Service.save_indicator).
        "custom_type": (_text(spec, "custom_type", max_len=64) or None) if unit == "custom" else None,
        "custom_inputs": spec.get("custom_inputs")
        if unit == "custom" and isinstance(spec.get("custom_inputs"), dict)
        else {},
        # Plausible range of a value entered; outside it, a check asks to verify.
        "bounds": bounds,
        "disaggregation": _text(spec, "disaggregation", max_len=300) or None,
        "disaggregation2": _text(spec, "disaggregation2", max_len=300) or None,
        "baseline_manual": _num(spec, "baseline_manual"),
        "target": _num(spec, "target"),
        "unit_label": _text(spec, "unit_label", max_len=60),
        "source": _text(spec, "source", max_len=500),
        # Monitoring plan: how, how often and by whom the indicator is collected.
        "method": _text(spec, "method", max_len=500),
        "frequency": spec.get("frequency") or "",
        "responsible": _text(spec, "responsible", max_len=200),
        "target_date": _text(spec, "target_date", max_len=40),
        # Reference sheet of the library the indicator was taken from, and its citation.
        "library_id": _text(spec, "library_id", max_len=80),
        # For a count of people: "unique" people (identifiers given, each counted once
        # across periods, places and partners) or "contacts" (each service counted).
        "people": spec.get("people") if spec.get("people") in ("unique", "contacts") and unit == "count" else "",
        # Data element or indicator of DHIS2 the values are read from.
        "dhis2_id": _text(spec, "dhis2_id", max_len=40),
        "library_ref": _text(spec, "library_ref", max_len=500),
        # Disaggregations of the project the results are reported by (their keys).
        "breakdowns": [str(k)[:30] for k in (spec.get("breakdowns") or [])[:6] if isinstance(k, str) and k.strip()],
    }
    if out["frequency"] not in FREQUENCIES:
        raise _err(f"frequency must be one of {FREQUENCIES}", "invalid_params")
    if out["disaggregation2"] and not out["disaggregation"]:
        out["disaggregation"], out["disaggregation2"] = out["disaggregation2"], None
    for name in ("baseline_manual", "target"):
        v = out[name]
        if unit == "percent" and v is not None and not 0 <= v <= 1:
            raise _err(f"{name} must be between 0 and 1 for a percentage", "invalid_share")
    return out


def ready(ind: dict[str, Any]) -> bool:
    """True when the calculation rule is complete enough to compute."""
    if ind.get("source_type") in ENTRY_SOURCES:
        return False  # no dataset calculation: values are typed (routine.py)
    unit = ind["unit"]
    if unit == "percent":
        return bool(ind.get("conditions")) and all(c["values"] for c in ind["conditions"])
    if unit == "count":
        if ind.get("count_mode") == "sum":
            return bool(ind.get("column"))
        return bool(ind.get("conditions")) and all(c["values"] for c in ind["conditions"])
    if unit == "ratio":
        return bool(ind.get("numerator") and ind.get("denominator"))
    if unit == "custom":
        inputs = ind.get("custom_inputs") or {}
        return bool(ind.get("custom_type")) and custom_types.inputs_ready(inputs)
    return bool(ind.get("column"))


def achievement(baseline: float | None, current: float | None, target: float | None) -> float | None:
    """Share of the planned change achieved: (current - baseline) / (target - baseline)."""
    if baseline is None or current is None or target is None or target == baseline:
        return None
    return (current - baseline) / (target - baseline)


def status(
    rate: float | None, current: float | None = None, target: float | None = None, direction: str = "increase"
) -> str:
    """Thresholds of the conventions: 90 % achieved, 60 % in progress, below is late.

    A value already at or beyond the target, in the planned direction, is achieved
    whatever the baseline (the rate is meaningless when the baseline already beat it).
    """
    if current is not None and target is not None:
        if (direction == "increase" and current >= target) or (direction == "decrease" and current <= target):
            return "achieved"
    if rate is None:
        return "unknown"
    if rate >= 0.9:
        return "achieved"
    if rate >= 0.6:
        return "on_track"
    return "late"
