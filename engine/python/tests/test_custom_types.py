# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 GAYI Komi Selassi and SANOUSSI Moudjibou

"""Indicator types defined by the user: the formula, the types of a project and the estimates they give."""

from __future__ import annotations

import io
import json
import math

import pytest

from sme_engine import custom_types
from sme_engine.methods import register
from sme_engine.r_bridge import RBridge, find_rscript
from sme_engine.rpc import RpcError, Server

NAMES = list("ABCD")


def key_of(fn, *args):
    with pytest.raises(RpcError) as err:
        fn(*args)
    return err.value.data["key"]


def test_formula_is_read_and_rewritten_for_r():
    assert custom_types.compile_formula("(A/B)/(C/D)", NAMES) == ("(.A / .B) / (.C / .D)", list("ABCD"))
    assert custom_types.compile_formula("100 * A / B", NAMES)[0] == "100 * .A / .B"
    assert custom_types.compile_formula("0,5 * A / B", NAMES)[0] == "0.5 * .A / .B"
    r_expr, used = custom_types.compile_formula("log(A / B) + sqrt(C) - exp(2) ^ -1", NAMES)
    assert used == ["A", "B", "C"] and "log(" in r_expr and "sqrt(" in r_expr


def test_formula_never_carries_code():
    for bad in ["system('rm -rf /')", "A; B", "A / Z", "A B", "A +", "(A", "log A", "A[1]", "A$B", "`A`", "1"]:
        assert key_of(custom_types.compile_formula, bad, NAMES).startswith("custom_formula") or bad == "1"
    assert key_of(custom_types.compile_formula, "1", NAMES) == "custom_formula_empty"
    assert key_of(custom_types.compile_formula, "", NAMES) == "field_required"
    assert key_of(custom_types.compile_formula, "A" * 300, NAMES) == "field_too_long"


def risk_ratio(**extra):
    return {
        "name": "Risque relatif",
        "description": "Risque chez les exposés sur le risque chez les non exposés",
        "variables": [
            {"label": "Exposés malades", "kind": "count"},
            {"label": "Exposés", "kind": "count"},
            {"label": "Non exposés malades", "kind": "count"},
            {"label": "Non exposés", "kind": "count"},
        ],
        "formula": "(A / B) / (C / D)",
        "interval": "log",
        **extra,
    }


def test_a_type_is_checked():
    ok = custom_types.validate(risk_ratio(), [])
    assert [v["name"] for v in ok["variables"]] == NAMES and ok["uses"] == NAMES
    assert ok["r_expr"] == "(.A / .B) / (.C / .D)"
    assert (
        key_of(custom_types.validate, risk_ratio(), [{"id": "x", "name": "risque RELATIF"}]) == "custom_type_duplicate"
    )
    # Renaming a type is not a duplicate of itself.
    assert custom_types.validate(risk_ratio(), [{"id": "x", "name": "Risque relatif"}], "x")["name"] == "Risque relatif"
    assert key_of(custom_types.validate, risk_ratio(variables=[{"label": "a"}]), []) == "custom_variables_count"
    assert key_of(custom_types.validate, risk_ratio(formula="A / E"), []) == "custom_formula_unknown"
    assert key_of(custom_types.validate, risk_ratio(name=" "), []) == "field_required"
    assert key_of(custom_types.validate, risk_ratio(interval="other"), []) == "invalid_params"


def test_quantities_are_counts_or_sums():
    import polars as pl

    df = pl.DataFrame({"sex": ["f", "m", "f", None], "age": ["10", "20", None, "40"], "sick": ["y", "n", "y", "y"]})
    inputs = {
        "A": {"kind": "count", "conditions": [{"column": "sex", "values": ["f"]}], "combine": "all", "column": None},
        "B": {"kind": "sum", "conditions": [{"column": "sick", "values": ["y"]}], "combine": "all", "column": "age"},
        "C": {"kind": "count", "conditions": [], "combine": "all", "column": None},
    }
    out = df.select(custom_types.quantity_columns(inputs))
    assert out[".A"].to_list() == [1.0, 0.0, 1.0, 0.0]  # an empty cell does not meet a condition
    assert out[".B"].to_list() == [10.0, 0.0, 0.0, 40.0]
    assert out[".C"].to_list() == [1.0] * 4
    assert custom_types.columns_used(inputs) == ["sex", "sick", "age"]
    assert custom_types.inputs_ready(inputs)
    inputs["B"]["column"] = None
    assert not custom_types.inputs_ready(inputs)
    assert not custom_types.inputs_ready({})


@pytest.fixture()
def call():
    bridge = RBridge()
    server = Server(stdin=io.StringIO(), stdout=io.StringIO())
    register(server, bridge)

    def _call(method, params=None):
        resp = server.handle_line(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}))
        if "error" in resp:
            raise RuntimeError((resp["error"].get("data") or {}).get("key", "") + ": " + resp["error"]["message"])
        return resp["result"]

    yield _call
    bridge.stop()


def cohort(path, exposed_sick, exposed, unexposed_sick, unexposed, weights=None):
    """Rows of a small cohort: exposed and unexposed people, some of them sick."""
    rows = ["id,exposure,sick,w"]
    n = 0
    for exposure, sick, total in (("yes", exposed_sick, exposed), ("no", unexposed_sick, unexposed)):
        for i in range(total):
            w = (weights or {}).get(exposure, 1)
            rows.append(f"{n},{exposure},{'yes' if i < sick else 'no'},{w}")
            n += 1
    path.write_text("\n".join(rows), encoding="utf-8")


def bind(**over):
    cond = lambda col, vals: [{"column": col, "values": vals}]  # noqa: E731
    both = lambda *pairs: [{"column": c, "values": v} for c, v in pairs]  # noqa: E731
    inputs = {
        "A": {"conditions": both(("exposure", ["yes"]), ("sick", ["yes"])), "combine": "all"},
        "B": {"conditions": cond("exposure", ["yes"]), "combine": "all"},
        "C": {"conditions": both(("exposure", ["no"]), ("sick", ["yes"])), "combine": "all"},
        "D": {"conditions": cond("exposure", ["no"]), "combine": "all"},
    }
    inputs.update(over)
    return inputs


def setup_rr(call, tmp_path, *, weights=None, design=None):
    csv = tmp_path / "cohort.csv"
    cohort(csv, 40, 100, 30, 300, weights)
    call("project.create", {"path": str(tmp_path / "p.sme"), "name": "Cohort"})
    ds = call("dataset.import", {"path": str(csv), "name": "Cohort", "round": "baseline"})["created"]
    call("dataset.update", {"id": ds, "design": design or {"weights": None, "strata": [], "cluster": None}})
    snap = call("indicator_type.save", {"type": risk_ratio()})
    type_id = snap["created"]
    node = call("framework.add", {"title": "Impact"})["created"]
    saved = call(
        "indicator.save",
        {
            "node_id": node,
            "indicator": {
                "name": "RR of the disease",
                "unit": "custom",
                "custom_type": type_id,
                "custom_inputs": bind(),
                "direction": "decrease",
            },
        },
    )
    return ds, type_id, saved["saved"], node


@pytest.mark.skipif(find_rscript() is None, reason="R not installed")
def test_relative_risk_matches_the_hand_calculation(call, tmp_path):
    ds, _, ind, _ = setup_rr(call, tmp_path)
    res = call("analysis.indicator", {"id": ind})
    (row,) = res["rounds"]
    r = row["result"]
    assert "error_key" not in r, r
    assert r["estimate"] == pytest.approx(4.0)  # (40 / 100) / (30 / 300)
    # Standard error of ln(RR) for a simple random sample: sqrt(1/a - 1/n1 + 1/c - 1/n0).
    se_log = math.sqrt(1 / 40 - 1 / 100 + 1 / 30 - 1 / 300)
    assert r["se"] / r["estimate"] == pytest.approx(se_log, rel=0.03)
    assert r["ci_low"] > 0 and r["ci_low"] < 4.0 < r["ci_high"]
    assert r["ci_low"] == pytest.approx(4.0 * math.exp(-1.96 * se_log), rel=0.05)
    assert r["method_key"] == "custom_delta" and "svycontrast" in r["script"]
    assert "ifelse" not in r["script"] and "donnees$`.A`" in r["script"]


@pytest.mark.skipif(find_rscript() is None, reason="R not installed")
def test_relative_risk_follows_the_weights(call, tmp_path):
    design = {"weights": "w", "strata": [], "cluster": None}
    ds, _, ind, _ = setup_rr(call, tmp_path, weights={"yes": 1, "no": 3}, design=design)
    r = call("analysis.indicator", {"id": ind})["rounds"][0]["result"]
    assert "error_key" not in r, r
    # Weighted: exposed 40 / 100, unexposed 30 * 3 / (300 * 3) = 0.1 again, so the weights change nothing here,
    # but the estimate must be computed on the weighted totals.
    assert r["estimate"] == pytest.approx(4.0)
    assert r["method_key"] == "custom_delta" and "svydesign" in r["script"]
    # Different weights inside a group change the estimate.
    csv = tmp_path / "cohort2.csv"
    csv.write_text(
        "id,exposure,sick,w\n"
        + "\n".join(
            f"{i},{'yes' if i < 50 else 'no'},{'yes' if i % 5 == 0 else 'no'},{1 if i % 2 else 3}" for i in range(200)
        ),
        encoding="utf-8",
    )
    ds2 = call("dataset.import", {"path": str(csv), "name": "Second", "round": "endline"})["created"]
    call("dataset.update", {"id": ds2, "design": design})
    rows = call("analysis.indicator", {"id": ind})["rounds"]
    second = next(x for x in rows if x["dataset_id"] == ds2)["result"]
    w = lambda i: 1 if i % 2 else 3  # noqa: E731
    rows_ = [(i < 50, i % 5 == 0, w(i)) for i in range(200)]
    a = sum(x[2] for x in rows_ if x[0] and x[1])
    b = sum(x[2] for x in rows_ if x[0])
    c = sum(x[2] for x in rows_ if not x[0] and x[1])
    d = sum(x[2] for x in rows_ if not x[0])
    assert second["estimate"] == pytest.approx((a / b) / (c / d))


@pytest.mark.skipif(find_rscript() is None, reason="R not installed")
def test_two_collections_of_a_custom_type_are_compared(call, tmp_path):
    ds, _, ind, _ = setup_rr(call, tmp_path)
    csv = tmp_path / "later.csv"
    cohort(csv, 20, 100, 30, 300)
    ds2 = call("dataset.import", {"path": str(csv), "name": "Later", "round": "endline"})["created"]
    res = call("analysis.compare_rounds", {"a": ds, "b": ds2})
    (item,) = res["items"]
    assert item["error_key"] is None, item
    comp = item["comparison"]
    assert comp["a"]["estimate"] == pytest.approx(4.0) and comp["b"]["estimate"] == pytest.approx(2.0)
    assert comp["difference"] == pytest.approx(-2.0) and comp["test_key"] == "z_custom"
    assert 0 < comp["p_value"] < 1 and comp["ci_low"] < -2.0 < comp["ci_high"]
    # The indicator screen shows the same comparison.
    assert call("analysis.indicator", {"id": ind})["comparison"]["test_key"] == "z_custom"


def test_types_are_saved_edited_and_kept_while_used(call, tmp_path):
    ds, type_id, ind, node = setup_rr(call, tmp_path)
    snap = call("project.get")
    assert [t["name"] for t in snap["indicator_types"]] == ["Risque relatif"]
    used = next(i for i in snap["indicators"] if i["id"] == ind)
    assert used["custom_name"] == "Risque relatif" and used["custom_formula"] == "(A / B) / (C / D)"
    assert used["custom_labels"]["A"] == "Exposés malades" and used["column"] == "exposure"
    with pytest.raises(RuntimeError, match="custom_type_in_use"):
        call("indicator_type.delete", {"id": type_id})
    # A type may be edited: its indicators follow, with an empty binding for a new quantity.
    bigger = risk_ratio(
        name="Risque relatif et part",
        variables=[*risk_ratio()["variables"], {"label": "Tous", "kind": "count"}],
        formula="(A / B) / (C / D) * E / E",
    )
    call("indicator_type.save", {"id": type_id, "type": bigger})
    after = next(i for i in call("project.get")["indicators"] if i["id"] == ind)
    assert after["custom_name"] == "Risque relatif et part" and sorted(after["custom_inputs"]) == list("ABCDE")
    assert after["custom_inputs"]["E"]["conditions"] == []
    with pytest.raises(RuntimeError, match="custom_type_required"):
        call(
            "indicator.save",
            {"node_id": node, "indicator": {"name": "x", "unit": "custom", "custom_type": "nope", "custom_inputs": {}}},
        )
    call("indicator.delete", {"id": ind})
    call("indicator_type.delete", {"id": type_id})
    assert call("project.get")["indicator_types"] == []


@pytest.mark.skipif(find_rscript() is None, reason="R not installed")
def test_the_monitoring_plan_spells_out_the_formula(call, tmp_path):
    from openpyxl import load_workbook

    setup_rr(call, tmp_path)
    out = call("report.plan", {"path": str(tmp_path / "plan.xlsx"), "lang": "fr"})
    text = " ".join(
        str(c.value) for ws in load_workbook(out["path"]).worksheets for row in ws.iter_rows() for c in row if c.value
    )
    assert "(A / B) / (C / D)" in text and "Exposés malades" in text and "Risque relatif" in text
