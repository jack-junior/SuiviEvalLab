# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 GAYI Komi Selassi and SANOUSSI Moudjibou

"""Data import: Excel (including Kobo exports) and CSV files.

The imported table is stored unchanged in the project as Parquet. Every value is
kept as text at import, exactly as in the file; column types are inferred for
display and analysis, and cleaning works on a copy (see cleaning.py).
"""

from __future__ import annotations

import io
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import polars as pl

from . import xlsform
from .rpc import INVALID_PARAMS, RpcError

ROUNDS = ("baseline", "midline", "endline", "monitoring")
# Text read as a missing value. "NA" and empty cells are what Kobo and R write.
DEFAULT_NA = ["", "NA", "N/A", "n/a", "NaN", "null", "NULL"]
MAX_ROWS = 2_000_000
SAMPLE_ROWS = 20


def _err(message: str, key: str) -> RpcError:
    return RpcError(message, INVALID_PARAMS, data={"key": key})


STAT_FORMATS = (".sav", ".zsav", ".dta")


def _code_text(series: pl.Series) -> pl.Series:
    """Numbers as SPSS and Stata store codes (1.0) written as people type them (1)."""
    if series.dtype.is_float():
        as_int = series.cast(pl.Int64, strict=False)
        whole = series.is_not_null() & (series == as_int.cast(pl.Float64))
        text = pl.select(
            pl.when(whole).then(as_int.cast(pl.Utf8)).otherwise(series.cast(pl.Utf8)).alias(series.name)
        ).to_series()
        return text
    return series.cast(pl.Utf8)


def read_stat(path: Path, n_rows: int | None = None) -> tuple[pl.DataFrame, dict[str, Any]]:
    """SPSS (.sav, .zsav) or Stata (.dta) file, every value as text, with its labels."""
    import pyreadstat

    reader = pyreadstat.read_dta if path.suffix.lower() == ".dta" else pyreadstat.read_sav
    try:
        df, meta = reader(
            str(path),
            output_format="polars",
            apply_value_formats=False,
            row_limit=n_rows or 0,
            disable_datetime_conversion=True,
        )
    except Exception as exc:  # noqa: BLE001
        raise _err(f"Cannot read {path.name}: {exc}", "file_unreadable") from None
    df = pl.DataFrame([_code_text(df[c]) for c in df.columns])
    columns = {c: {"default": str(lbl)} for c, lbl in (meta.column_names_to_labels or {}).items() if lbl}
    values: dict[str, dict[str, dict[str, str]]] = {}
    for col, mapping in (meta.variable_value_labels or {}).items():
        out = {}
        for code, lbl in mapping.items():
            key = str(int(code)) if isinstance(code, float) and code.is_integer() else str(code)
            out[key] = {"default": str(lbl)}
        if out:
            values[col] = out
    return df, {"columns": columns, "values": values}


def _read(path: Path, sheet: str | None, n_rows: int | None = None) -> pl.DataFrame:
    """Read one sheet (or the CSV, SPSS or Stata file) with every column as text."""
    suffix = path.suffix.lower()
    if suffix in STAT_FORMATS:
        return read_stat(path, n_rows)[0]
    try:
        if suffix == ".csv":
            # Kobo and Excel CSV files may use ";" as separator: sniff the first line.
            with path.open("r", encoding="utf-8-sig", errors="replace") as fh:
                first = fh.readline()
            sep = ";" if first.count(";") > first.count(",") else ","
            return pl.read_csv(
                path,
                separator=sep,
                infer_schema=False,
                n_rows=n_rows,
                encoding="utf8-lossy",
                truncate_ragged_lines=True,
            )
        if suffix in (".xlsx", ".xlsm", ".xls"):
            opts: dict[str, Any] = {"n_rows": n_rows} if n_rows else {}
            return pl.read_excel(
                path,
                sheet_name=sheet,
                engine="calamine",
                infer_schema_length=0,
                read_options=opts,
            )
    except Exception as exc:  # noqa: BLE001 - any reader failure is a readable error for the user
        raise _err(f"Cannot read {path.name}: {exc}", "file_unreadable") from None
    raise _err(f"Unsupported file type: {suffix}", "file_type")


def sheet_names(path: Path) -> list[str]:
    if path.suffix.lower() == ".csv" or path.suffix.lower() in STAT_FORMATS:
        return [path.stem]
    import fastexcel

    try:
        return list(fastexcel.read_excel(str(path)).sheet_names)
    except Exception as exc:  # noqa: BLE001
        raise _err(f"Cannot read {path.name}: {exc}", "file_unreadable") from None


def _unique_names(columns: list[str]) -> list[str]:
    """Excel headers can be empty or repeated: make them unique and non-empty."""
    seen: dict[str, int] = {}
    out = []
    for i, name in enumerate(columns):
        base = (name or "").strip() or f"column_{i + 1}"
        n = seen.get(base, 0)
        seen[base] = n + 1
        out.append(base if n == 0 else f"{base}_{n + 1}")
    return out


def normalise(df: pl.DataFrame) -> pl.DataFrame:
    df = df.rename(dict(zip(df.columns, _unique_names(df.columns), strict=True)))
    # Everything as text, trimmed; fully empty rows are dropped (Excel leftovers).
    df = df.with_columns(pl.all().cast(pl.Utf8).str.strip_chars())
    return df.filter(~pl.all_horizontal(pl.all().is_null() | (pl.all() == "")))


def describe_columns(df: pl.DataFrame, na_values: list[str]) -> list[dict[str, Any]]:
    """Type, missing count and distinct values of each column."""
    out = []
    n = df.height
    for name in df.columns:
        col = df[name]
        missing_mask = col.is_null() | col.is_in(na_values)
        present = col.filter(~missing_mask)
        numeric = present.cast(pl.Float64, strict=False)
        n_present = present.len()
        n_numeric = n_present - numeric.null_count()
        kind = "number" if n_present > 0 and n_numeric == n_present else "text"
        info: dict[str, Any] = {
            "name": name,
            "type": kind,
            "missing": int(missing_mask.sum()),
            "distinct": int(present.n_unique()),
            "rows": n,
        }
        if kind == "number":
            info["min"] = float(numeric.min())  # type: ignore[arg-type]
            info["max"] = float(numeric.max())  # type: ignore[arg-type]
        out.append(info)
    return out


def guess_design(columns: list[str]) -> dict[str, Any]:
    """Suggest the survey design columns from common Kobo and REACH names."""
    lower = {c.lower(): c for c in columns}

    def first(*names: str) -> str | None:
        for n in names:
            if n in lower:
                return lower[n]
        return None

    return {
        "weights": first("weights", "weight", "poids", "wt", "survey_weight", "hh_weight"),
        "strata": [s for s in [first("strata", "stratum", "strate", "zone")] if s],
        "cluster": first("cluster", "cluster_id", "psu", "village", "grappe", "cluster_location_id"),
    }


# A row identifier may span several columns (village, household, person). The columns are joined with a
# separator that cannot appear in survey text; a row with an empty part has no identifier.
KEY_SEP = "\x1f"
MAX_ID_COLUMNS = 5


def id_columns(spec: dict[str, Any]) -> list[str]:
    """The identifier columns of a dataset, whether saved as a list or as the older single column."""
    cols = spec.get("id_columns")
    if isinstance(cols, list) and cols:
        return [c for c in cols if isinstance(c, str)]
    one = spec.get("id_column")
    return [one] if isinstance(one, str) and one else []


def key_expr(columns: list[str]) -> pl.Expr:
    """One text key from one or several columns; null when any part is missing."""
    parts = [pl.col(c).cast(pl.Utf8).str.strip_chars() for c in columns]
    if len(parts) == 1:
        return parts[0]
    return pl.concat_str(parts, separator=KEY_SEP, ignore_nulls=False)


def readable_key(value: str) -> str:
    return value.replace(KEY_SEP, " | ")


def validate_id_columns(params: dict[str, Any], columns: list[str]) -> list[str]:
    """The identifier columns asked for, in order and without repeats; `id_column` is the older single form."""
    asked = params.get("id_columns")
    if asked is None:
        asked = [params["id_column"]] if params.get("id_column") else []
    if not isinstance(asked, list) or not all(isinstance(c, str) for c in asked):
        raise _err("id_columns must be a list of column names", "column_not_found")
    out: list[str] = []
    for c in asked:
        if c not in columns:
            raise _err(f"Unknown column: {c}", "column_not_found")
        if c not in out:
            out.append(c)
    if len(out) > MAX_ID_COLUMNS:
        raise _err(f"At most {MAX_ID_COLUMNS} identifier columns", "id_columns_too_many")
    return out


def guess_id(columns: list[str]) -> str | None:
    for c in columns:
        if c.lower() in ("_uuid", "x_uuid", "uuid", "hh_id", "id", "_id", "key", "instanceid"):
            return c
    return None


def inspect(path: Path, sheet: str | None = None) -> dict[str, Any]:
    """What the import screen shows before importing: sheets, columns, sample rows."""
    sheets = sheet_names(path)
    if not sheets:
        raise _err(f"{path.name} contains no sheet", "file_empty")
    chosen = sheet if sheet in sheets else _best_sheet(path, sheets)
    single = path.suffix.lower() == ".csv" or path.suffix.lower() in STAT_FORMATS
    df = normalise(_read(path, None if single else chosen, n_rows=200))
    return {
        "file_name": path.name,
        "sheets": sheets,
        "sheet": chosen,
        "columns": df.columns,
        "sample": df.head(SAMPLE_ROWS).rows(),
        "design": guess_design(df.columns),
        "id_column": guess_id(df.columns),
        "id_columns": [c] if (c := guess_id(df.columns)) else [],
        # A Kobo or ODK questionnaire in the same workbook gives readable labels.
        "form": xlsform.find_form(path, sheets),
    }


def _best_sheet(path: Path, sheets: list[str]) -> str:
    """The sheet with the most columns, skipping read-me and questionnaire sheets."""
    if len(sheets) == 1 or path.suffix.lower() == ".csv" or path.suffix.lower() in STAT_FORMATS:
        return sheets[0]
    skip = ("read", "lisez", "questionnaire", "choices", "survey", "coverage", "log", "key", "tool", "deleted")
    best, best_cols = sheets[0], -1
    for s in sheets:
        if any(k in s.lower() for k in skip):
            continue
        try:
            n = len(_read(path, s, n_rows=2).columns)
        except RpcError:
            continue
        if n > best_cols:
            best, best_cols = s, n
    return best


def load(path: Path, sheet: str | None) -> pl.DataFrame:
    single = path.suffix.lower() == ".csv" or path.suffix.lower() in STAT_FORMATS
    df = normalise(_read(path, None if single else sheet))
    if df.height == 0:
        raise _err("The sheet contains no data rows", "file_empty")
    if df.height > MAX_ROWS:
        raise _err(f"More than {MAX_ROWS} rows", "file_too_large")
    return df


def to_parquet(df: pl.DataFrame) -> bytes:
    buf = io.BytesIO()
    df.write_parquet(buf, compression="zstd")
    return buf.getvalue()


def from_parquet(blob: bytes) -> pl.DataFrame:
    return pl.read_parquet(io.BytesIO(blob))


# How the weight column is read: sampling weights (inverse of the chance of being selected, the usual survey
# weight), frequency weights (a row stands for that many identical units) or normalised weights (sampling
# weights rescaled to average about 1, so weighted counts are not numbers of people in the population).
WEIGHT_TYPES = ("sampling", "frequency", "normalised")
MAX_EXPANDED_ROWS = 2_000_000


def validate_design(design: Any, columns: list[str]) -> dict[str, Any]:
    if not isinstance(design, dict):
        design = {}
    weights = design.get("weights") or None
    cluster = design.get("cluster") or None
    strata = [s for s in (design.get("strata") or []) if s]
    for name in [weights, cluster, *strata]:
        if name is not None and name not in columns:
            raise _err(f"Unknown column: {name}", "column_not_found")
    out: dict[str, Any] = {"weights": weights, "strata": strata, "cluster": cluster}
    kind = design.get("weight_type") or "sampling"
    if kind not in WEIGHT_TYPES:
        raise _err(f"weight_type must be one of {WEIGHT_TYPES}", "weight_type_invalid")
    # Only a non-default type is saved, so projects without it read as before.
    if weights and kind != "sampling":
        out["weight_type"] = kind
    return out


def weight_type(design: dict[str, Any]) -> str:
    return (design.get("weight_type") or "sampling") if design.get("weights") else "sampling"


def apply_weight_type(df: pl.DataFrame, design: dict[str, Any]) -> pl.DataFrame:
    """The table the survey calculations run on.

    Frequency weights repeat each row as many times as its weight (rounded) and the weight becomes 1, so
    the number of observations is the number of units. Other types leave the table as it is.
    """
    col = design.get("weights")
    if not col or weight_type(design) != "frequency" or col not in df.columns:
        return df
    counts = df[col].cast(pl.Float64, strict=False).round(0).fill_null(0).clip(lower_bound=0).cast(pl.UInt32)
    total = int(counts.sum() or 0)
    if total > MAX_EXPANDED_ROWS:
        raise _err(
            f"Frequency weights add up to {total} units; at most {MAX_EXPANDED_ROWS} are supported",
            "weights_frequency_too_large",
        )
    work = df.with_columns(counts.alias("__n")).filter(pl.col("__n") > 0)
    out = work.select(pl.all().exclude("__n").repeat_by(pl.col("__n"))).explode(pl.all())
    return out.with_columns(pl.lit(1.0).alias(col))


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def new_spec(name: str, round_: str, path: Path, sheet: str | None, df: pl.DataFrame, params: dict[str, Any]) -> dict:
    if round_ not in ROUNDS:
        raise _err(f"round must be one of {ROUNDS}", "invalid_round")
    na_values = params.get("na_values")
    if not isinstance(na_values, list) or not all(isinstance(v, str) for v in na_values):
        na_values = DEFAULT_NA
    ids = validate_id_columns(params, df.columns)
    if not ids and "id_column" not in params and "id_columns" not in params:
        guessed = guess_id(df.columns)
        ids = [guessed] if guessed else []
    return {
        "name": name,
        "round": round_,
        "source_name": path.name,
        "sheet": sheet if path.suffix.lower() not in (".csv", *STAT_FORMATS) else None,
        "imported_at": now(),
        "rows": df.height,
        "na_values": na_values,
        # `id_column` stays for older readers: the first identifier column.
        "id_column": ids[0] if ids else None,
        "id_columns": ids,
        "design": validate_design(params.get("design") or guess_design(df.columns), df.columns),
        "attribution": str(params.get("attribution") or "")[:500],
        # SPSS and Stata files carry their own variable and value labels.
        "labels": read_stat(path, 1)[1] if path.suffix.lower() in STAT_FORMATS else {"columns": {}, "values": {}},
        "columns": describe_columns(df, na_values),
    }
