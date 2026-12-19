# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 GAYI Komi Selassi and SANOUSSI Moudjibou

"""Engine methods for projects, framework, indicators, data, cleaning, analysis and report.

The interface sees a project as one "snapshot" (project info, framework,
indicators, datasets with their cleaning journal). Methods that change something
return the new snapshot, so the interface never has to merge state itself.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import polars as pl

from . import (
    __version__,
    analyses,
    attachments,
    cleaning,
    cleaning_free,
    cleaning_more,
    connectors_rpc,
    custom_types,
    datasets,
    formula,
    frameworks,
    indicators,
    merge,
    places,
    project_setup,
    quality,
    r_user,
    reception,
    reception_rpc,
    registers_rpc,
    report_content,
    rscript,
    stattests,
    team_rpc,
    trust,
    xlsform,
)
from .project import Project, Workspace, _err, _text
from .r_bridge import RBridge
from .rpc import INVALID_PARAMS, RpcError, Server

ROUND_ORDER = {r: i for i, r in enumerate(datasets.ROUNDS)}


class _UserR:
    """What the cleaning journal needs to run R scripts: the trust list and an R process."""

    def trusted(self, code: str) -> bool:
        return trust.is_trusted(code)

    def run_r(self, df: pl.DataFrame, code: str) -> tuple[pl.DataFrame, str]:
        return r_user.run_cleaning(df, code)


class Service:
    def __init__(self, workspace: Workspace, bridge: RBridge):
        self.ws = workspace
        self.bridge = bridge
        self._raw: dict[str, pl.DataFrame] = {}
        self._clean: dict[str, tuple[str, pl.DataFrame, list[dict[str, Any]]]] = {}
        self._merged: dict[str, tuple[str, pl.DataFrame, dict[str, Any]]] = {}
        self._results: dict[str, Any] = {}
        self._rows: dict[str, tuple[str, pl.Series]] = {}

    # ----- state ------------------------------------------------------------------

    @property
    def project(self) -> Project:
        return self.ws.require()

    def reset_caches(self) -> None:
        self._raw.clear()
        self._merged.clear()
        self._clean.clear()
        self._rows.clear()
        self._results.clear()

    def snapshot(self) -> dict[str, Any]:
        p = self.project
        ds_list = []
        for ds in p.records("dataset"):
            rules = p.records("cleaning_rule", ds["id"])
            try:
                _, cleaned, effects = self.cleaned(ds["id"])
            except RpcError as exc:  # a merged file whose sources no longer join
                ds_list.append({**ds, "rules": rules, "clean_rows": 0, "error": str(exc)})
                continue
            by_id = {e["id"]: e for e in effects}
            for r in rules:
                r["effect"] = by_id.get(r["id"])
                if r["kind"] in cleaning_more.KINDS:
                    r["description"] = {lang: cleaning_more.describe(r, lang) for lang in ("fr", "en")}
                elif r["kind"] in cleaning_free.KINDS:
                    r["description"] = {lang: cleaning_free.describe(r, lang) for lang in ("fr", "en")}
                if r["kind"] == "r_script":
                    r["trusted"] = trust.is_trusted(r["code"])
            extra: dict[str, Any] = {}
            if ds.get("merge"):
                extra["merge"] = {**ds["merge"], "stats": self.merged(ds)[2]}
            if ds.get("stack"):
                extra["stack"] = {**ds["stack"], "stats": self.merged(ds)[2]}
            derived = self.derived_columns(ds, rules, cleaned)
            ds_list.append({**ds, **extra, "rules": rules, "clean_rows": cleaned.height, "derived_columns": derived})
        return {
            "project": p.info(),
            "framework": p.framework(),
            "indicators": self.ordered_indicators(),
            "datasets": ds_list,
            "tests": p.records("saved_test"),
            "analyses": [
                {**a, "trusted": trust.is_trusted(a["code"])} if a["type"] == "r_script" else a
                for a in p.records("analysis")
            ],
            "untrusted_scripts": self.untrusted_scripts(ds_list),
            "report_content": report_content.load(p),
            **project_setup.state(p),
            **reception_rpc.state(p),
            **registers_rpc.state(p),
            "team": team_rpc.team_state(p),
            "attachments": attachments.counts(p),
            "connections": p.records("connection"),
        }

    def untrusted_scripts(self, ds_list: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        """R code in the project not yet accepted on this computer (paused until accepted)."""
        out = []
        for ds in ds_list if ds_list is not None else self.project.records("dataset"):
            rules = ds.get("rules") if "rules" in ds else self.project.records("cleaning_rule", ds["id"])
            for r in rules:
                if r["kind"] == "r_script" and not trust.is_trusted(r["code"]):
                    out.append({"where": "cleaning", "id": r["id"], "dataset": ds["name"], "code": r["code"]})
        for a in self.project.records("analysis"):
            if a["type"] == "r_script" and not trust.is_trusted(a["code"]):
                out.append({"where": "analysis", "id": a["id"], "title": a.get("title") or "", "code": a["code"]})
        return out

    def trust_scripts(self, params: dict[str, Any]) -> dict[str, Any]:
        ids = params.get("ids")
        if not isinstance(ids, list):
            raise _err("ids must be a list", "invalid_params")
        codes = [s["code"] for s in self.untrusted_scripts() if s["id"] in ids]
        trust.trust(codes)
        self._clean.clear()
        self._merged.clear()
        self._results.clear()
        return self.snapshot()

    def ordered_indicators(self) -> list[dict[str, Any]]:
        """Indicators in framework order (node order, then position under the node)."""
        order = {n["id"]: i for i, n in enumerate(self.project.framework())}
        return sorted(self.project.records("indicator"), key=lambda r: order.get(r["node_id"], 1 << 30))

    # ----- data -------------------------------------------------------------------

    def dataset_spec(self, dataset_id: Any) -> dict[str, Any]:
        return self.project.record("dataset", dataset_id)

    def raw(self, dataset_id: str) -> pl.DataFrame:
        spec = self.dataset_spec(dataset_id)
        if spec.get("merge") or spec.get("stack"):
            return self.merged(spec)[1]
        if dataset_id not in self._raw:
            self._raw[dataset_id] = datasets.from_parquet(self.project.blob("dataset", "raw", dataset_id))
        return self._raw[dataset_id]

    def merged(self, spec: dict[str, Any]) -> tuple[str, pl.DataFrame, dict[str, Any]]:
        """Rows of a merged or stacked dataset, built from the cleaned data of its sources. Cached."""
        if spec.get("stack"):
            st = spec["stack"]
            parts = [(self.dataset_spec(i)["name"], self.cleaned(i)) for i in st["sources"]]
            signature = hashlib.sha256(json.dumps([[p[1][0] for p in parts], st], sort_keys=True).encode()).hexdigest()
            cached = self._merged.get(spec["id"])
            if cached and cached[0] == signature:
                return cached
            df, stats = merge.stack([(name, c[1]) for name, c in parts], st["source_column"])
            self._merged[spec["id"]] = (signature, df, stats)
            return self._merged[spec["id"]]
        m = spec["merge"]
        lsig, left, _ = self.cleaned(m["left"])
        rsig, right, _ = self.cleaned(m["right"])
        signature = hashlib.sha256(json.dumps([lsig, rsig, m], sort_keys=True).encode()).hexdigest()
        cached = self._merged.get(spec["id"])
        if cached and cached[0] == signature:
            return cached
        df, stats = merge.join(left, right, m)
        self._merged[spec["id"]] = (signature, df, stats)
        return self._merged[spec["id"]]

    def cleaned(self, dataset_id: str) -> tuple[str, pl.DataFrame, list[dict[str, Any]]]:
        """Raw data with missing codes as nulls, then the enabled rules in order. Cached."""
        spec = self.dataset_spec(dataset_id)
        rules = self.project.records("cleaning_rule", dataset_id)
        source = self.merged(spec)[0] if spec.get("merge") or spec.get("stack") else None
        trusted = [trust.is_trusted(r["code"]) for r in rules if r["kind"] == "r_script"]
        signature = hashlib.sha256(
            json.dumps(
                [dataset_id, spec["na_values"], rules, source, trusted], sort_keys=True, ensure_ascii=False
            ).encode()
        ).hexdigest()
        cached = self._clean.get(dataset_id)
        if cached and cached[0] == signature:
            return cached
        df = cleaning.missing_to_null(self.raw(dataset_id), spec["na_values"])
        df, effects = cleaning.apply(df, rules, ctx=_UserR(), keep_rows=True)
        rows = df[cleaning.ROW]
        df = df.drop(cleaning.ROW)
        self._rows[dataset_id] = (signature, rows)
        self._clean[dataset_id] = (signature, df, effects)
        return self._clean[dataset_id]

    def row_numbers(self, dataset_id: str) -> pl.Series:
        """Row number in the file of each row of the cleaned table (for the data table and corrections)."""
        sig = self.cleaned(dataset_id)[0]
        cached = self._rows.get(dataset_id)
        if cached and cached[0] == sig:
            return cached[1]
        self._clean.pop(dataset_id, None)
        self.cleaned(dataset_id)
        return self._rows[dataset_id][1]

    def column_names(self, dataset_id: Any, skip_rule: Any = None) -> list[str]:
        """Columns of the file plus those its cleaning rules create, in order."""
        spec = self.dataset_spec(dataset_id)
        names = [c["name"] for c in spec["columns"]]
        rules = self.project.records("cleaning_rule", spec["id"])
        for r in rules:
            if r["id"] != skip_rule:
                names += [c for c in cleaning.new_columns(r) if c not in names]
        if any(r["kind"] == "r_script" for r in rules):  # columns an R script creates are known once it ran
            try:
                names += [c for c in self.cleaned(spec["id"])[1].columns if c not in names]
            except RpcError:
                pass
        return names

    def derived_columns(self, spec: dict[str, Any], rules: list[dict[str, Any]], df: pl.DataFrame) -> list[Any]:
        """Description of the columns created by the cleaning rules, as present in the cleaned table."""
        raw = {c["name"] for c in spec["columns"]}
        new: list[str] = []
        for r in rules:
            new += [c for c in cleaning.new_columns(r) if c not in raw and c not in new and c in df.columns]
        new += [c for c in df.columns if c not in raw and c not in new]
        return datasets.describe_columns(df.select(new), []) if new else []

    def import_dataset(self, params: dict[str, Any]) -> dict[str, Any]:
        path = Path(_text(params, "path", max_len=4000))
        name = _text(params, "name", max_len=200)
        round_ = params.get("round", "baseline")
        sheet = params.get("sheet")
        df = datasets.load(path, sheet if isinstance(sheet, str) else None)
        spec = datasets.new_spec(name, round_, path, sheet if isinstance(sheet, str) else None, df, params)
        form = params.get("form")
        if isinstance(form, dict) and isinstance(form.get("survey"), str):
            parsed = xlsform.parse(path, form["survey"], form.get("choices"), df.columns)
            spec["labels"] = parsed["labels"]
            spec["form_source"] = {"file": path.name, **form}
        new_id = self.project.insert_record("dataset", spec, raw=datasets.to_parquet(df))
        self._raw[new_id] = df
        return {**self.snapshot(), "created": new_id}

    def update_dataset(self, params: dict[str, Any]) -> dict[str, Any]:
        spec = self.dataset_spec(params.get("id"))
        names = [c["name"] for c in spec["columns"]]
        if "name" in params:
            spec["name"] = _text(params, "name", max_len=200)
        if "round" in params:
            if params["round"] not in datasets.ROUNDS:
                raise _err("Unknown round", "invalid_round")
            spec["round"] = params["round"]
        if "design" in params:
            spec["design"] = datasets.validate_design(params["design"], names)
        if "attribution" in params:
            spec["attribution"] = _text(params, "attribution", required=False, max_len=500)
        if "period" in params:
            # The reporting period of the collection: its estimates enter the tracking table there.
            code = params["period"] or ""
            if code and code not in {x["code"] for x in self.project.records("period")}:
                raise _err("Unknown period", "period_not_found")
            spec["period"] = code
        if "id_columns" in params or "id_column" in params:
            ids = datasets.validate_id_columns(params, names)
            spec["id_columns"] = ids
            spec["id_column"] = ids[0] if ids else None
        self.project.update_record("dataset", spec["id"], spec)
        self._results.clear()
        return self.snapshot()

    def attach_form(self, params: dict[str, Any]) -> dict[str, Any]:
        """Read labels from a questionnaire file (XLSForm) for an imported dataset."""
        spec = self.dataset_spec(params.get("id"))
        path = Path(_text(params, "path", max_len=4000))
        sheets = datasets.sheet_names(path)
        form = xlsform.find_form(path, sheets)
        if not form:
            raise _err("No XLSForm survey sheet found in this file", "form_not_found")
        parsed = xlsform.parse(path, form["survey"], form.get("choices"), [c["name"] for c in spec["columns"]])
        if parsed["matched_columns"] == 0:
            raise _err("The questionnaire matches no column of this dataset", "form_no_match")
        spec["labels"] = xlsform.merge(spec.get("labels"), parsed["labels"])
        spec["form_source"] = {"file": path.name, **form}
        self.project.update_record("dataset", spec["id"], spec)
        return {
            **self.snapshot(),
            "matched_columns": parsed["matched_columns"],
            "matched_value_lists": parsed["matched_value_lists"],
        }

    def set_labels(self, params: dict[str, Any]) -> dict[str, Any]:
        """Labels typed by the user for one column and its values, in one language."""
        spec = self.dataset_spec(params.get("id"))
        column = params.get("column")
        if column not in self.column_names(spec["id"]):
            raise _err(f"Unknown column: {column}", "column_not_found")
        lang = params.get("lang") if params.get("lang") in ("fr", "en") else "default"
        labels = spec.setdefault("labels", {"columns": {}, "values": {}})
        if "label" in params:
            text = _text(params, "label", required=False, max_len=500)
            col_labels = labels["columns"].setdefault(column, {})
            if text:
                col_labels[lang] = text
            else:
                col_labels.pop(lang, None)
        values = params.get("values")
        if isinstance(values, dict):
            target = labels["values"].setdefault(column, {})
            for code, text in values.items():
                entry = target.setdefault(str(code), {})
                if isinstance(text, str) and text.strip():
                    entry[lang] = text.strip()[:300]
                else:
                    entry.pop(lang, None)
        self.project.update_record("dataset", spec["id"], spec)
        return self.snapshot()

    def export_r(self, params: dict[str, Any]) -> dict[str, Any]:
        """The cleaning journal as an R script, with the raw data as CSV next to it."""
        spec = self.dataset_spec(params.get("id"))
        lang = params.get("lang") if params.get("lang") in ("fr", "en") else "fr"
        path = Path(_text(params, "path", max_len=4000))
        if path.suffix.lower() != ".r":
            path = path.with_suffix(".R")
        raw_path = path.with_name(path.stem + ("_brut.csv" if lang == "fr" else "_raw.csv"))
        self.raw(spec["id"]).write_csv(raw_path, include_bom=True, null_value="")
        rules = self.project.records("cleaning_rule", spec["id"])
        code = rscript.journal(
            spec["name"],
            raw_path.name,
            spec["na_values"],
            rules,
            lang,
            __version__,
            derived=bool(spec.get("merge") or spec.get("stack")),
            columns=self.column_names(spec["id"]),
        )
        path.write_text(code, encoding="utf-8")
        return {"path": str(path), "data": str(raw_path), "rules": len(rules)}

    def export_dataset(self, params: dict[str, Any]) -> dict[str, Any]:
        """Write the cleaned data as CSV (UTF-8 with BOM, so Excel reads accents), for R or Excel."""
        _, df, _ = self.cleaned(params.get("id"))
        path = Path(_text(params, "path", max_len=4000))
        if path.suffix.lower() != ".csv":
            path = path.with_suffix(".csv")
        df.write_csv(path, include_bom=True, null_value="")
        return {"path": str(path), "rows": df.height}

    def merge_datasets(self, params: dict[str, Any]) -> dict[str, Any]:
        """A new dataset joining two others by a key (individuals to their household)."""
        left = self.dataset_spec(params.get("left"))
        right = self.dataset_spec(params.get("right"))
        cols = {d["id"]: [{"name": n} for n in self.column_names(d["id"])] for d in (left, right)}
        m = merge.validate(params, {**left, "columns": cols[left["id"]]}, {**right, "columns": cols[right["id"]]})
        df, stats = merge.join(self.cleaned(left["id"])[1], self.cleaned(right["id"])[1], m)
        names = merge.renamed(
            [c["name"] for c in cols[left["id"]]], [c["name"] for c in cols[right["id"]]], m["right_key"]
        )
        if params.get("dry_run"):
            clashes = [n for c, n in names.items() if n != c]
            return {"stats": stats, "added": len(names), "renamed": clashes}
        design = left.get("design") or {}
        if not design.get("weights"):
            # Individuals often carry no weight; the household weight comes with the household.
            rd = right.get("design") or {}
            design = {
                "weights": names.get(rd.get("weights") or "", None),
                "cluster": names.get(rd.get("cluster") or "", None),
                "strata": [names[c] for c in rd.get("strata") or [] if c in names],
            }
            if not design["weights"]:
                design = datasets.guess_design(df.columns)
        spec = {
            "name": _text(params, "name", max_len=200),
            "round": params.get("round") or left["round"],
            "source_name": f"{left['name']} + {right['name']}",
            "sheet": None,
            "imported_at": datasets.now(),
            "rows": df.height,
            "na_values": [],
            "id_column": left.get("id_column"),
            "id_columns": datasets.id_columns(left),
            "design": datasets.validate_design(design, df.columns),
            "attribution": "; ".join(a for a in {left.get("attribution") or "", right.get("attribution") or ""} if a),
            "labels": merge.labels(left, right, names),
            "columns": datasets.describe_columns(df, []),
            "merge": {**m, "stats": stats},
        }
        if spec["round"] not in datasets.ROUNDS:
            raise _err("Unknown round", "invalid_round")
        new_id = self.project.insert_record("dataset", spec, raw=b"")
        return {**self.snapshot(), "created": new_id}

    def stack_datasets(self, params: dict[str, Any]) -> dict[str, Any]:
        """A new dataset putting the rows of files of the same structure one under the other
        (one file per region, per month or per enumerator team)."""
        ids = params.get("sources")
        if not isinstance(ids, list) or not 2 <= len(ids) <= 50 or len(set(ids)) != len(ids):
            raise _err("Choose 2 to 50 different files", "stack_sources")
        specs = [self.dataset_spec(i) for i in ids]
        st = {"sources": [s["id"] for s in specs], "source_column": "source_file"}
        frames = [(s["name"], self.cleaned(s["id"])[1]) for s in specs]
        df, stats = merge.stack(frames, st["source_column"])
        if params.get("dry_run"):
            return {"stats": stats}
        first = specs[0]
        labels: dict[str, Any] = {"columns": {}, "values": {}}
        for s in reversed(specs):
            lab = s.get("labels") or {}
            labels["columns"].update(lab.get("columns", {}))
            labels["values"].update(lab.get("values", {}))
        spec = {
            "name": _text(params, "name", max_len=200),
            "round": params.get("round") or first["round"],
            "source_name": " + ".join(s["name"] for s in specs),
            "sheet": None,
            "imported_at": datasets.now(),
            "rows": df.height,
            "na_values": [],
            "id_column": first.get("id_column"),
            "id_columns": datasets.id_columns(first),
            "design": datasets.validate_design(first.get("design") or {}, df.columns),
            "attribution": "; ".join(sorted({s.get("attribution") or "" for s in specs} - {""})),
            "labels": labels,
            "columns": datasets.describe_columns(df, []),
            "stack": {**st, "stats": stats},
        }
        if spec["round"] not in datasets.ROUNDS:
            raise _err("Unknown round", "invalid_round")
        new_id = self.project.insert_record("dataset", spec, raw=b"")
        return {**self.snapshot(), "created": new_id}

    def delete_dataset(self, dataset_id: Any) -> dict[str, Any]:
        users = [
            d["name"]
            for d in self.project.records("dataset")
            if (d.get("merge") or {}).get("left") == dataset_id
            or (d.get("merge") or {}).get("right") == dataset_id
            or dataset_id in (d.get("stack") or {}).get("sources", [])
        ]
        if users:
            raise _err(f"This file is used by the merged file {users[0]}: delete that one first", "dataset_in_use")
        for a in self.project.records("analysis"):
            if a.get("dataset_id") == dataset_id:
                self.project.delete_record("analysis", a["id"])
        self.project.delete_record("dataset", dataset_id)
        self._merged.pop(dataset_id, None)
        self._raw.pop(dataset_id, None)
        self._clean.pop(dataset_id, None)
        self._results.clear()
        return self.snapshot()

    def preview(self, params: dict[str, Any]) -> dict[str, Any]:
        dataset_id = params.get("id")
        spec = self.dataset_spec(dataset_id)
        df = self.cleaned(dataset_id)[1] if params.get("cleaned", True) else self.raw(dataset_id)
        offset = max(0, int(params.get("offset") or 0))
        limit = min(200, max(1, int(params.get("limit") or 50)))
        columns = params.get("columns")
        if isinstance(columns, list) and columns:
            df = df.select([c for c in columns if c in df.columns])
        page = df.slice(offset, limit)
        return {"id": spec["id"], "total": df.height, "offset": offset, "columns": page.columns, "rows": page.rows()}

    def rows(self, params: dict[str, Any]) -> dict[str, Any]:
        """A page of the cleaned table for the data editor, with row numbers; optional filter and sort."""
        dataset_id = params.get("id")
        spec = self.dataset_spec(dataset_id)
        df = self.cleaned(spec["id"])[1].with_columns(self.row_numbers(spec["id"]).alias(cleaning.ROW))
        columns = [c for c in df.columns if c != cleaning.ROW]
        filtered = None
        where = params.get("filter")
        if isinstance(where, str) and where.strip():
            df = df.filter(formula.condition_expr(where, columns))
            filtered = df.height
        sort = params.get("sort")
        if isinstance(sort, dict) and sort.get("column") in columns:
            c = sort["column"]
            num = pl.col(c).cast(pl.Float64, strict=False)
            numeric = df[c].drop_nulls().len() > 0 and df.select(num.is_null().sum()).item() == df[c].null_count()
            df = df.sort(num if numeric else pl.col(c), descending=bool(sort.get("descending")), nulls_last=True)
        offset = max(0, int(params.get("offset") or 0))
        limit = min(500, max(1, int(params.get("limit") or 100)))
        page = df.slice(offset, limit)
        edited = {}
        for r in self.project.records("cleaning_rule", spec["id"]):
            if r["kind"] == "edit" and r.get("enabled", True):
                for c in r["cells"]:
                    edited[f"{c['row']}|{c['column']}"] = r["id"]
        page_rows = set(page[cleaning.ROW].to_list())
        return {
            "id": spec["id"],
            "total": df.height,
            "filtered": filtered,
            "offset": offset,
            "columns": columns,
            "row_numbers": page[cleaning.ROW].to_list(),
            "rows": page.select(columns).rows(),
            "edited": [k for k in edited if int(k.split("|", 1)[0]) in page_rows],
        }

    def edit_cells(self, params: dict[str, Any]) -> dict[str, Any]:
        """Corrections typed in the data table, added to the journal.

        They go into the last rule of the journal when it is already a correction
        step, otherwise into a new one; a cell corrected twice keeps the last value.
        """
        spec = self.dataset_spec(params.get("dataset_id"))
        cells = params.get("cells")
        if not isinstance(cells, list) or not cells:
            raise _err("cells must be a non-empty list", "invalid_params")
        df = self.cleaned(spec["id"])[1]
        rows = self.row_numbers(spec["id"])
        index = {n: i for i, n in enumerate(rows.to_list())}
        for c in cells:
            i = index.get(c.get("row")) if isinstance(c, dict) else None
            if i is None:
                raise _err(
                    f"Row {c.get('row') if isinstance(c, dict) else c} is not in the cleaned table", "row_not_found"
                )
            if c.get("column") in df.columns:
                c.setdefault("old", df[c["column"]][i])
        rules = self.project.records("cleaning_rule", spec["id"])
        last = rules[-1] if rules else None
        columns = self.column_names(spec["id"])
        if last and last["kind"] == "edit" and last.get("enabled", True):
            previous = {(c["row"], c["column"]): c for c in last["cells"]}
            for c in cells:
                key = (c.get("row"), c.get("column"))
                if key in previous:  # keep the value before the first correction
                    c["old"] = previous[key]["old"]
                previous[key] = c
            rule = cleaning.validate({**last, "cells": list(previous.values())}, columns)
            self.project.update_record("cleaning_rule", last["id"], rule)
        else:
            rule = cleaning.validate({"kind": "edit", "cells": cells, "note": params.get("note") or ""}, columns)
            self.project.insert_record("cleaning_rule", rule, scope=spec["id"])
        self._results.clear()
        return self.snapshot()

    # ----- free analyses ----------------------------------------------------------

    def save_analysis(self, params: dict[str, Any]) -> dict[str, Any]:
        """Create (no id) or replace an analysis. Returns the snapshot and the id."""
        raw = params.get("analysis") or {}
        if params.get("id"):
            current = self.project.record("analysis", params["id"])
            raw = {**current, **raw}
        spec = self.dataset_spec(raw.get("dataset_id"))
        a = analyses.validate({**raw, "dataset_id": spec["id"]}, self.column_names(spec["id"]))
        if a["type"] == "r_script" and (params.get("analysis") or {}).get("code") is not None:
            trust.trust([a["code"]])  # written on this computer
        if params.get("id"):
            self.project.update_record("analysis", params["id"], a)
            created = params["id"]
        else:
            created = self.project.insert_record("analysis", a)
        return {**self.snapshot(), "created": created}

    def run_analysis(self, params: dict[str, Any]) -> dict[str, Any]:
        lang = params.get("lang") if params.get("lang") in ("fr", "en") else "fr"
        a = self.project.record("analysis", params.get("id"))
        return {"id": a["id"], **analyses.run(self, a, lang)}

    def formula_preview(self, params: dict[str, Any]) -> dict[str, Any]:
        spec = self.dataset_spec(params.get("dataset_id"))
        df = self.cleaned(spec["id"])[1]
        return formula.preview(df, params.get("expression"), condition=bool(params.get("condition")))

    def column_values(self, params: dict[str, Any]) -> dict[str, Any]:
        dataset_id = params.get("id")
        column = params.get("column")
        df = self.cleaned(dataset_id)[1] if params.get("cleaned", True) else self.raw(dataset_id)
        if column not in df.columns:
            raise _err(f"Unknown column: {column}", "column_not_found")
        counts = df[column].value_counts(sort=True, name="n").head(int(params.get("limit") or 60))
        values = [{"value": v, "n": int(n)} for v, n in counts.rows()]
        num = df[column].cast(pl.Float64, strict=False)
        stats = None
        present = df[column].drop_nulls()
        if present.len() and num.drop_nulls().len() == present.len():
            stats = {"min": num.min(), "max": num.max(), "mean": num.mean(), "median": num.median()}
        return {
            "column": column,
            "total": df.height,
            "missing": df[column].null_count(),
            "values": values,
            "stats": stats,
        }

    # ----- cleaning ---------------------------------------------------------------

    def add_rule(self, params: dict[str, Any]) -> dict[str, Any]:
        dataset_id = params.get("dataset_id")
        spec = self.dataset_spec(dataset_id)
        rule = cleaning.validate(params.get("rule") or {}, self.column_names(spec["id"]))
        if rule["kind"] == "r_script":
            trust.trust([rule["code"]])  # written on this computer
        self.project.insert_record("cleaning_rule", rule, scope=dataset_id)
        self._results.clear()
        return self.snapshot()

    def update_rule(self, params: dict[str, Any]) -> dict[str, Any]:
        current = self.project.record("cleaning_rule", params.get("id"))
        merged = {**current, **(params.get("rule") or {})}
        rule = cleaning.validate(merged, self.column_names(current["dataset_id"], skip_rule=current["id"]))
        if rule["kind"] == "r_script" and (params.get("rule") or {}).get("code") is not None:
            trust.trust([rule["code"]])  # edited on this computer
        self.project.update_record("cleaning_rule", current["id"], rule)
        self._results.clear()
        return self.snapshot()

    # ----- indicators -------------------------------------------------------------

    def save_indicator(self, params: dict[str, Any]) -> dict[str, Any]:
        spec = indicators.validate(params.get("indicator") or {})
        if spec["unit"] == "custom":
            kind = custom_types.get(self.project, spec["custom_type"])
            if kind is None:
                raise _err("Choose a type", "custom_type_required")
            spec.update(custom_types.describe(kind))
            spec["custom_inputs"] = custom_types.clean_inputs(spec["custom_inputs"], kind, indicators._conditions)
            used = custom_types.columns_used(spec["custom_inputs"])
            spec["column"] = used[0] if used else None
        if params.get("id"):
            current = self.project.record("indicator", params["id"])
            self.project.update_record("indicator", current["id"], spec)
            created = current["id"]
        else:
            node_id = params.get("node_id")
            node = self.project._node(node_id)
            if not frameworks.carries_indicators(self.project.model(), node["level"]):
                raise _err("This level of the framework does not carry indicators", "indicator_on_activity")
            created = self.project.insert_record("indicator", spec, scope=node_id)
        self._results.clear()
        return {**self.snapshot(), "saved": created}

    # ----- analysis ---------------------------------------------------------------

    def _ordered_datasets(self) -> list[dict[str, Any]]:
        ds = self.project.records("dataset")
        return sorted(ds, key=lambda d: (ROUND_ORDER.get(d["round"], 9), d.get("imported_at", "")))

    @staticmethod
    def _r_quote(values: list[str]) -> str:
        return ", ".join('"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"' for v in values)

    def _prepare(self, ind: dict[str, Any], ds: dict[str, Any], by: bool) -> tuple[pl.DataFrame, dict[str, Any]] | None:
        """The table sent to R and the R arguments, or None if a needed column is missing.

        Outcomes built from several columns (conditions) and crossed breakdowns are
        computed here, so R receives one outcome column; `y_code` is the R
        equivalent, printed in the reproducible script.
        """
        _, df, _ = self.cleaned(ds["id"])
        design = ds["design"]
        unit = ind["unit"]
        conds = ind.get("conditions") or (
            [{"column": ind["column"], "values": ind["success_values"]}]
            if unit == "percent" and ind.get("column")
            else []
        )
        if unit == "custom":
            return self._prepare_custom(ind, df, design)
        groups = [c for c in (ind.get("disaggregation"), ind.get("disaggregation2")) if c] if by else []
        needed = [
            *(c["column"] for c in conds),
            *(groups),
            ind.get("column") if unit in ("mean", "count") else None,
            ind.get("numerator"),
            ind.get("denominator"),
            design.get("weights"),
            design.get("cluster"),
            *(design.get("strata") or []),
        ]
        needed = [c for c in dict.fromkeys(needed) if c]
        if any(c not in df.columns for c in needed):
            return None
        table = datasets.apply_weight_type(df.select(needed), design)
        args: dict[str, Any] = {
            "weights": design.get("weights"),
            "strata": design.get("strata") or None,
            "cluster": design.get("cluster"),
            "level": 0.95,
        }
        y_code = None
        uses_conditions = unit == "percent" or (unit == "count" and ind.get("count_mode") != "sum")
        if uses_conditions:
            hits = [pl.col(c["column"]).is_in(c["values"]) for c in conds]
            missing = pl.any_horizontal([pl.col(c["column"]).is_null() for c in conds])
            met = pl.all_horizontal(hits) if ind.get("combine", "all") == "all" else pl.any_horizontal(hits)
            r_hits = [f"(donnees$`{c['column']}` %in% c({self._r_quote(c['values'])}))" for c in conds]
            r_join = " & " if ind.get("combine", "all") == "all" else " | "
            r_na = " | ".join(f"is.na(donnees$`{c['column']}`)" for c in conds)
            if unit == "percent":
                table = table.with_columns(
                    pl.when(missing)
                    .then(None)
                    .otherwise(pl.when(met).then(pl.lit("1")).otherwise(pl.lit("0")))
                    .alias(".y")
                )
                args.update({"type": "proportion", "var": ".y", "success": ["1"]})
                y_code = f"donnees$y <- as.numeric({r_join.join(r_hits)})\ndonnees$y[{r_na}] <- NA"
            else:
                table = table.with_columns(pl.when(met.fill_null(False)).then(1.0).otherwise(0.0).alias(".y"))
                args.update({"type": "total", "var": ".y"})
                y_code = f"donnees$y <- as.numeric({r_join.join(r_hits)})\ndonnees$y[is.na(donnees$y)] <- 0"
        elif unit == "count":
            args.update({"type": "total", "var": ind["column"]})
        elif unit == "ratio":
            args.update({"type": "ratio", "var": ind["numerator"], "den": ind["denominator"]})
        else:
            args.update({"type": "mean", "var": ind["column"]})
        if groups:
            parts = [pl.col(g).cast(pl.Utf8) for g in groups]
            table = table.with_columns(
                pl.when(pl.any_horizontal([pl.col(g).is_null() for g in groups]))
                .then(None)
                .otherwise(pl.concat_str(parts, separator=" / "))
                .alias(".group")
            )
            args["by"] = ".group"
            r_group = (
                f'donnees$`.group` <- paste(donnees$`{groups[0]}`, donnees$`{groups[1]}`, sep = " / ")'
                if len(groups) == 2
                else f"donnees$`.group` <- donnees$`{groups[0]}`"
            )
            y_code = (
                f"{y_code}\n{r_group}"
                if y_code
                else (f"donnees$y <- as.numeric(donnees$`{args['var']}`)\n{r_group}" if unit != "percent" else None)
            )
        if y_code:
            args["y_code"] = y_code
        return table, args

    def _prepare_custom(
        self, ind: dict[str, Any], df: pl.DataFrame, design: dict[str, Any]
    ) -> tuple[pl.DataFrame, dict[str, Any]] | None:
        """The quantities of a type defined by the user, one numeric column each, and the R arguments."""
        kind = custom_types.get(self.project, ind.get("custom_type"))
        if kind is None:
            raise _err("The type of this indicator was deleted", "custom_type_missing")
        inputs = ind.get("custom_inputs") or {}
        needed = [
            *custom_types.columns_used(inputs),
            design.get("weights"),
            design.get("cluster"),
            *(design.get("strata") or []),
        ]
        needed = [c for c in dict.fromkeys(needed) if c]
        if any(c not in df.columns for c in needed):
            return None
        cols = [c for c in [design.get("weights"), design.get("cluster"), *(design.get("strata") or [])] if c]
        table = df.select(list(dict.fromkeys([*custom_types.columns_used(inputs), *cols])))
        table = table.with_columns(custom_types.quantity_columns(inputs))
        table = datasets.apply_weight_type(table, design)
        args = {
            "type": "custom",
            "vars": [f".{v}" for v in kind["uses"]],
            "expr": kind["r_expr"],
            "interval": kind["interval"],
            "weights": design.get("weights"),
            "strata": design.get("strata") or None,
            "cluster": design.get("cluster"),
            "level": 0.95,
            "y_code": custom_types.r_lines({k: inputs[k] for k in kind["uses"] if k in inputs}, self._r_quote),
        }
        return table, args

    @staticmethod
    def _scale(res: dict[str, Any], k: float) -> dict[str, Any]:
        """Multiply a result by k (ratio per 100 or per 1,000)."""
        if k == 1:
            return res
        out = dict(res)
        for f in ("estimate", "ci_low", "ci_high", "se", "difference"):
            if isinstance(out.get(f), (int, float)):
                out[f] = out[f] * k
        for f in ("a", "b"):
            if isinstance(out.get(f), dict):
                out[f] = Service._scale(out[f], k)
        if isinstance(out.get("by"), list):
            out["by"] = [Service._scale(g, k) for g in out["by"]]
        return out

    def _cache_key(self, *parts: Any) -> str:
        return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()

    def estimate(self, ind: dict[str, Any], ds: dict[str, Any], by: bool = True) -> dict[str, Any] | None:
        if not indicators.ready(ind):
            return None
        try:
            prepared = self._prepare(ind, ds, by)
        except RpcError as exc:  # a merged dataset whose sources no longer join
            return {"error_key": "dataset_error", "detail": str(exc), "dataset_id": ds["id"]}
        if prepared is None:
            return {"error_key": "column_missing", "dataset_id": ds["id"]}
        table, args = prepared
        sig = self.cleaned(ds["id"])[0]
        key = self._cache_key("estimate", sig, args, ds["design"], table.columns)
        if key not in self._results:
            path = self.bridge.write_table(table, f"t_{key[:16]}")
            try:
                self._results[key] = self.bridge.call("estimate", {"path": path, **args})
            except RpcError as exc:
                return {"error_key": "r_error", "detail": str(exc), "dataset_id": ds["id"]}
        return {**self._scale(self._results[key], ind.get("multiplier") or 1.0), "dataset_id": ds["id"]}

    def _compare_custom(self, ind: dict[str, Any], a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any] | None:
        """Difference of two estimates of a type defined by the user, tested with their standard errors.

        The two collections are independent samples, so the standard error of the difference is the square
        root of the sum of the squared standard errors, and the test is a z test.
        """
        ra, rb = self.estimate(ind, a, by=False), self.estimate(ind, b, by=False)
        if ra is None or rb is None:
            return None
        for r in (ra, rb):
            if r.get("error_key"):
                return {"error_key": r["error_key"], "detail": r.get("detail")}
        ea, eb = ra.get("estimate"), rb.get("estimate")
        if ea is None or eb is None:
            return {"error_key": "no_estimate"}
        level = 0.95
        out: dict[str, Any] = {
            "a": ra,
            "b": rb,
            "a_id": a["id"],
            "b_id": b["id"],
            "difference": eb - ea,
            "level": level,
            "effect_size": None,
            "effect_key": "none",
            "ci_low": None,
            "ci_high": None,
            "se": None,
            "statistic": None,
            "p_value": None,
            "test_key": "descriptive",
        }
        sea, seb = ra.get("se"), rb.get("se")
        if sea is not None and seb is not None and (sea or seb):
            se = math.sqrt(sea**2 + seb**2)
            z = (eb - ea) / se
            out.update(
                {
                    "se": se,
                    "statistic": z,
                    "p_value": math.erfc(abs(z) / math.sqrt(2)),
                    "ci_low": (eb - ea) - 1.959964 * se,
                    "ci_high": (eb - ea) + 1.959964 * se,
                    "test_key": "z_custom",
                }
            )
        return out

    def compare(self, ind: dict[str, Any], a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any] | None:
        if ind["unit"] == "custom":
            try:
                return self._compare_custom(ind, a, b)
            except RpcError as exc:
                return {"error_key": "dataset_error", "detail": str(exc)}
        pa_, pb_ = self._prepare(ind, a, False), self._prepare(ind, b, False)
        if pa_ is None or pb_ is None:
            return None
        (ta, args), (tb, _) = pa_, pb_
        if a["design"] != b["design"]:
            # Both rounds must be analysed with the same kind of design; keep the common part.
            for f in ("weights", "cluster", "strata"):
                if a["design"].get(f) != b["design"].get(f):
                    args[f] = None
        key = self._cache_key("compare", self.cleaned(a["id"])[0], self.cleaned(b["id"])[0], args)
        if key not in self._results:
            pa = self.bridge.write_table(ta, f"a_{key[:16]}")
            pb = self.bridge.write_table(tb, f"b_{key[:16]}")
            try:
                self._results[key] = self.bridge.call("compare", {"path_a": pa, "path_b": pb, **args})
            except RpcError as exc:
                return {"error_key": "r_error", "detail": str(exc)}
        out = {**self._scale(self._results[key], ind.get("multiplier") or 1.0), "a_id": a["id"], "b_id": b["id"]}
        if ind["unit"] == "count":
            wa, wb = self.mean_weight(a), self.mean_weight(b)
            # A weighted count is a number in the population only if both surveys use
            # expansion weights on the same scale; normalised weights (mean near 1) are not.
            if wa and wb and max(wa, wb) / min(wa, wb) > 10:
                out["warning"] = "weights_scale"
                out["mean_weights"] = [wa, wb]
        return out

    def mean_weight(self, ds: dict[str, Any]) -> float | None:
        col = (ds.get("design") or {}).get("weights")
        if not col:
            return None
        df = self.cleaned(ds["id"])[1]
        if col not in df.columns:
            return None
        w = df[col].cast(pl.Float64, strict=False).drop_nulls()
        return float(w.mean()) if w.len() and w.mean() and w.mean() > 0 else None  # type: ignore[operator]

    def indicator_analysis(self, indicator_id: Any) -> dict[str, Any]:
        ind = self.project.record("indicator", indicator_id)
        if ind.get("source_type") in indicators.ENTRY_SOURCES:
            return {
                "indicator": ind,
                "rounds": [],
                "comparison": None,
                **reception.compat(reception.View(self.project), ind),
            }
        rounds = []
        for ds in self._ordered_datasets():
            est = self.estimate(ind, ds)
            if est is not None:
                rounds.append({"dataset_id": ds["id"], "round": ds["round"], "name": ds["name"], "result": est})
        usable = [r for r in rounds if "error_key" not in r["result"]]
        comparison = None
        base = next((r for r in usable if r["round"] == "baseline"), None)
        later = [r for r in usable if r["round"] != "baseline"]
        if base and later:
            a = self.dataset_spec(base["dataset_id"])
            b = self.dataset_spec(later[-1]["dataset_id"])
            comparison = self.compare(ind, a, b)
        return {"indicator": ind, "rounds": rounds, "comparison": comparison, **self._summary(ind, usable)}

    def compare_rounds(self, params: dict[str, Any]) -> dict[str, Any]:
        """Every indicator computed from imported data, compared between two collections of the project.

        The first dataset is the earlier one (for example the baseline); the difference is second minus first.
        An indicator that cannot be computed in one of them is listed with the reason, not dropped.
        """
        a, b = self.dataset_spec(params.get("a")), self.dataset_spec(params.get("b"))
        if a["id"] == b["id"]:
            raise _err("Choose two different datasets", "compare_same_dataset")
        nodes = {n["id"]: n for n in self.project.framework()}
        items = []
        for ind in self.project.records("indicator"):
            if ind.get("source_type") in indicators.ENTRY_SOURCES:
                continue
            node = nodes.get(ind.get("node_id")) or {}
            item: dict[str, Any] = {
                "indicator_id": ind["id"],
                "name": ind["name"],
                "unit": ind["unit"],
                "direction": ind.get("direction", "increase"),
                "code": node.get("code"),
                "comparison": None,
                "error_key": None,
            }
            if not indicators.ready(ind):
                item["error_key"] = "indicator_incomplete"
            else:
                try:
                    comp = self.compare(ind, a, b)
                except RpcError as exc:  # a merged dataset whose sources no longer join
                    comp = {"error_key": "dataset_error", "detail": str(exc)}
                if comp is None:
                    item["error_key"] = "column_missing"
                elif comp.get("error_key"):
                    item["error_key"] = comp["error_key"]
                else:
                    item["comparison"] = comp
            items.append(item)
        brief = lambda d: {"id": d["id"], "name": d["name"], "round": d["round"], "rows": d.get("rows")}  # noqa: E731
        return {"a": brief(a), "b": brief(b), "items": items}

    def survey_track(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        """Rows of the tracking table for indicators computed from survey data: each
        estimate counts for the reporting period its collection is placed in."""
        from . import monitoring

        view = reception.View(self.project)
        periods = view.periods
        if not periods:
            return []
        day = params.get("today") or reception.today()
        upto = monitoring.selected_period(periods, params.get("period"), day)
        period_of = {d["id"]: d.get("period") or "" for d in self.project.records("dataset")}
        rows = []
        for ind in self.ordered_indicators():
            if ind.get("source_type") in indicators.ENTRY_SOURCES:
                continue
            an = self.indicator_analysis(ind["id"])
            usable = [r for r in an["rounds"] if "error_key" not in r["result"]]
            by_period: dict[str, dict[str, Any]] = {}
            for r in usable:
                code = period_of.get(r["dataset_id"])
                if code:
                    by_period[code] = r
            targets = view.targets.get(ind["id"], {})
            base = an.get("baseline")
            series = []
            last = None
            for i, p in enumerate(periods):
                r = by_period.get(p["code"])
                if r is not None:
                    last = r
                spec = {**ind, "baseline_manual": base, "aggregation": "last"}
                t_now, interp = monitoring.target_to_date(
                    spec, periods, i, targets, view.profile.get("start"), view.profile.get("end")
                )
                value = last["result"]["estimate"] if last else None
                series.append(
                    {
                        "period": p["code"],
                        "value": r["result"]["estimate"] if r else None,
                        "numerator": None,
                        "denominator": None,
                        "reason": None,
                        "provisional": False,
                        "target": targets.get(p["code"]),
                        "to_date": value,
                        "target_to_date": t_now,
                        "interpolated": interp,
                        "rate_to_date": monitoring.rate(spec, value, t_now),
                        "status": monitoring.status(spec, value, t_now, p["end"] < day),
                        "trend": None,
                        "ci": [r["result"].get("ci_low"), r["result"].get("ci_high")] if r else None,
                        "round": r["round"] if r else None,
                    }
                )
            sel = series[upto]
            rows.append(
                {
                    "indicator_id": ind["id"],
                    "kind": "survey",
                    "mode": "last",
                    "baseline": base,
                    "target": ind.get("target"),
                    "period": sel["period"],
                    "value_period": sel["value"],
                    "target_period": sel["target"],
                    "rate_period": None,
                    "to_date": sel["to_date"],
                    "target_to_date": sel["target_to_date"],
                    "interpolated": sel["interpolated"],
                    "rate_to_date": sel["rate_to_date"],
                    "status": sel["status"],
                    "trend": None,
                    "provisional": False,
                    "reason": "survey_undated" if usable and not by_period else None,
                    "series": series,
                }
            )
        return rows

    def _summary(self, ind: dict[str, Any], usable: list[dict[str, Any]]) -> dict[str, Any]:
        base = next((r for r in usable if r["round"] == "baseline"), None)
        later = [r for r in usable if r["round"] != "baseline"]
        baseline = base["result"]["estimate"] if base else ind.get("baseline_manual")
        current = later[-1]["result"]["estimate"] if later else None
        rate = indicators.achievement(baseline, current, ind.get("target"))
        return {
            "baseline": baseline,
            "baseline_source": "data" if base else ("manual" if baseline is not None else None),
            "current": current,
            "current_round": later[-1]["round"] if later else None,
            "target": ind.get("target"),
            "achievement": rate,
            "status": indicators.status(rate, current, ind.get("target"), ind.get("direction", "increase")),
        }

    def labeller(self, lang: str) -> Any:
        """label(column, code=None): readable label from the datasets, else the code."""
        sets = self.project.records("dataset")

        def label(column: str, code: str | None = None) -> str:
            for ds in sets:
                labels = ds.get("labels") or {}
                found = (
                    xlsform.pick(labels.get("values", {}).get(column, {}).get(code), lang)
                    if code is not None
                    else xlsform.pick(labels.get("columns", {}).get(column), lang)
                )
                if found:
                    return found
            return code if code is not None else column

        return label

    def test_conclusion(self, spec: dict[str, Any], res: dict[str, Any]) -> dict[str, list[str]]:
        from .report import Fmt

        return {lang: stattests.conclusion(spec, res, lang, Fmt(lang), self.labeller(lang)) for lang in ("fr", "en")}

    def overview(self) -> dict[str, Any]:
        rows = []
        ordered = self._ordered_datasets()
        view = reception.View(self.project)
        for ind in self.ordered_indicators():
            if ind.get("source_type") in indicators.ENTRY_SOURCES:
                an = reception.compat(view, ind)
                keys = ("baseline", "baseline_source", "current", "current_round", "target", "achievement", "status")
                rows.append({"indicator_id": ind["id"], "node_id": ind["node_id"], **{k: an[k] for k in keys}})
                continue
            usable = []
            for ds in ordered:
                est = self.estimate(ind, ds, by=False)
                if est is not None and "error_key" not in est:
                    usable.append({"dataset_id": ds["id"], "round": ds["round"], "result": est})
            rows.append({"indicator_id": ind["id"], "node_id": ind["node_id"], **self._summary(ind, usable)})
        return {"rows": rows}


def register(server: Server, workspace: Workspace, bridge: RBridge) -> Service:
    svc = Service(workspace, bridge)

    def opened(project: Project) -> dict[str, Any]:
        workspace.set(project)
        svc.reset_caches()
        return svc.snapshot()

    @server.method("project.create")
    def create(params: dict[str, Any]) -> dict[str, Any]:
        path = _text(params, "path", max_len=4000)
        name = _text(params, "name", max_len=200)
        model = frameworks.validate(params["model"]) if params.get("model") else None
        opened(Project.create(path, name, model))
        if isinstance(params.get("profile"), dict):
            project_setup.apply_profile(svc.project, params["profile"])
            if svc.project.records("period") == [] and params["profile"].get("start") and params["profile"].get("end"):
                project_setup.generate_periods(svc.project)
        for key in params.get("disaggregations") or []:
            svc.project.insert_record(
                "disaggregation", places.validate_disaggregation({"preset": key}, svc.project.records("disaggregation"))
            )
        if params.get("example") is True:
            from .example import fill_example

            fill_example(svc, params.get("lang", "fr") if params.get("lang") in ("fr", "en") else "fr")
        return svc.snapshot()

    @server.method("project.open")
    def open_(params: dict[str, Any]) -> dict[str, Any]:
        password = params.get("password") if isinstance(params.get("password"), str) else None
        return opened(Project.open(_text(params, "path", max_len=4000), password))

    @server.method("project.backups")
    def backups_list(params: dict[str, Any]) -> dict[str, Any]:
        from . import backups

        return {"backups": backups.listing(Path(_text(params, "path", max_len=4000)))}

    @server.method("project.restore")
    def backups_restore(params: dict[str, Any]) -> dict[str, Any]:
        from . import backups

        path = Path(_text(params, "path", max_len=4000))
        current = workspace.project
        if current is not None and current.path.resolve() == path.resolve():
            workspace.close()
            svc.reset_caches()
        backups.restore(path, params.get("backup"))
        return opened(Project.open(path))

    @server.method("tool.sample_size")
    def sample_size(params: dict[str, Any]) -> dict[str, Any]:
        """Survey sample size, computed by R. Needs no open project."""
        goals = ("estimate_prop", "estimate_mean", "compare_prop", "compare_mean")
        goal = params.get("goal")
        if goal not in goals:
            raise _err(f"goal must be one of {goals}", "invalid_params")

        def num(name: str, low: float | None = None, high: float | None = None, default: Any = None) -> Any:
            v = params.get(name, default)
            if v is None or v == "":
                return default
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
                raise _err(f"{name} must be a number", "sample_invalid")
            if (low is not None and v <= low) or (high is not None and v > high):
                raise _err(f"{name} is out of range", "sample_invalid")
            return float(v)

        args: dict[str, Any] = {
            "goal": goal,
            "conf": num("conf", 0.5, 0.999, 0.95),
            "power": num("power", 0.5, 0.999, 0.8),
            "deff": max(1.0, num("deff", 0, 20, 1.0)),
            "domains": int(num("domains", 0, 1000, 1)),
            "response": num("response", 0, 1, 1.0),
        }
        if goal in ("estimate_prop", "compare_prop"):
            args["p"] = num("p", 0, 0.999)
            if args["p"] is None:
                raise _err("p is required", "sample_invalid")
        if goal == "compare_prop":
            args["p2"] = num("p2", 0, 0.999)
            if args["p2"] is None or args["p2"] == args["p"]:
                raise _err("p2 is required and differs from p", "sample_invalid")
        if goal in ("estimate_mean", "compare_mean"):
            args["sd"] = num("sd", 0)
            if args["sd"] is None:
                raise _err("sd is required", "sample_invalid")
        if goal.startswith("estimate"):
            args["margin"] = num("margin", 0, None if goal == "estimate_mean" else 0.5)
            if args["margin"] is None:
                raise _err("margin is required", "sample_invalid")
            population = num("population", 0)
            if population is not None:
                args["population"] = population
        if goal == "compare_mean":
            args["delta"] = num("delta", 0)
            if args["delta"] is None:
                raise _err("delta is required", "sample_invalid")
        return bridge.call("sample_size", args)

    @server.method("project.close")
    def close(_: dict[str, Any]) -> dict[str, Any]:
        workspace.close()
        svc.reset_caches()
        return {"ok": True}

    @server.method("project.get")
    def get(_: dict[str, Any]) -> dict[str, Any]:
        return svc.snapshot()

    @server.method("project.rename")
    def rename(params: dict[str, Any]) -> dict[str, Any]:
        svc.project.rename(_text(params, "name", max_len=200))
        return svc.snapshot()

    # Framework
    @server.method("framework.add")
    def fw_add(params: dict[str, Any]) -> dict[str, Any]:
        parent_id = params.get("parent_id")
        if parent_id is not None and not isinstance(parent_id, str):
            raise _err("parent_id must be a string or null", "invalid_params")
        created = svc.project.add_node(
            parent_id,
            _text(params, "title"),
            _text(params, "description", required=False),
            _text(params, "assumptions", required=False),
        )
        return {**svc.snapshot(), "created": created["id"]}

    @server.method("framework.update")
    def fw_update(params: dict[str, Any]) -> dict[str, Any]:
        svc.project.update_node(
            params.get("id"),
            _text(params, "title"),
            _text(params, "description", required=False),
            _text(params, "assumptions", required=False) if "assumptions" in params else None,
        )
        return svc.snapshot()

    @server.method("framework.models")
    def fw_models(_: dict[str, Any]) -> dict[str, Any]:
        """The models offered when creating a project (no project needed)."""
        return {"models": [{"id": k, "levels": v} for k, v in frameworks.MODELS.items()], "default": frameworks.DEFAULT}

    @server.method("framework.set_model")
    def fw_set_model(params: dict[str, Any]) -> dict[str, Any]:
        """Change the framework model. Refused if existing nodes or indicators would not fit."""
        model = frameworks.validate(params.get("model"))
        p = svc.project
        depth = len(model["levels"])
        nodes = p.framework()
        too_deep = [n for n in nodes if frameworks.level_index(n["level"]) >= depth]
        if too_deep:
            raise _err(
                f"{len(too_deep)} elements of the framework are below the last level of this model",
                "framework_model_too_shallow",
            )
        with_ind = {i["node_id"] for i in p.records("indicator")}
        blocked = [
            n
            for n in nodes
            if n["id"] in with_ind and not model["levels"][frameworks.level_index(n["level"])]["indicators"]
        ]
        if blocked:
            raise _err(
                f"Indicators are attached to {len(blocked)} elements of a level without indicators in this model",
                "framework_model_indicators",
            )
        p.set_meta("framework_model", json.dumps(model, ensure_ascii=False))
        return svc.snapshot()

    @server.method("framework.delete")
    def fw_delete(params: dict[str, Any]) -> dict[str, Any]:
        removed = svc.project.delete_node(params.get("id"))
        svc._results.clear()
        return {**svc.snapshot(), "removed": removed}

    @server.method("framework.move")
    def fw_move(params: dict[str, Any]) -> dict[str, Any]:
        svc.project.move_node(params.get("id"), params.get("direction"))
        return svc.snapshot()

    # Indicators
    @server.method("indicator.save")
    def ind_save(params: dict[str, Any]) -> dict[str, Any]:
        return svc.save_indicator(params)

    @server.method("indicator.delete")
    def ind_delete(params: dict[str, Any]) -> dict[str, Any]:
        svc.project.delete_record("indicator", params.get("id"))
        return svc.snapshot()

    @server.method("indicator.move")
    def ind_move(params: dict[str, Any]) -> dict[str, Any]:
        svc.project.move_record("indicator", params.get("id"), params.get("direction"))
        return svc.snapshot()

    # Datasets
    @server.method("dataset.inspect")
    def ds_inspect(params: dict[str, Any]) -> dict[str, Any]:
        sheet = params.get("sheet")
        return datasets.inspect(Path(_text(params, "path", max_len=4000)), sheet if isinstance(sheet, str) else None)

    @server.method("dataset.import")
    def ds_import(params: dict[str, Any]) -> dict[str, Any]:
        return svc.import_dataset(params)

    @server.method("dataset.update")
    def ds_update(params: dict[str, Any]) -> dict[str, Any]:
        return svc.update_dataset(params)

    @server.method("dataset.attach_form")
    def ds_attach_form(params: dict[str, Any]) -> dict[str, Any]:
        return svc.attach_form(params)

    @server.method("dataset.set_labels")
    def ds_set_labels(params: dict[str, Any]) -> dict[str, Any]:
        return svc.set_labels(params)

    @server.method("dataset.export")
    def ds_export(params: dict[str, Any]) -> dict[str, Any]:
        return svc.export_dataset(params)

    @server.method("cleaning.export_r")
    def cl_export_r(params: dict[str, Any]) -> dict[str, Any]:
        return svc.export_r(params)

    @server.method("dataset.stack")
    def ds_stack(params: dict[str, Any]) -> dict[str, Any]:
        return svc.stack_datasets(params)

    @server.method("dataset.merge")
    def ds_merge(params: dict[str, Any]) -> dict[str, Any]:
        return svc.merge_datasets(params)

    @server.method("dataset.quality")
    def ds_quality(params: dict[str, Any]) -> dict[str, Any]:
        spec = svc.dataset_spec(params.get("id"))
        return quality.diagnose(svc.cleaned(spec["id"])[1], spec)

    @server.method("dataset.delete")
    def ds_delete(params: dict[str, Any]) -> dict[str, Any]:
        return svc.delete_dataset(params.get("id"))

    @server.method("dataset.preview")
    def ds_preview(params: dict[str, Any]) -> dict[str, Any]:
        return svc.preview(params)

    @server.method("dataset.rows")
    def ds_rows(params: dict[str, Any]) -> dict[str, Any]:
        return svc.rows(params)

    @server.method("cleaning.edit_cells")
    def cl_edit_cells(params: dict[str, Any]) -> dict[str, Any]:
        return svc.edit_cells(params)

    @server.method("formula.preview")
    def fo_preview(params: dict[str, Any]) -> dict[str, Any]:
        return svc.formula_preview(params)

    @server.method("formula.functions")
    def fo_functions(params: dict[str, Any]) -> dict[str, Any]:
        return {
            "functions": [
                {
                    "name": name,
                    "fr": formula.display_name(aliases, "fr"),
                    "en": formula.display_name(aliases, "en"),
                    "min": lo,
                    "max": hi,
                }
                for name, (aliases, lo, hi) in formula.FUNCTIONS.items()
            ]
        }

    @server.method("report.set_content")
    def rp_set_content(params: dict[str, Any]) -> dict[str, Any]:
        report_content.save(svc.project, params.get("content"))
        return svc.snapshot()

    @server.method("analysis.save")
    def an_save(params: dict[str, Any]) -> dict[str, Any]:
        return svc.save_analysis(params)

    @server.method("analysis.run")
    def an_run(params: dict[str, Any]) -> dict[str, Any]:
        return svc.run_analysis(params)

    @server.method("analysis.delete")
    def an_delete(params: dict[str, Any]) -> dict[str, Any]:
        svc.project.delete_record("analysis", params.get("id"))
        return svc.snapshot()

    @server.method("analysis.move")
    def an_move(params: dict[str, Any]) -> dict[str, Any]:
        svc.project.move_record("analysis", params.get("id"), params.get("direction"))
        return svc.snapshot()

    @server.method("scripts.trust")
    def sc_trust(params: dict[str, Any]) -> dict[str, Any]:
        return svc.trust_scripts(params)

    @server.method("dataset.column_values")
    def ds_values(params: dict[str, Any]) -> dict[str, Any]:
        return svc.column_values(params)

    # Cleaning
    @server.method("cleaning.add")
    def cl_add(params: dict[str, Any]) -> dict[str, Any]:
        return svc.add_rule(params)

    @server.method("cleaning.update")
    def cl_update(params: dict[str, Any]) -> dict[str, Any]:
        return svc.update_rule(params)

    @server.method("cleaning.delete")
    def cl_delete(params: dict[str, Any]) -> dict[str, Any]:
        svc.project.delete_record("cleaning_rule", params.get("id"))
        svc._results.clear()
        return svc.snapshot()

    @server.method("cleaning.move")
    def cl_move(params: dict[str, Any]) -> dict[str, Any]:
        svc.project.move_record("cleaning_rule", params.get("id"), params.get("direction"))
        svc._results.clear()
        return svc.snapshot()

    # Analysis
    @server.method("analysis.indicator")
    def an_indicator(params: dict[str, Any]) -> dict[str, Any]:
        return svc.indicator_analysis(params.get("id"))

    @server.method("analysis.compare_rounds")
    def an_compare_rounds(params: dict[str, Any]) -> dict[str, Any]:
        return svc.compare_rounds(params)

    @server.method("test.run")
    def test_run(params: dict[str, Any]) -> dict[str, Any]:
        """Run a test without saving it; the conclusion comes in both languages."""
        spec = stattests.validate(params.get("test") or {})
        res = stattests.run(svc, spec)
        return {"result": res, "conclusion": svc.test_conclusion(spec, res)}

    @server.method("test.save")
    def test_save(params: dict[str, Any]) -> dict[str, Any]:
        spec = stattests.validate(params.get("test") or {})
        if params.get("id"):
            svc.project.update_record("saved_test", params["id"], spec)
            saved = params["id"]
        else:
            saved = svc.project.insert_record("saved_test", spec)
        return {**svc.snapshot(), "saved": saved}

    @server.method("test.delete")
    def test_delete(params: dict[str, Any]) -> dict[str, Any]:
        svc.project.delete_record("saved_test", params.get("id"))
        return svc.snapshot()

    @server.method("analysis.overview")
    def an_overview(_: dict[str, Any]) -> dict[str, Any]:
        return svc.overview()

    # Report
    @server.method("report.generate")
    def rep_generate(params: dict[str, Any]) -> dict[str, Any]:
        from .report import generate

        lang = params.get("lang", "fr")
        if lang not in ("fr", "en"):
            raise RpcError("lang must be fr or en", INVALID_PARAMS, data={"key": "invalid_params"})
        meta = svc.project.meta()
        template = base64.b64decode(meta["report_template"]) if meta.get("report_template") else None
        return generate(svc, Path(_text(params, "path", max_len=4000)), lang, template)

    @server.method("report.plan")
    def rep_plan(params: dict[str, Any]) -> dict[str, Any]:
        from .plan import generate as plan

        lang = params.get("lang", "fr")
        if lang not in ("fr", "en"):
            raise RpcError("lang must be fr or en", INVALID_PARAMS, data={"key": "invalid_params"})
        return plan(svc, Path(_text(params, "path", max_len=4000)), lang)

    @server.method("report.checks")
    def rep_checks(_: dict[str, Any]) -> dict[str, Any]:
        from .checks import run as checks

        return checks(svc)

    @server.method("report.share")
    def rep_share(params: dict[str, Any]) -> dict[str, Any]:
        from .share import generate as share

        lang = params.get("lang", "fr")
        if lang not in ("fr", "en"):
            raise RpcError("lang must be fr or en", INVALID_PARAMS, data={"key": "invalid_params"})
        return share(svc, Path(_text(params, "path", max_len=4000)), lang)

    @server.method("report.set_template")
    def rep_set_template(params: dict[str, Any]) -> dict[str, Any]:
        """Keep the organisation's Word template inside the project, so the report is reproducible."""
        path = Path(_text(params, "path", max_len=4000))
        if path.suffix.lower() not in (".docx", ".dotx"):
            raise _err("The template must be a Word .docx file", "template_type")
        data = path.read_bytes()
        if len(data) > 20 * 1024 * 1024:
            raise _err("The template is larger than 20 MB", "template_too_large")
        try:
            import io

            from docx import Document

            doc = Document(io.BytesIO(data))
        except Exception:  # noqa: BLE001
            raise _err("This file cannot be opened as a Word document", "template_invalid") from None
        has_anchor = any(k in p.text for p in doc.paragraphs for k in ("{{contenu}}", "{{content}}"))
        svc.project.set_meta("report_template", base64.b64encode(data).decode("ascii"))
        svc.project.set_meta("report_template_name", path.name)
        return {**svc.snapshot(), "has_anchor": has_anchor}

    @server.method("report.clear_template")
    def rep_clear_template(_: dict[str, Any]) -> dict[str, Any]:
        svc.project.set_meta("report_template", None)
        svc.project.set_meta("report_template_name", None)
        return svc.snapshot()

    project_setup.register_setup(server, svc)
    reception_rpc.register_reception(server, svc)
    reception_rpc.register_agenda(server, svc)
    reception_rpc.register_canevas(server, svc)
    connectors_rpc.register_connectors(server, svc)
    registers_rpc.register_registers(server, svc)
    team_rpc.register_team(server, svc)
    return svc
