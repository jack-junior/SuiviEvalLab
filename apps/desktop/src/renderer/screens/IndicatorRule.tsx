// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 GAYI Komi Selassi and SANOUSSI Moudjibou

// Calculation rule of an indicator: conditions on one or more columns
// (percentage, count), a numeric column (mean, sum), or two columns (ratio),
// and up to two breakdown columns.

import { useEffect, useState } from "react";
import { call, Condition, CustomInput, Indicator } from "../api";
import { useI18n } from "../i18n";
import { useLabels } from "../labels";
import { useProject } from "../state";
import { Field, IconButton } from "../ui";

export type RuleDraft = Pick<
  Indicator,
  | "unit"
  | "column"
  | "conditions"
  | "combine"
  | "count_mode"
  | "numerator"
  | "denominator"
  | "multiplier"
  | "disaggregation"
  | "disaggregation2"
  | "custom_type"
  | "custom_inputs"
>;

export interface ColumnMeta {
  type: string;
  distinct: number;
  datasets: string[];
}

function ColumnSelect({
  value,
  onChange,
  columns,
  numericOnly,
  testId,
  label,
  allowNone,
  noneLabel,
}: {
  value: string | null;
  onChange: (v: string | null) => void;
  columns: Map<string, ColumnMeta>;
  numericOnly?: boolean;
  testId?: string;
  label: string;
  allowNone?: boolean;
  noneLabel?: string;
}) {
  const { t } = useI18n();
  const { colText } = useLabels();
  const total = Math.max(1, ...[...columns.values()].map((c) => c.datasets.length));
  return (
    <Field label={label}>
      {(id) => (
        <select
          id={id}
          className="input"
          value={value ?? ""}
          onChange={(e) => onChange(e.target.value || null)}
          data-testid={testId}
        >
          <option value="">{allowNone ? (noneLabel ?? t("indicators.noDisaggregation")) : t("common.choose")}</option>
          {[...columns.entries()]
            .filter(([, c]) => !numericOnly || c.type === "number")
            .map(([name, c]) => (
              <option key={name} value={name}>
                {colText(name)} {c.datasets.length < total ? t("indicators.notInAll") : ""}
              </option>
            ))}
        </select>
      )}
    </Field>
  );
}

function ConditionEditor({
  index,
  cond,
  columns,
  onChange,
  onRemove,
}: {
  index: number;
  cond: Condition;
  columns: Map<string, ColumnMeta>;
  onChange: (c: Condition) => void;
  onRemove?: () => void;
}) {
  const { t, number } = useI18n();
  const { valText, val } = useLabels();
  const [loaded, setLoaded] = useState<{ col: string; values: { value: string | null; n: number }[] } | null>(null);
  const col = cond.column || null;
  useEffect(() => {
    if (!col || !columns.has(col)) return;
    call<{ values: { value: string | null; n: number }[] }>("dataset.column_values", {
      id: columns.get(col)!.datasets[0],
      column: col,
    })
      .then((r) => setLoaded({ col, values: r.values }))
      .catch(() => setLoaded({ col, values: [] }));
  }, [col, columns]);
  const values = loaded && loaded.col === col ? loaded.values : [];
  const suffix = index === 0 ? "" : `-${index}`;
  return (
    <div className="condition">
      <div className="condition-head">
        <span className="condition-n">{t("indicators.conditionN", { n: index + 1 })}</span>
        {onRemove && <IconButton icon="close" label={t("indicators.removeCondition")} onClick={onRemove} />}
      </div>
      <ColumnSelect
        label={t("indicators.column")}
        value={cond.column || null}
        onChange={(v) => onChange({ column: v ?? "", values: [] })}
        columns={columns}
        testId={`indicator-column${suffix}`}
      />
      {cond.column && (
        <div className="field">
          <span className="label">{t("indicators.success")}</span>
          <div className="value-list" data-testid={`success-values${suffix}`}>
            {values
              .filter((v) => v.value !== null)
              .map((v) => (
                <label key={v.value} className="check">
                  <input
                    type="checkbox"
                    data-testid={`value${suffix}-${v.value}`}
                    checked={cond.values.includes(v.value!)}
                    onChange={(e) =>
                      onChange({
                        ...cond,
                        values: e.target.checked
                          ? [...cond.values, v.value!]
                          : cond.values.filter((x) => x !== v.value),
                      })
                    }
                  />
                  <span className="check-text">
                    {valText(cond.column, v.value!)}
                    {val(cond.column, v.value) && <span className="code"> {v.value}</span>}
                  </span>
                  <span className="muted small">{number(v.n, 0)}</span>
                </label>
              ))}
          </div>
        </div>
      )}
    </div>
  );
}

/** A custom type: pick the type, then say what each of its quantities is in the data. */
function CustomRule({
  draft,
  onChange,
  columns,
  onManage,
}: {
  draft: RuleDraft;
  onChange: (d: Partial<RuleDraft>) => void;
  columns: Map<string, ColumnMeta>;
  onManage?: () => void;
}) {
  const { t } = useI18n();
  const { snap } = useProject();
  const types = snap?.indicator_types ?? [];
  const type = types.find((x) => x.id === draft.custom_type);
  const inputs = draft.custom_inputs ?? {};
  const textColumns = new Map([...columns].filter(([, c]) => c.type === "text" && c.distinct <= 40));
  const bind = (letter: string, kind: "count" | "sum", patch: Partial<CustomInput>) =>
    onChange({
      custom_inputs: {
        ...inputs,
        [letter]: {
          ...({ conditions: [], combine: "all", column: null } as Omit<CustomInput, "kind">),
          ...inputs[letter],
          kind,
          ...patch,
        },
      },
    });
  return (
    <>
      {types.length === 0 ? (
        <p className="muted small">{t("ctype.noTypes")}</p>
      ) : (
        <Field label={t("ctype.choose")}>
          {(id) => (
            <select
              id={id}
              className="input"
              value={draft.custom_type ?? ""}
              onChange={(e) => onChange({ custom_type: e.target.value || null, custom_inputs: {} })}
              data-testid="indicator-custom-type"
            >
              <option value="">{t("common.choose")}</option>
              {types.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.name}
                </option>
              ))}
            </select>
          )}
        </Field>
      )}
      {onManage && (
        <div className="condition-tools">
          <button className="btn" onClick={onManage} data-testid="ctype-open">
            {types.length === 0 ? t("ctype.createHere") : t("ctype.manage")}
          </button>
        </div>
      )}
      {type && (
        <>
          <p className="muted small code">{t("ctype.formulaIs", { formula: type.formula })}</p>
          {type.variables.map((v) => {
            const b: CustomInput = inputs[v.name] ?? { kind: v.kind, conditions: [], combine: "all", column: null };
            const conds = b.conditions.length ? b.conditions : v.kind === "count" ? [{ column: "", values: [] }] : [];
            const setConds = (list: Condition[]) => bind(v.name, v.kind, { conditions: list });
            return (
              <fieldset className="condition-group" key={v.name} data-testid={`custom-${v.name}`}>
                <legend>{t("ctype.bind", { letter: v.name, label: v.label })}</legend>
                {v.kind === "sum" && (
                  <ColumnSelect
                    label={t("ctype.bindSumColumn")}
                    value={b.column}
                    onChange={(c) => bind(v.name, v.kind, { column: c })}
                    columns={columns}
                    numericOnly
                    testId={`custom-${v.name}-column`}
                  />
                )}
                {v.kind === "count" && <div className="field-hint">{t("ctype.bindCountHint")}</div>}
                {v.kind === "sum" && b.conditions.length > 0 && <div className="field-hint">{t("ctype.sumWhere")}</div>}
                {conds.map((c, i) => (
                  <ConditionEditor
                    key={i}
                    index={i}
                    cond={c}
                    columns={textColumns.size ? textColumns : columns}
                    onChange={(nc) => setConds(conds.map((x, j) => (j === i ? nc : x)))}
                    onRemove={
                      conds.length > 1 || v.kind === "sum" || c.column
                        ? () => setConds(conds.filter((_, j) => j !== i))
                        : undefined
                    }
                  />
                ))}
                <div className="condition-tools">
                  {conds.length < 6 && (
                    <button
                      className="btn"
                      onClick={() => setConds([...b.conditions, { column: "", values: [] }])}
                      data-testid={`custom-${v.name}-add`}
                    >
                      {t("indicators.addCondition")}
                    </button>
                  )}
                  {conds.length > 1 && (
                    <div className="chips">
                      {(["all", "any"] as const).map((m) => (
                        <button
                          key={m}
                          className="chip"
                          aria-pressed={b.combine === m}
                          onClick={() => bind(v.name, v.kind, { combine: m })}
                        >
                          {t(`indicators.combine_${m}`)}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </fieldset>
            );
          })}
          <div className="field-hint">{t("indicators.missingExcluded")}</div>
        </>
      )}
    </>
  );
}

export function IndicatorRule({
  draft,
  onChange,
  columns,
  onManageTypes,
}: {
  draft: RuleDraft;
  onChange: (d: Partial<RuleDraft>) => void;
  columns: Map<string, ColumnMeta>;
  onManageTypes?: () => void;
}) {
  const { t } = useI18n();
  const textColumns = new Map([...columns].filter(([, c]) => c.type === "text" && c.distinct <= 40));
  const usesConditions = draft.unit === "percent" || (draft.unit === "count" && draft.count_mode === "rows");
  const conds = draft.conditions.length ? draft.conditions : [{ column: "", values: [] }];
  const setConds = (list: Condition[]) => onChange({ conditions: list });

  return (
    <>
      {draft.unit === "custom" && (
        <CustomRule draft={draft} onChange={onChange} columns={columns} onManage={onManageTypes} />
      )}
      {draft.unit === "count" && (
        <div className="field">
          <span className="label">{t("indicators.countMode")}</span>
          <div className="chips">
            {(["rows", "sum"] as const).map((m) => (
              <button
                key={m}
                className="chip"
                aria-pressed={draft.count_mode === m}
                onClick={() => onChange({ count_mode: m })}
              >
                {t(`indicators.count_${m}`)}
              </button>
            ))}
          </div>
          <div className="field-hint">{t("indicators.countHint")}</div>
        </div>
      )}

      {usesConditions && (
        <>
          {conds.map((c, i) => (
            <ConditionEditor
              key={i}
              index={i}
              cond={c}
              columns={columns}
              onChange={(nc) => setConds(conds.map((x, j) => (j === i ? nc : x)))}
              onRemove={conds.length > 1 ? () => setConds(conds.filter((_, j) => j !== i)) : undefined}
            />
          ))}
          <div className="condition-tools">
            {conds.length < 6 && (
              <button
                className="btn"
                onClick={() => setConds([...conds, { column: "", values: [] }])}
                data-testid="add-condition"
              >
                {t("indicators.addCondition")}
              </button>
            )}
            {conds.length > 1 && (
              <div className="chips">
                {(["all", "any"] as const).map((m) => (
                  <button
                    key={m}
                    className="chip"
                    aria-pressed={draft.combine === m}
                    onClick={() => onChange({ combine: m })}
                  >
                    {t(`indicators.combine_${m}`)}
                  </button>
                ))}
              </div>
            )}
          </div>
          <div className="field-hint">{t("indicators.missingExcluded")}</div>
        </>
      )}

      {(draft.unit === "mean" || (draft.unit === "count" && draft.count_mode === "sum")) && (
        <ColumnSelect
          label={t("indicators.numericColumn")}
          value={draft.column}
          onChange={(v) => onChange({ column: v })}
          columns={columns}
          numericOnly
          testId="indicator-numeric"
        />
      )}

      {draft.unit === "ratio" && (
        <>
          <ColumnSelect
            label={t("indicators.numerator")}
            value={draft.numerator}
            onChange={(v) => onChange({ numerator: v })}
            columns={columns}
            numericOnly
            testId="indicator-numerator"
          />
          <ColumnSelect
            label={t("indicators.denominator")}
            value={draft.denominator}
            onChange={(v) => onChange({ denominator: v })}
            columns={columns}
            numericOnly
            testId="indicator-denominator"
          />
          <div className="field">
            <span className="label">{t("indicators.multiplier")}</span>
            <div className="chips">
              {[1, 100, 1000].map((m) => (
                <button
                  key={m}
                  className="chip"
                  aria-pressed={draft.multiplier === m}
                  onClick={() => onChange({ multiplier: m })}
                >
                  {t(`indicators.per_${m}`)}
                </button>
              ))}
            </div>
          </div>
        </>
      )}

      <div className="field-row">
        <ColumnSelect
          label={t("indicators.disaggregation")}
          value={draft.disaggregation}
          onChange={(v) => onChange({ disaggregation: v, disaggregation2: v ? draft.disaggregation2 : null })}
          columns={textColumns}
          allowNone
        />
        {draft.disaggregation && (
          <ColumnSelect
            label={t("indicators.disaggregation2")}
            value={draft.disaggregation2}
            onChange={(v) => onChange({ disaggregation2: v })}
            columns={new Map([...textColumns].filter(([n]) => n !== draft.disaggregation))}
            allowNone
          />
        )}
      </div>
    </>
  );
}
