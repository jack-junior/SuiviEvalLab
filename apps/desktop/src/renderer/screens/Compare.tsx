// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 GAYI Komi Selassi and SANOUSSI Moudjibou

// Two collections of the project side by side (baseline and midline, for example):
// every indicator computed from imported data, with the difference, its interval and a test.

import { useEffect, useState } from "react";
import { Dataset, RoundComparison, RoundComparisonItem } from "../api";
import { useI18n } from "../i18n";
import { useProject } from "../state";
import { Empty, Notice, useValueFormat } from "../ui";

const ORDER = ["baseline", "midline", "monitoring", "endline"];
const ordered = (list: Dataset[]) =>
  [...list].sort(
    (x, y) => ORDER.indexOf(x.round) - ORDER.indexOf(y.round) || x.imported_at.localeCompare(y.imported_at),
  );

type Reading = "better" | "worse" | "none" | "descriptive";

function reading(item: RoundComparisonItem): Reading {
  const c = item.comparison;
  if (!c) return "none";
  if (c.p_value === null) return "descriptive";
  if (c.p_value >= 0.05 || c.difference === 0) return "none";
  const up = c.difference > 0;
  return up === (item.direction === "increase") ? "better" : "worse";
}

export function Compare() {
  const { t, number } = useI18n();
  const { snap, go, run, error } = useProject();
  const format = useValueFormat();
  const datasets = ordered((snap?.datasets ?? []).filter((d) => !d.error));
  const [aId, setAId] = useState(datasets[0]?.id ?? "");
  const [bId, setBId] = useState(datasets[datasets.length - 1]?.id ?? "");
  const [answer, setAnswer] = useState<{ key: string; data: RoundComparison | null } | null>(null);
  const key = `${aId}|${bId}|${snap?.project.updated_at}`;
  const valid = datasets.some((d) => d.id === aId) && datasets.some((d) => d.id === bId) && aId !== bId;

  useEffect(() => {
    if (!valid) return;
    let alive = true;
    run<RoundComparison>("analysis.compare_rounds", { a: aId, b: bId }, "analysis").then((r) => {
      if (alive) setAnswer({ key, data: r });
    });
    return () => {
      alive = false;
    };
  }, [aId, bId, key, valid, run]);

  if (!snap) return null;
  if (datasets.length < 2)
    return (
      <div className="inner wide">
        <h1>{t("nav.compare")}</h1>
        <Empty
          icon="scale"
          title={t("compare.needTwo")}
          text={t("compare.needTwoText")}
          action={
            <button className="btn primary" onClick={() => go("data")}>
              {t("nav.data")}
            </button>
          }
        />
      </div>
    );

  const loading = valid && answer?.key !== key;
  const data = valid && answer?.key === key ? answer.data : null;
  const label = (d: Dataset) => `${d.name} (${t(`rounds.${d.round}`)})`;
  const diffText = (item: RoundComparisonItem) => {
    const c = item.comparison;
    if (!c) return "";
    const sign = c.difference > 0 ? "+" : "";
    return item.unit === "percent"
      ? `${sign}${number(c.difference * 100, 1)} ${t("analysis.points")}`
      : `${sign}${number(c.difference, item.unit === "count" ? 0 : 2)}`;
  };
  const ciText = (item: RoundComparisonItem) => {
    const c = item.comparison;
    if (!c || c.ci_low === null || c.ci_high === null) return t("common.none");
    const k = item.unit === "percent" ? 100 : 1;
    const d = item.unit === "count" ? 0 : 1;
    return `${number(c.ci_low * k, d)} ; ${number(c.ci_high * k, d)}`;
  };
  const pText = (p: number | null) => (p === null ? t("common.none") : p < 0.001 ? t("analysis.pSmall") : number(p, 3));

  return (
    <div className="inner wide">
      <h1>{t("nav.compare")}</h1>
      <p className="lead">{t("compare.lead")}</p>
      {error && <Notice kind="error">{error}</Notice>}
      <div className="row-fields">
        <label className="field">
          <span className="label">{t("compare.from")}</span>
          <select className="input" value={aId} onChange={(e) => setAId(e.target.value)} data-testid="compare-a">
            {datasets.map((d) => (
              <option key={d.id} value={d.id}>
                {label(d)}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span className="label">{t("compare.to")}</span>
          <select className="input" value={bId} onChange={(e) => setBId(e.target.value)} data-testid="compare-b">
            {datasets.map((d) => (
              <option key={d.id} value={d.id}>
                {label(d)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {!valid && <Notice>{t("compare.sameDataset")}</Notice>}
      {loading && <p className="muted">{t("common.computing")}</p>}
      {data && !data.items.length && (
        <Empty icon="chart" title={t("compare.noIndicators")} text={t("compare.noIndicatorsText")} />
      )}
      {data && data.items.length > 0 && (
        <div className={loading ? "dim" : undefined}>
          <div className="table-wrap">
            <table className="table" data-testid="compare-table">
              <caption className="muted small">{t("compare.note")}</caption>
              <thead>
                <tr>
                  <th scope="col">{t("compare.colIndicator")}</th>
                  <th scope="col">{label(datasets.find((d) => d.id === aId)!)}</th>
                  <th scope="col">{label(datasets.find((d) => d.id === bId)!)}</th>
                  <th scope="col">{t("compare.colDiff")}</th>
                  <th scope="col">{t("compare.colCi")}</th>
                  <th scope="col">{t("compare.colP")}</th>
                  <th scope="col">{t("compare.colReading")}</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((item) => {
                  const c = item.comparison;
                  const r = reading(item);
                  return (
                    <tr key={item.indicator_id} data-testid="compare-row">
                      <th scope="row">
                        {item.code && <span className="muted">{item.code} </span>}
                        <button className="link" onClick={() => go("analysis", item.indicator_id)}>
                          {item.name}
                        </button>
                      </th>
                      {c ? (
                        <>
                          <td>{format(c.a.estimate, item.unit)}</td>
                          <td>{format(c.b.estimate, item.unit)}</td>
                          <td>{diffText(item)}</td>
                          <td>{ciText(item)}</td>
                          <td>{pText(c.p_value)}</td>
                          <td>
                            <span className={r === "better" ? "tag ok" : r === "worse" ? "tag warn" : "tag"}>
                              {t(`compare.reading_${r}`)}
                            </span>
                            {c.warning === "weights_scale" && (
                              <div className="muted small">{t("compare.weightsScale")}</div>
                            )}
                          </td>
                        </>
                      ) : (
                        <td colSpan={6} className="muted">
                          {t("compare.notComputed", {
                            reason: t(`compare.error_${item.error_key ?? "other"}`),
                          })}
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
