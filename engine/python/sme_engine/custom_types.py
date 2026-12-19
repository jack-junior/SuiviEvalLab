# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 GAYI Komi Selassi and SANOUSSI Moudjibou

"""Indicator types defined by the user, with their own formula.

A type names a few quantities (A, B, C...) and a formula that combines them, for example the relative risk
`(A / B) / (C / D)`. Each quantity is either a count of rows meeting conditions or the sum of a numeric column
over those rows. An indicator that uses the type says, for every quantity, which columns and values it means.

The estimate and its interval come from the delta method of the R `survey` package (`svycontrast`) applied to the
weighted totals of the quantities, so the design of the file (weights, strata, clusters) is respected. The
formula is read by the small parser below and written back to R from the parsed tokens only: nothing the user
types is ever run as code.

The types of a project are kept in its meta table (key `indicator_types`), so they travel with the project and
with team synchronisation without a change of file format.
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

import polars as pl

from .rpc import INVALID_PARAMS, RpcError

META_KEY = "indicator_types"
LETTERS = "ABCDEFGH"
MIN_VARIABLES, MAX_VARIABLES = 2, len(LETTERS)
KINDS = ("count", "sum")
INTERVALS = ("linear", "log")
FUNCTIONS = ("log", "exp", "sqrt")
MAX_FORMULA = 200

_TOKEN = re.compile(r"\s*(?:(\d+(?:\.\d+)?)|([A-Za-z_][A-Za-z_0-9]*)|(.))")


def _err(message: str, key: str, **extra: Any) -> RpcError:
    return RpcError(message, INVALID_PARAMS, data={"key": key, **extra})


# ----- the formula ------------------------------------------------------------------------------------------------


def _tokens(text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    pos = 0
    text = text.strip()
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m:
            break
        pos = m.end()
        num, name, sym = m.groups()
        if num is not None:
            out.append(("num", num))
        elif name is not None:
            out.append(("name", name))
        elif sym is not None and not sym.isspace():
            out.append(("sym", sym))
    return out


class _Parser:
    """expr := term (('+' | '-') term)* ; term := power (('*' | '/') power)* ; power := unary ('^' power)?"""

    def __init__(self, tokens: list[tuple[str, str]], names: set[str]):
        self.t = tokens
        self.i = 0
        self.names = names
        self.used: set[str] = set()
        self.out: list[str] = []

    def peek(self) -> tuple[str, str] | None:
        return self.t[self.i] if self.i < len(self.t) else None

    def take(self) -> tuple[str, str]:
        tok = self.peek()
        if tok is None:
            raise _err("The formula ends too soon", "custom_formula_invalid", detail="end")
        self.i += 1
        return tok

    def expect(self, sym: str) -> None:
        kind, val = self.take()
        if (kind, val) != ("sym", sym):
            raise _err(f"Expected {sym}", "custom_formula_invalid", detail=val)

    def parse(self) -> str:
        self.expr()
        if self.peek() is not None:
            raise _err("Unexpected symbol", "custom_formula_invalid", detail=self.peek()[1])  # type: ignore[index]
        return " ".join(self.out).replace("( ", "(").replace(" )", ")")

    def expr(self) -> None:
        self.term()
        while (tok := self.peek()) and tok[0] == "sym" and tok[1] in "+-":
            self.out.append(self.take()[1])
            self.term()

    def term(self) -> None:
        self.power()
        while (tok := self.peek()) and tok[0] == "sym" and tok[1] in "*/":
            self.out.append(self.take()[1])
            self.power()

    def power(self) -> None:
        self.unary()
        if (tok := self.peek()) and tok == ("sym", "^"):
            self.out.append(self.take()[1])
            self.power()

    def unary(self) -> None:
        tok = self.peek()
        if tok and tok[0] == "sym" and tok[1] in "+-":
            self.out.append(self.take()[1])
            self.unary()
            return
        self.atom()

    def atom(self) -> None:
        kind, val = self.take()
        if kind == "num":
            self.out.append(val)
        elif kind == "name" and val in FUNCTIONS and self.peek() == ("sym", "("):
            self.out.append(val + "(")
            self.take()
            self.expr()
            self.expect(")")
            self.out.append(")")
        elif kind == "name":
            if val not in self.names:
                raise _err(f"Unknown quantity {val}", "custom_formula_unknown", detail=val)
            self.used.add(val)
            self.out.append("." + val)
        elif (kind, val) == ("sym", "("):
            self.out.append("(")
            self.expr()
            self.expect(")")
            self.out.append(")")
        else:
            raise _err(f"Unexpected symbol {val}", "custom_formula_invalid", detail=val)


def compile_formula(text: Any, names: list[str]) -> tuple[str, list[str]]:
    """The formula as an R expression over the columns `.A`, `.B`..., and the quantities it uses."""
    if not isinstance(text, str) or not text.strip():
        raise _err("The formula is required", "field_required", field="formula")
    if len(text) > MAX_FORMULA:
        raise _err("The formula is too long", "field_too_long", field="formula")
    parser = _Parser(_tokens(text.replace(",", ".")), set(names))
    r_expr = parser.parse()
    if not parser.used:
        raise _err("The formula uses no quantity", "custom_formula_empty")
    return r_expr, sorted(parser.used)


# ----- the types ---------------------------------------------------------------------------------------------------


def load(p: Any) -> list[dict[str, Any]]:
    raw = p.meta().get(META_KEY)
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except ValueError:
        return []
    return data if isinstance(data, list) else []


def get(p: Any, type_id: Any) -> dict[str, Any] | None:
    return next((t for t in load(p) if t["id"] == type_id), None)


def _save(p: Any, types: list[dict[str, Any]]) -> None:
    p.set_meta(META_KEY, json.dumps(types, ensure_ascii=False))


def _text(spec: dict[str, Any], key: str, limit: int, required: bool = False) -> str:
    v = spec.get(key)
    v = "" if v is None else v
    if not isinstance(v, str):
        raise _err(f"{key} must be text", "invalid_params")
    v = v.strip()
    if required and not v:
        raise _err(f"{key} is required", "field_required", field=key)
    if len(v) > limit:
        raise _err(f"{key} is too long", "field_too_long", field=key)
    return v


def validate(spec: Any, existing: list[dict[str, Any]], own_id: str | None = None) -> dict[str, Any]:
    if not isinstance(spec, dict):
        raise _err("The type must be an object", "invalid_params")
    name = _text(spec, "name", 80, required=True)
    if any(t["name"].casefold() == name.casefold() for t in existing if t["id"] != own_id):
        raise _err(f"The type {name} already exists", "custom_type_duplicate", name=name)
    raw = spec.get("variables")
    if not isinstance(raw, list) or not MIN_VARIABLES <= len(raw) <= MAX_VARIABLES:
        raise _err(f"A type has {MIN_VARIABLES} to {MAX_VARIABLES} quantities", "custom_variables_count")
    variables = []
    for letter, v in zip(LETTERS, raw, strict=False):
        if not isinstance(v, dict):
            raise _err("Invalid quantity", "invalid_params")
        kind = v.get("kind", "count")
        if kind not in KINDS:
            raise _err(f"kind must be one of {KINDS}", "invalid_params")
        variables.append({"name": letter, "label": _text(v, "label", 80, required=True), "kind": kind})
    r_expr, used = compile_formula(spec.get("formula"), [v["name"] for v in variables])
    interval = spec.get("interval", "linear")
    if interval not in INTERVALS:
        raise _err(f"interval must be one of {INTERVALS}", "invalid_params")
    return {
        "name": name,
        "description": _text(spec, "description", 500),
        "variables": variables,
        "formula": _text(spec, "formula", MAX_FORMULA, required=True),
        "r_expr": r_expr,
        "uses": used,
        "interval": interval,
    }


def save(p: Any, spec: Any, type_id: Any = None) -> str:
    types = load(p)
    if type_id is not None and not any(t["id"] == type_id for t in types):
        raise _err("Unknown type", "custom_type_not_found")
    clean = validate(spec, types, type_id)
    if type_id is None:
        clean["id"] = uuid.uuid4().hex
        types.append(clean)
    else:
        clean["id"] = type_id
        types = [clean if t["id"] == type_id else t for t in types]
    _save(p, types)
    return clean["id"]


def delete(p: Any, type_id: Any) -> None:
    types = load(p)
    if not any(t["id"] == type_id for t in types):
        raise _err("Unknown type", "custom_type_not_found")
    users = [i["name"] for i in p.records("indicator") if i.get("custom_type") == type_id]
    if users:
        raise _err("Indicators use this type", "custom_type_in_use", names=", ".join(users[:5]))
    _save(p, [t for t in types if t["id"] != type_id])


# ----- the quantities of an indicator ------------------------------------------------------------------------------


def clean_inputs(raw: Any, type_: dict[str, Any], conditions: Any) -> dict[str, dict[str, Any]]:
    """What the indicator says for each quantity of its type: conditions, how they combine, a numeric column."""
    raw = raw if isinstance(raw, dict) else {}
    out: dict[str, dict[str, Any]] = {}
    for v in type_["variables"]:
        b = raw.get(v["name"])
        b = b if isinstance(b, dict) else {}
        combine = b.get("combine", "all")
        if combine not in ("all", "any"):
            raise _err("combine must be all or any", "invalid_params")
        column = b.get("column")
        if column is not None and not isinstance(column, str):
            raise _err("column must be text", "invalid_params")
        out[v["name"]] = {
            "kind": v["kind"],
            "conditions": conditions({"conditions": b.get("conditions")}),
            "combine": combine,
            "column": (column or "").strip()[:300] or None,
        }
    return out


def describe(type_: dict[str, Any]) -> dict[str, Any]:
    """What an indicator keeps of its type, so reports and exports can name and spell out the formula."""
    return {
        "custom_name": type_["name"],
        "custom_formula": type_["formula"],
        "custom_labels": {v["name"]: v["label"] for v in type_["variables"]},
    }


def sync_indicators(p: Any, type_: dict[str, Any], conditions: Any) -> None:
    """After a type changed: its indicators follow, with an empty binding for each new quantity."""
    for ind in p.records("indicator"):
        if ind.get("custom_type") != type_["id"]:
            continue
        inputs = clean_inputs(ind.get("custom_inputs"), type_, conditions)
        used = columns_used(inputs)
        p.update_record(
            "indicator",
            ind["id"],
            {**ind, **describe(type_), "custom_inputs": inputs, "column": used[0] if used else None},
        )


def inputs_ready(inputs: dict[str, dict[str, Any]]) -> bool:
    if not inputs or not columns_used(inputs):
        return False
    for b in inputs.values():
        if b["kind"] == "sum" and not b.get("column"):
            return False
        if any(not c["values"] for c in b["conditions"]):
            return False
    return True


def columns_used(inputs: dict[str, dict[str, Any]]) -> list[str]:
    cols: list[str] = []
    for b in inputs.values():
        cols += [c["column"] for c in b["conditions"]]
        if b["kind"] == "sum" and b.get("column"):
            cols.append(b["column"])
    return list(dict.fromkeys(cols))


def quantity_columns(inputs: dict[str, dict[str, Any]]) -> list[pl.Expr]:
    """One numeric column per quantity: 1 or 0 for a count, the column's value or 0 for a sum.

    A row whose condition column is empty does not meet the condition.
    """
    exprs = []
    for name, b in inputs.items():
        if b["conditions"]:
            hits = [pl.col(c["column"]).cast(pl.Utf8).is_in(c["values"]) for c in b["conditions"]]
            met = pl.all_horizontal(hits) if b["combine"] == "all" else pl.any_horizontal(hits)
            met = met.fill_null(False)
        else:
            met = pl.lit(True)
        if b["kind"] == "sum":
            value = pl.col(b["column"]).cast(pl.Float64, strict=False).fill_null(0.0)
            exprs.append(pl.when(met).then(value).otherwise(0.0).alias("." + name))
        else:
            exprs.append(pl.when(met).then(1.0).otherwise(0.0).alias("." + name))
    return exprs


def r_lines(inputs: dict[str, dict[str, Any]], quote: Any) -> str:
    """The same quantities in R, for the reproducible script."""
    lines = []
    for name, b in inputs.items():
        if b["conditions"]:
            hits = [f"(donnees$`{c['column']}` %in% c({quote(c['values'])}))" for c in b["conditions"]]
            # `%in%` is FALSE for an empty cell, so a row with a missing value never meets a condition.
            met = "(" + (" & " if b["combine"] == "all" else " | ").join(hits) + ")"
        else:
            met = "TRUE"
        if b["kind"] == "sum":
            lines.append(f"donnees$`.{name}` <- ifelse({met}, as.numeric(donnees$`{b['column']}`), 0)")
            lines.append(f"donnees$`.{name}`[is.na(donnees$`.{name}`)] <- 0")
        else:
            lines.append(f"donnees$`.{name}` <- as.numeric({met})")
    return "\n".join(lines)
