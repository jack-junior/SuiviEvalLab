# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 GAYI Komi Selassi and SANOUSSI Moudjibou

"""Identifier columns (one or several) and the type of weighting."""

from __future__ import annotations

import io
import json

import polars as pl
import pytest

from sme_engine import cleaning, datasets, quality
from sme_engine.methods import register
from sme_engine.r_bridge import RBridge, find_rscript
from sme_engine.rpc import RpcError, Server

NO_DESIGN = {"weights": None, "strata": [], "cluster": None}
NO_LABELS = {"columns": {}, "values": {}}


def issues(df: pl.DataFrame, **spec):
    found = quality.diagnose(df, {"design": NO_DESIGN, "labels": NO_LABELS, **spec})["issues"]
    return {i["key"]: i for i in found}


def test_identifier_spans_several_columns():
    df = pl.DataFrame(
        {
            "village": ["a", "a", "b", "a", None],
            "hh": ["1", "2", "1", "1", "1"],
            "x": ["p", "q", "r", "s", "t"],
        }
    )
    dup = issues(df, id_columns=["village", "hh"])["duplicate_id"]
    assert dup["column"] == "village + hh" and dup["count"] == 1
    assert dup["samples"] == ["a | 1"]
    # A row with an empty part has no identifier: it is not compared.
    assert dup["fix"]["columns"] == ["village", "hh"]

    rule = cleaning.validate(dup["fix"], df.columns)
    cleaned, _ = cleaning.apply(df, [rule])
    assert cleaned.height == df.height - 1
    assert "duplicate_id" not in issues(cleaned, id_columns=["village", "hh"])

    # The household number alone repeats much more: the combination is what identifies a row.
    assert issues(df, id_columns=["hh"])["duplicate_id"]["count"] == 3
    # Projects saved before several columns were allowed hold the single form.
    assert issues(df, id_column="hh")["duplicate_id"]["count"] == 3


def test_identifier_columns_are_checked():
    cols = ["a", "b", "c"]
    assert datasets.validate_id_columns({"id_columns": ["a", "b", "a"]}, cols) == ["a", "b"]
    assert datasets.validate_id_columns({"id_column": "c"}, cols) == ["c"]
    assert datasets.validate_id_columns({}, cols) == []
    with pytest.raises(RpcError) as err:
        datasets.validate_id_columns({"id_columns": ["a", "zz"]}, cols)
    assert err.value.data["key"] == "column_not_found"
    many = [f"c{i}" for i in range(datasets.MAX_ID_COLUMNS + 1)]
    with pytest.raises(RpcError) as err:
        datasets.validate_id_columns({"id_columns": many}, many)
    assert err.value.data["key"] == "id_columns_too_many"
    assert datasets.id_columns({"id_column": "a"}) == ["a"]
    assert datasets.id_columns({"id_column": "a", "id_columns": ["b", "c"]}) == ["b", "c"]
    assert datasets.id_columns({}) == []


def test_key_joins_the_columns_and_is_empty_when_a_part_is_missing():
    df = pl.DataFrame({"a": [1, 2, None], "b": ["x", "y", "z"]})
    keys = df.select(datasets.key_expr(["a", "b"]).alias("k"))["k"].to_list()
    assert keys == [f"1{datasets.KEY_SEP}x", f"2{datasets.KEY_SEP}y", None]
    assert df.select(datasets.key_expr(["b"]).alias("k"))["k"].to_list() == ["x", "y", "z"]


def test_design_keeps_only_a_non_default_weight_type():
    cols = ["w", "s", "c"]
    base = {"weights": "w", "strata": ["s"], "cluster": "c"}
    assert datasets.validate_design(base, cols) == base
    assert datasets.validate_design({**base, "weight_type": "sampling"}, cols) == base
    assert datasets.validate_design({**base, "weight_type": "frequency"}, cols)["weight_type"] == "frequency"
    # Without a weight column there is no type to keep.
    assert "weight_type" not in datasets.validate_design({"weights": None, "weight_type": "frequency"}, cols)
    with pytest.raises(RpcError) as err:
        datasets.validate_design({**base, "weight_type": "other"}, cols)
    assert err.value.data["key"] == "weight_type_invalid"


def test_frequency_weights_repeat_the_rows():
    df = pl.DataFrame({"w": ["2", "0", "3.4", None, "x"], "v": ["a", "b", "c", "d", "e"]})
    design = {"weights": "w", "strata": [], "cluster": None, "weight_type": "frequency"}
    out = datasets.apply_weight_type(df, design)
    assert out["v"].to_list() == ["a", "a", "c", "c", "c"]
    assert out["w"].to_list() == [1.0] * 5
    # The other types leave the table as it is.
    for kind in ("sampling", "normalised"):
        same = datasets.apply_weight_type(df, {**design, "weight_type": kind})
        assert same.equals(df)
    assert datasets.apply_weight_type(df, NO_DESIGN).equals(df)
    huge = pl.DataFrame({"w": [str(datasets.MAX_EXPANDED_ROWS + 1)], "v": ["a"]})
    with pytest.raises(RpcError) as err:
        datasets.apply_weight_type(huge, design)
    assert err.value.data["key"] == "weights_frequency_too_large"


def test_normalised_weights_are_not_flagged_as_unexpected():
    n = 100
    df = pl.DataFrame({"w": ["1.0"] * n})
    base = {"weights": "w", "strata": [], "cluster": None}
    assert "weights_normalised" in issues(df, design=base)
    assert "weights_normalised" not in issues(df, design={**base, "weight_type": "normalised"})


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


def import_households(call, tmp_path, **params):
    rows = ["village,hh,person,weight,income"]
    for i in range(60):
        rows.append(f"v{i % 3},{i % 10},{i // 10},{1 + i % 4},{1000 + 17 * i}")
    csv = tmp_path / "data.csv"
    csv.write_text("\n".join(rows), encoding="utf-8")
    call("project.create", {"path": str(tmp_path / "p.sme"), "name": "Test"})
    return call("dataset.import", {"path": str(csv), "name": "Menages", "round": "baseline", **params})["created"]


def dataset(call, ds_id):
    return next(d for d in call("project.get")["datasets"] if d["id"] == ds_id)


def test_identifier_columns_are_saved_and_changed(call, tmp_path):
    ds = import_households(call, tmp_path, id_columns=["village", "hh", "person"])
    d = dataset(call, ds)
    assert d["id_columns"] == ["village", "hh", "person"] and d["id_column"] == "village"
    call("dataset.update", {"id": ds, "id_columns": ["hh", "person"]})
    d = dataset(call, ds)
    assert d["id_columns"] == ["hh", "person"] and d["id_column"] == "hh"
    call("dataset.update", {"id": ds, "id_columns": []})
    d = dataset(call, ds)
    assert d["id_columns"] == [] and d["id_column"] is None
    with pytest.raises(RuntimeError, match="column_not_found"):
        call("dataset.update", {"id": ds, "id_columns": ["nope"]})
    # The old single form is still accepted.
    call("dataset.update", {"id": ds, "id_column": "hh"})
    assert dataset(call, ds)["id_columns"] == ["hh"]


def test_import_without_a_choice_guesses_the_identifier(call, tmp_path):
    csv = tmp_path / "k.csv"
    csv.write_text("_uuid,x\nu1,1\nu2,2\n", encoding="utf-8")
    call("project.create", {"path": str(tmp_path / "k.sme"), "name": "K"})
    ds = call("dataset.import", {"path": str(csv), "name": "K", "round": "baseline"})["created"]
    assert dataset(call, ds)["id_columns"] == ["_uuid"]
    # An explicit empty choice means no identifier.
    ds2 = call("dataset.import", {"path": str(csv), "name": "K2", "round": "baseline", "id_columns": []})["created"]
    assert dataset(call, ds2)["id_columns"] == []


def test_preview_shows_the_first_twenty_rows(call, tmp_path):
    csv = tmp_path / "long.csv"
    csv.write_text("a,b\n" + "\n".join(f"{i},x{i}" for i in range(100)), encoding="utf-8")
    info = call("dataset.inspect", {"path": str(csv)})
    assert len(info["sample"]) == 20 and info["columns"] == ["a", "b"] and info["id_columns"] == []


@pytest.mark.skipif(find_rscript() is None, reason="R not installed")
def test_frequency_weights_estimate_like_the_repeated_rows(call, tmp_path):
    ds = import_households(call, tmp_path)

    def mean_income(design):
        call("dataset.update", {"id": ds, "design": design})
        snap = call("analysis.save", {"analysis": {"dataset_id": ds, "type": "descriptives", "variables": ["income"]}})
        res = call("analysis.run", {"id": snap["created"], "lang": "en"})
        assert "error" not in res, res
        t = next(t for t in res["tables"] if t["key"] == "numeric")
        keys = [c["label"] if c["data"] else c["key"] for c in t["columns"]]
        return dict(zip(keys, t["rows"][0], strict=True))

    base = {"weights": "weight", "strata": [], "cluster": None}
    sampling = mean_income(base)
    frequency = mean_income({**base, "weight_type": "frequency"})
    weights = [1 + i % 4 for i in range(60)]
    incomes = [1000 + 17 * i for i in range(60)]
    expected = sum(w * x for w, x in zip(weights, incomes, strict=True)) / sum(weights)
    assert sampling["mean"] == pytest.approx(expected)
    assert frequency["mean"] == pytest.approx(expected)


@pytest.mark.skipif(find_rscript() is None, reason="R not installed")
def test_two_collections_are_compared_on_every_indicator(call, tmp_path):
    base = tmp_path / "base.csv"
    end = tmp_path / "end.csv"
    base.write_text(
        "hh,water\n" + "\n".join(f"{i},{'yes' if i % 4 == 0 else 'no'}" for i in range(80)), encoding="utf-8"
    )
    end.write_text(
        "hh,water\n" + "\n".join(f"{i},{'yes' if i % 4 != 0 else 'no'}" for i in range(80)), encoding="utf-8"
    )
    call("project.create", {"path": str(tmp_path / "c.sme"), "name": "C"})
    # Both files stay in the project: a second import never replaces the first.
    d1 = call("dataset.import", {"path": str(base), "name": "Baseline", "round": "baseline"})["created"]
    d2 = call("dataset.import", {"path": str(end), "name": "Midline", "round": "midline"})["created"]
    assert {d["id"] for d in call("project.get")["datasets"]} == {d1, d2}

    node = call("framework.add", {"title": "Impact"})["created"]
    call(
        "indicator.save",
        {
            "node_id": node,
            "indicator": {
                "name": "Access to water",
                "unit": "percent",
                "conditions": [{"column": "water", "values": ["yes"]}],
            },
        },
    )
    res = call("analysis.compare_rounds", {"a": d1, "b": d2})
    assert res["a"]["round"] == "baseline" and res["b"]["round"] == "midline"
    (item,) = res["items"]
    assert item["error_key"] is None, item
    comp = item["comparison"]
    assert comp["a"]["estimate"] == pytest.approx(0.25) and comp["b"]["estimate"] == pytest.approx(0.75)
    assert comp["difference"] == pytest.approx(0.5) and comp["p_value"] < 0.001
    with pytest.raises(RuntimeError, match="compare_same_dataset"):
        call("analysis.compare_rounds", {"a": d1, "b": d1})
