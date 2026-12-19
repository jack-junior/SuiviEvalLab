// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 GAYI Komi Selassi and SANOUSSI Moudjibou

// Indicator types defined by the user: a few quantities (counts or sums) and the formula that
// combines them, for example a relative risk. The formula is read by the engine, never run as code.

import { useState } from "react";
import { CustomQuantity, IndicatorType } from "../api";
import { useI18n } from "../i18n";
import { useProject } from "../state";
import { Confirm, Field, Panel } from "../ui";

const LETTERS = "ABCDEFGH";

interface Draft {
  id?: string;
  name: string;
  description: string;
  variables: CustomQuantity[];
  formula: string;
  interval: "linear" | "log";
}

const empty = (): Draft => ({
  name: "",
  description: "",
  variables: [
    { name: "A", label: "", kind: "count" },
    { name: "B", label: "", kind: "count" },
  ],
  formula: "A / B",
  interval: "linear",
});

type Preset = "none" | "rr" | "or";

function fromPreset(p: Preset, t: (k: string) => string): Draft {
  if (p === "none") return empty();
  const q = (name: string, key: string): CustomQuantity => ({ name, label: t(key), kind: "count" });
  if (p === "rr")
    return {
      name: t("ctype.rr_name"),
      description: "",
      variables: [
        q("A", "ctype.q_expSick"),
        q("B", "ctype.q_exp"),
        q("C", "ctype.q_unexpSick"),
        q("D", "ctype.q_unexp"),
      ],
      formula: "(A / B) / (C / D)",
      interval: "log",
    };
  return {
    name: t("ctype.or_name"),
    description: "",
    variables: [
      q("A", "ctype.q_expSick"),
      q("B", "ctype.q_expWell"),
      q("C", "ctype.q_unexpSick"),
      q("D", "ctype.q_unexpWell"),
    ],
    formula: "(A / B) / (C / D)",
    interval: "log",
  };
}

function Editor({ initial, onClose }: { initial: Draft; onClose: () => void }) {
  const { t } = useI18n();
  const { run } = useProject();
  const [d, setD] = useState<Draft>(initial);
  const setVar = (i: number, patch: Partial<CustomQuantity>) =>
    setD({ ...d, variables: d.variables.map((v, j) => (j === i ? { ...v, ...patch } : v)) });
  const save = async () => {
    const type = {
      name: d.name,
      description: d.description,
      variables: d.variables.map((v) => ({ label: v.label, kind: v.kind })),
      formula: d.formula,
      interval: d.interval,
    };
    const ok = await run("indicator_type.save", { id: d.id, type });
    if (ok) onClose();
  };
  return (
    <Panel
      title={d.id ? t("ctype.edit") : t("ctype.new")}
      onClose={onClose}
      testId="ctype-editor"
      wide
      footer={
        <>
          <button className="btn" onClick={onClose}>
            {t("common.cancel")}
          </button>
          <button className="btn primary" onClick={save} data-testid="ctype-save">
            {t("common.save")}
          </button>
        </>
      }
    >
      {!d.id && (
        <div className="field">
          <span className="label">{t("ctype.preset")}</span>
          <div className="chips">
            {(["none", "rr", "or"] as const).map((p) => (
              <button
                key={p}
                className="chip"
                aria-pressed={false}
                onClick={() => setD(fromPreset(p, t))}
                data-testid={`ctype-preset-${p}`}
              >
                {t(`ctype.preset_${p}`)}
              </button>
            ))}
          </div>
          <div className="field-hint">{t("ctype.presetHint")}</div>
        </div>
      )}
      <Field label={t("ctype.name")}>
        {(id) => (
          <input
            id={id}
            className="input"
            value={d.name}
            onChange={(e) => setD({ ...d, name: e.target.value })}
            data-testid="ctype-name"
          />
        )}
      </Field>
      <Field label={t("ctype.description")}>
        {(id) => (
          <input
            id={id}
            className="input"
            value={d.description}
            onChange={(e) => setD({ ...d, description: e.target.value })}
          />
        )}
      </Field>

      <h3 className="panel-section">{t("ctype.quantities")}</h3>
      <p className="muted small">{t("ctype.quantitiesHint")}</p>
      {d.variables.map((v, i) => (
        <div className="row-fields" key={v.name}>
          <span className="code" aria-hidden="true">
            {v.name}
          </span>
          <Field label={t("ctype.quantityLabel", { letter: v.name })}>
            {(id) => (
              <input
                id={id}
                className="input"
                value={v.label}
                onChange={(e) => setVar(i, { label: e.target.value })}
                data-testid={`ctype-label-${v.name}`}
              />
            )}
          </Field>
          <div className="field">
            <span className="label">{t("ctype.kind")}</span>
            <div className="chips">
              {(["count", "sum"] as const).map((k) => (
                <button
                  key={k}
                  className="chip"
                  aria-pressed={v.kind === k}
                  onClick={() => setVar(i, { kind: k })}
                  data-testid={`ctype-kind-${v.name}-${k}`}
                >
                  {t(`ctype.kind_${k}`)}
                </button>
              ))}
            </div>
          </div>
          {d.variables.length > 2 && i === d.variables.length - 1 && (
            <button
              className="btn"
              onClick={() => setD({ ...d, variables: d.variables.slice(0, -1) })}
              aria-label={t("ctype.removeQuantity", { letter: v.name })}
            >
              {t("common.delete")}
            </button>
          )}
        </div>
      ))}
      {d.variables.length < LETTERS.length && (
        <div className="condition-tools">
          <button
            className="btn"
            onClick={() =>
              setD({
                ...d,
                variables: [...d.variables, { name: LETTERS[d.variables.length], label: "", kind: "count" }],
              })
            }
            data-testid="ctype-add-quantity"
          >
            {t("ctype.addQuantity")}
          </button>
        </div>
      )}

      <Field label={t("ctype.formula")} hint={t("ctype.formulaHint")}>
        {(id) => (
          <input
            id={id}
            className="input mono"
            value={d.formula}
            onChange={(e) => setD({ ...d, formula: e.target.value })}
            spellCheck={false}
            data-testid="ctype-formula"
          />
        )}
      </Field>
      <div className="field">
        <span className="label">{t("ctype.interval")}</span>
        <div className="chips">
          {(["linear", "log"] as const).map((k) => (
            <button
              key={k}
              className="chip"
              aria-pressed={d.interval === k}
              onClick={() => setD({ ...d, interval: k })}
              data-testid={`ctype-interval-${k}`}
            >
              {t(`ctype.interval_${k}`)}
            </button>
          ))}
        </div>
        <div className="field-hint">{t("ctype.intervalHint")}</div>
      </div>
    </Panel>
  );
}

/** The types of the project, with creation, editing and deletion. */
export function CustomTypes({ onClose }: { onClose: () => void }) {
  const { t } = useI18n();
  const { snap, run } = useProject();
  const [editing, setEditing] = useState<Draft | null>(null);
  const [deleting, setDeleting] = useState<IndicatorType | null>(null);
  if (!snap) return null;
  const types = snap.indicator_types ?? [];
  const uses = (id: string) => snap.indicators.filter((i) => i.custom_type === id).length;
  return (
    <Panel title={t("ctype.title")} onClose={onClose} testId="ctype-panel" wide>
      <p className="muted">{t("ctype.intro")}</p>
      {types.length === 0 && <p className="muted small">{t("ctype.none")}</p>}
      <ul className="plain-list">
        {types.map((ty) => (
          <li key={ty.id} className="list-row" data-testid={`ctype-${ty.id}`}>
            <div>
              <strong>{ty.name}</strong>
              <div className="muted small code">{ty.formula}</div>
              <div className="muted small">{t("ctype.usedBy", { n: uses(ty.id) })}</div>
            </div>
            <div className="row-actions">
              <button className="btn" onClick={() => setEditing({ ...ty })}>
                {t("ctype.edit")}
              </button>
              <button className="btn" onClick={() => setDeleting(ty)}>
                {t("ctype.delete")}
              </button>
            </div>
          </li>
        ))}
      </ul>
      <div className="condition-tools">
        <button className="btn primary" onClick={() => setEditing(empty())} data-testid="ctype-new">
          {t("ctype.new")}
        </button>
      </div>
      {editing && <Editor initial={editing} onClose={() => setEditing(null)} />}
      {deleting && (
        <Confirm
          text={t("ctype.deleteConfirm", { name: deleting.name })}
          confirmLabel={t("common.delete")}
          onCancel={() => setDeleting(null)}
          onConfirm={async () => {
            await run("indicator_type.delete", { id: deleting.id });
            setDeleting(null);
          }}
        />
      )}
    </Panel>
  );
}
