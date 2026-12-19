# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 GAYI Komi Selassi and SANOUSSI Moudjibou

"""Word report generated from the project: summary, results by outcome, appendices.

The text follows the writing conventions: magnitude first, then significance,
numbers in the report language, no decorative punctuation.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from . import (
    __version__,
    cleaning_free,
    cleaning_more,
    frameworks,
    report_content,
    routine,
    stattests,
    xlsform,
)
from . import (
    analyses as free_analyses,
)

INK = RGBColor(0x1F, 0x1E, 0x1C)
ACTION = RGBColor(0x1D, 0x4F, 0x91)
MUTED = RGBColor(0x5F, 0x5C, 0x57)

T = {
    "fr": {
        "subtitle": "Rapport de suivi des indicateurs",
        "generated": "Généré le {date} avec SuiviEvalLab {version}",
        "summary": "Synthèse",
        "summary_text": "Indicateurs suivis : {n}. Atteints : {achieved}. En bonne voie : {on_track}. En retard : {late}. Non évalués : {unknown}.",
        "col_indicator": "Indicateur",
        "col_baseline": "Référence",
        "col_current": "Valeur actuelle",
        "col_target": "Cible",
        "col_rate": "Réalisation",
        "col_status": "Statut",
        "status": {"achieved": "Atteint", "on_track": "En bonne voie", "late": "En retard", "unknown": "Non évalué"},
        "results": "Résultats par résultat attendu",
        "levels": {
            "impact": "Impact",
            "outcome": "Effet",
            "output": "Produit",
            "activity": "Activité",
            "detail": "Détail",
        },
        "definition": "Définition : ",
        "source": "Source : ",
        "no_data": "Aucune donnée disponible pour cet indicateur.",
        "rounds": {
            "baseline": "Référence",
            "midline": "Mi-parcours",
            "endline": "Fin de projet",
            "monitoring": "Suivi",
        },
        "round_phrase": {
            "baseline": "lors de l'enquête de référence",
            "midline": "à mi-parcours",
            "endline": "lors de l'enquête de fin de projet",
            "monitoring": "lors du suivi",
        },
        "single": "{name} est de {value} {when} (IC à 95 % : {low} à {high} ; {n} observations).",
        "change": "{name} est passé de {a} {when_a} à {b} {when_b}, soit {direction} de {diff} (IC à 95 % : {low} à {high}).",
        "change_plain": "{name} est passé de {a} {when_a} à {b} {when_b}, soit {direction} de {diff} (effectifs de l'échantillon, sans test statistique).",
        "change_name_share": "La part des {name}",
        "up": "une hausse",
        "down": "une baisse",
        "points": "points",
        "sig": "Cette différence est statistiquement significative ({p}).",
        "nonsig": "Cette différence n'est pas statistiquement significative ({p}) : elle peut s'expliquer par les variations d'échantillonnage.",
        "target_rate": "Par rapport à la cible de {target}, le taux de réalisation est de {rate}.",
        "target_reached": "La cible de {target} est atteinte.",
        "by": "Désagrégation par {column}",
        "col_group": "Groupe",
        "chart_target": "Cible",
        "chart_ylab_percent": "% des observations",
        "framework": "Logique d'intervention",
        "tests_title": "Analyses complémentaires",
        "test_untitled": "Test statistique",
        "test_failed": "Ce test n'a pas pu être recalculé : {detail}",
        "test_used": "Méthode : {test}, {n} observations. Tous les calculs sont faits par R.",
        "col_value": "Valeur",
        "col_ci": "IC à 95 %",
        "col_code": "Code",
        "col_level": "Niveau",
        "col_title": "Intitulé",
        "col_indicators": "Indicateurs",
        "col_assumptions": "Hypothèses et risques",
        "annex_data": "Annexe A. Données et nettoyage",
        "ds_line": "Fichier {file} ({sheet}), importé le {date} : {rows} lignes, {clean} après nettoyage.",
        "design": "Plan d'enquête : {text}.",
        "design_none": "échantillon aléatoire simple, sans pondération",
        "design_weights": "pondération par « {w} »",
        "weight_type_sampling": "poids de sondage",
        "weight_type_frequency": "poids de fréquence : chaque ligne compte pour autant d'unités que son poids",
        "weight_type_normalised": "poids normalisés : les effectifs pondérés ne sont pas des effectifs de la population",
        "design_strata": "strates « {s} »",
        "design_cluster": "grappes « {c} »",
        "rules": "Journal de nettoyage",
        "col_rule": "Règle",
        "col_effect": "Effet",
        "col_note": "Justification",
        "rule_text": {
            "duplicates": "Doublons sur {columns} : garder la première ligne",
            "recode": "Dans « {column} », remplacer {from_} par {to}",
            "range": "Dans « {column} », valeurs hors de [{min}, {max}] mises en manquant",
            "exclude": "Exclure les lignes où « {column} » vaut {values}",
        },
        "missing": "valeur manquante",
        "effect_rows": "{n} lignes retirées",
        "effect_cells": "{n} valeurs modifiées",
        "effect_created": "{n} valeurs calculées",
        "effect_flagged": "{n} lignes incohérentes",
        "effect_none": "aucun changement",
        "analyses_title": "Analyses statistiques",
        "analysis_data": "Données : {name} ({round}), après nettoyage.",
        "analysis_failed": "Cette analyse n'a pas pu être calculée : {detail}",
        "analysis_paused": "Script R en pause : il n'a pas encore été accepté sur cet ordinateur.",
        "analysis_test": "Test : {test}{stat}, {p}.",
        "effect_paused": "en pause : code R pas encore accepté sur cet ordinateur",
        "effect_columns": "colonnes ajoutées : {names}",
        "effect_error": "non appliquée (erreur, voir le journal dans l'application)",
        "disabled": "désactivée",
        "annex_methods": "Annexe B. Méthodes statistiques",
        "methods": {
            "wilson": "Proportion avec intervalle de confiance de Wilson (échantillon aléatoire simple).",
            "survey_logit": "Proportion pondérée selon le plan d'enquête, intervalle de confiance par la méthode logit (package R survey, linéarisation de Taylor).",
            "t_mean": "Moyenne avec intervalle de confiance de Student (échantillon aléatoire simple).",
            "survey_mean": "Moyenne pondérée selon le plan d'enquête, intervalle de confiance par linéarisation de Taylor (package R survey).",
            "count": "Effectif observé dans l'échantillon (sans pondération, donc sans intervalle de confiance).",
            "survey_total": "Effectif estimé dans la population à partir des poids de sondage, intervalle de confiance par linéarisation de Taylor (survey::svytotal).",
            "ratio": "Ratio de deux sommes avec intervalle de confiance par la méthode delta (survey::svyratio, poids égaux).",
            "survey_ratio": "Ratio de deux sommes pondérées selon le plan d'enquête, intervalle de confiance par la méthode delta (survey::svyratio).",
            "custom_delta": "Formule définie par l'utilisateur appliquée à des totaux pondérés selon le plan d'enquête, erreur type par la méthode delta (survey::svycontrast).",
        },
        "tests": {
            "z_survey_prop": "Différence entre deux enquêtes indépendantes, chacune analysée avec son plan d'enquête ; erreur type combinée et test z.",
            "z_survey_mean": "Différence de moyennes entre deux enquêtes indépendantes, chacune analysée avec son plan d'enquête ; erreur type combinée et test z.",
            "chisq_prop": "Test du khi-deux de comparaison de deux proportions (sans correction de continuité).",
            "welch": "Test t de Welch de comparaison de deux moyennes.",
            "z_survey_total": "Différence entre deux effectifs estimés sur deux enquêtes indépendantes ; erreur type combinée et test z.",
            "z_ratio": "Différence entre deux ratios estimés sur deux enquêtes indépendantes ; erreur type combinée et test z.",
            "z_custom": "Différence entre deux estimations d'une formule personnalisée sur deux enquêtes indépendantes ; erreur type combinée et test z.",
            "descriptive": "Différence entre deux effectifs observés, sans test statistique (pas de plan de sondage).",
        },
        "methods_intro": "Tous les calculs sont faits par R. Les résultats sont accompagnés de leur intervalle de confiance à 95 % ; les comparaisons donnent la différence, son intervalle, la valeur p et une taille d'effet ({effect}).",
        "effect_names": "h de Cohen pour les proportions, d de Cohen pour les moyennes",
        "achievement_def": "Taux de réalisation = (valeur actuelle − référence) / (cible − référence). Seuils : 90 % et plus atteint, 60 % à 90 % en bonne voie, moins de 60 % en retard.",
        "sources": "Sources des données",
        "p_small": "p < 0,001",
        "p_eq": "p = {p}",
    },
    "en": {
        "subtitle": "Indicator monitoring report",
        "generated": "Generated on {date} with SuiviEvalLab {version}",
        "summary": "Summary",
        "summary_text": "Indicators tracked: {n}. Achieved: {achieved}. On track: {on_track}. Late: {late}. Not assessed: {unknown}.",
        "col_indicator": "Indicator",
        "col_baseline": "Baseline",
        "col_current": "Current value",
        "col_target": "Target",
        "col_rate": "Achievement",
        "col_status": "Status",
        "status": {"achieved": "Achieved", "on_track": "On track", "late": "Late", "unknown": "Not assessed"},
        "results": "Results by expected result",
        "levels": {
            "impact": "Impact",
            "outcome": "Outcome",
            "output": "Output",
            "activity": "Activity",
            "detail": "Detail",
        },
        "definition": "Definition: ",
        "source": "Source: ",
        "no_data": "No data available for this indicator.",
        "rounds": {"baseline": "Baseline", "midline": "Midline", "endline": "Endline", "monitoring": "Monitoring"},
        "round_phrase": {
            "baseline": "at baseline",
            "midline": "at midline",
            "endline": "at endline",
            "monitoring": "at monitoring",
        },
        "single": "{name} is {value} {when} (95% CI: {low} to {high}; {n} observations).",
        "change": "{name} went from {a} {when_a} to {b} {when_b}, {direction} of {diff} (95% CI: {low} to {high}).",
        "change_plain": "{name} went from {a} {when_a} to {b} {when_b}, {direction} of {diff} (sample counts, no statistical test).",
        "change_name_share": "The share of {name}",
        "up": "an increase",
        "down": "a decrease",
        "points": "points",
        "sig": "This difference is statistically significant ({p}).",
        "nonsig": "This difference is not statistically significant ({p}): it may be due to sampling variation.",
        "target_rate": "Against the target of {target}, the achievement rate is {rate}.",
        "target_reached": "The target of {target} is reached.",
        "by": "Breakdown by {column}",
        "col_group": "Group",
        "chart_target": "Target",
        "chart_ylab_percent": "% of observations",
        "framework": "Intervention logic",
        "tests_title": "Additional analyses",
        "test_untitled": "Statistical test",
        "test_failed": "This test could not be recalculated: {detail}",
        "test_used": "Method: {test}, {n} observations. All calculations are done in R.",
        "col_value": "Value",
        "col_ci": "95% CI",
        "col_code": "Code",
        "col_level": "Level",
        "col_title": "Title",
        "col_indicators": "Indicators",
        "col_assumptions": "Assumptions and risks",
        "annex_data": "Appendix A. Data and cleaning",
        "ds_line": "File {file} ({sheet}), imported on {date}: {rows} rows, {clean} after cleaning.",
        "design": "Survey design: {text}.",
        "design_none": "simple random sample, unweighted",
        "design_weights": 'weights "{w}"',
        "weight_type_sampling": "sampling weights",
        "weight_type_frequency": "frequency weights: each row counts for as many units as its weight",
        "weight_type_normalised": "normalised weights: weighted counts are not population numbers",
        "design_strata": 'strata "{s}"',
        "design_cluster": 'clusters "{c}"',
        "rules": "Cleaning journal",
        "col_rule": "Rule",
        "col_effect": "Effect",
        "col_note": "Reason",
        "rule_text": {
            "duplicates": "Duplicates on {columns}: keep the first row",
            "recode": 'In "{column}", replace {from_} with {to}',
            "range": 'In "{column}", values outside [{min}, {max}] set to missing',
            "exclude": 'Exclude rows where "{column}" is {values}',
        },
        "missing": "missing value",
        "effect_rows": "{n} rows removed",
        "effect_cells": "{n} values changed",
        "effect_created": "{n} values computed",
        "effect_flagged": "{n} inconsistent rows",
        "effect_none": "no change",
        "analyses_title": "Statistical analyses",
        "analysis_data": "Data: {name} ({round}), after cleaning.",
        "analysis_failed": "This analysis could not be computed: {detail}",
        "analysis_paused": "R script paused: it has not yet been accepted on this computer.",
        "analysis_test": "Test: {test}{stat}, {p}.",
        "effect_paused": "paused: R code not yet accepted on this computer",
        "effect_columns": "columns added: {names}",
        "effect_error": "not applied (error, see the journal in the application)",
        "disabled": "disabled",
        "annex_methods": "Appendix B. Statistical methods",
        "methods": {
            "wilson": "Proportion with Wilson confidence interval (simple random sample).",
            "survey_logit": "Proportion weighted by the survey design, logit confidence interval (R survey package, Taylor linearisation).",
            "t_mean": "Mean with Student confidence interval (simple random sample).",
            "survey_mean": "Mean weighted by the survey design, confidence interval by Taylor linearisation (R survey package).",
            "count": "Count observed in the sample (unweighted, so no confidence interval).",
            "survey_total": "Population count estimated from the sampling weights, Taylor linearisation confidence interval (survey::svytotal).",
            "ratio": "Ratio of two sums with a delta-method confidence interval (survey::svyratio, equal weights).",
            "survey_ratio": "Ratio of two sums weighted by the survey design, delta-method confidence interval (survey::svyratio).",
            "custom_delta": "User-defined formula applied to totals weighted by the survey design, standard error by the delta method (survey::svycontrast).",
        },
        "tests": {
            "z_survey_prop": "Difference between two independent surveys, each analysed with its own design; combined standard error and z test.",
            "z_survey_mean": "Difference of means between two independent surveys, each analysed with its own design; combined standard error and z test.",
            "chisq_prop": "Chi-squared test comparing two proportions (no continuity correction).",
            "welch": "Welch t test comparing two means.",
            "z_survey_total": "Difference between two population counts estimated from two independent surveys; combined standard error and z test.",
            "z_ratio": "Difference between two ratios estimated from two independent surveys; combined standard error and z test.",
            "z_custom": "Difference between two estimates of a custom formula from two independent surveys; combined standard error and z test.",
            "descriptive": "Difference between two observed counts, without a statistical test (no sampling design).",
        },
        "methods_intro": "All calculations are done in R. Results come with their 95% confidence interval; comparisons give the difference, its interval, the p-value and an effect size ({effect}).",
        "effect_names": "Cohen's h for proportions, Cohen's d for means",
        "achievement_def": "Achievement rate = (current value − baseline) / (target − baseline). Thresholds: 90% and above achieved, 60% to 90% on track, below 60% late.",
        "sources": "Data sources",
        "p_small": "p < 0.001",
        "p_eq": "p = {p}",
    },
}


class Fmt:
    def __init__(self, lang: str):
        self.lang = lang
        self.none = "nd" if lang == "fr" else "n/a"  # no dash for empty values (writing conventions)

    def num(self, x: float | None, digits: int = 1) -> str:
        if x is None:
            return self.none
        s = f"{x:,.{digits}f}"
        if self.lang == "fr":
            s = s.replace(",", " ").replace(".", ",")
        return s

    def pct(self, share: float | None, digits: int = 1) -> str:
        if share is None:
            return self.none
        return self.num(share * 100, digits) + (" %" if self.lang == "fr" else "%")

    def value(self, x: float | None, unit: str) -> str:
        if unit == "percent":
            return self.pct(x)
        return self.num(x, 0 if unit == "count" else 2)

    def points(self, diff: float, unit: str, t: dict[str, Any]) -> str:
        if unit == "percent":
            return f"{self.num(abs(diff) * 100)} {t['points']}"
        return self.num(abs(diff), 0 if unit == "count" else 2)

    def p(self, p: float, t: dict[str, Any]) -> str:
        return t["p_small"] if p < 0.001 else t["p_eq"].format(p=self.num(p, 3))


def _shade(cell: Any, hex_fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tc_pr.append(shd)


def _heading(doc: Any, text: str, level: int) -> None:
    """A heading in the document's own style; plain bold text if the template has no heading styles."""
    try:
        doc.add_heading(text, level=level)
    except KeyError:
        run = doc.add_paragraph().add_run(text)
        run.bold = True
        run.font.size = Pt({0: 22, 1: 15, 2: 12.5, 3: 11}.get(level, 11))


def _bullet(doc: Any, text: str) -> None:
    try:
        doc.add_paragraph(text, style="List Bullet")
    except KeyError:
        doc.add_paragraph(f"\u2022 {text}")


PLACEHOLDERS_CONTENT = ("{{contenu}}", "{{content}}")


def _fill_placeholders(doc: Any, values: dict[str, str]) -> None:
    """Replace {{...}} fields in the body, tables, headers and footers of a template."""

    def paragraphs(container: Any):
        yield from container.paragraphs
        for table in getattr(container, "tables", []):
            for row in table.rows:
                for cell in row.cells:
                    yield from paragraphs(cell)

    containers = [doc]
    for section in doc.sections:
        containers += [section.header, section.footer, section.first_page_header, section.first_page_footer]
    for container in containers:
        for par in paragraphs(container):
            text = par.text
            if "{{" not in text:
                continue
            new = text
            for key, value in values.items():
                new = new.replace(key, value)
            if new != text and par.runs:
                par.runs[0].text = new
                for run in par.runs[1:]:
                    run.text = ""


def _move_after(anchor: Any, elements: list[Any]) -> None:
    """Move generated body elements to the place of the content placeholder."""
    ref = anchor._p
    for el in elements:
        ref.addnext(el)
        ref = el
    ref_parent = anchor._p.getparent()
    ref_parent.remove(anchor._p)


def _table(doc: Any, header: list[str], rows: list[list[str]], widths: list[float] | None = None) -> Any:
    table = doc.add_table(rows=1, cols=len(header))
    try:
        table.style = "Table Grid"
    except (KeyError, ValueError):
        pass  # a template without this table style keeps its default table look
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(header):
        cell = table.rows[0].cells[i]
        cell.text = ""
        run = cell.paragraphs[0].add_run(h)
        run.bold = True
        run.font.size = Pt(9)
        _shade(cell, "EEEDE9")
    for row in rows:
        cells = table.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            run = cells[i].paragraphs[0].add_run(v)
            run.font.size = Pt(9)
            if i > 0:
                cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
    if widths:
        table.autofit = False
        grid = table._tbl.tblGrid
        for i, col in enumerate(grid.findall(qn("w:gridCol"))):
            col.set(qn("w:w"), str(int(Cm(widths[i]).twips)))
        for row in table.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    doc.add_paragraph()
    return table


def _setup(doc: Any) -> None:
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = INK
    for name, size in (("Title", 24), ("Heading 1", 16), ("Heading 2", 13), ("Heading 3", 11.5)):
        st = styles[name]
        st.font.name = "Cambria"
        st.font.size = Pt(size)
        st.font.color.rgb = INK if name != "Heading 1" else ACTION
        st.font.bold = name != "Title"
    for section in doc.sections:
        section.left_margin = section.right_margin = Cm(2.2)
        section.top_margin = section.bottom_margin = Cm(2)


def _design_text(design: dict[str, Any], t: dict[str, Any]) -> str:
    parts = []
    if design.get("weights"):
        kind = design.get("weight_type") or "sampling"
        parts.append(t["design_weights"].format(w=design["weights"]) + f" ({t['weight_type_' + kind]})")
    if design.get("strata"):
        parts.append(t["design_strata"].format(s=" × ".join(design["strata"])))
    if design.get("cluster"):
        parts.append(t["design_cluster"].format(c=design["cluster"]))
    return ", ".join(parts) if parts else t["design_none"]


def _rule_text(rule: dict[str, Any], t: dict[str, Any], f: Fmt) -> str:
    q = (lambda v: f"« {v} »") if f.lang == "fr" else (lambda v: f'"{v}"')
    kind = rule["kind"]
    if kind in cleaning_more.KINDS:
        return cleaning_more.describe(rule, f.lang)
    if kind in cleaning_free.KINDS:
        return cleaning_free.describe(rule, f.lang)
    tpl = t["rule_text"][kind]
    if kind == "duplicates":
        return tpl.format(columns=", ".join(q(c) for c in rule["columns"]))
    if kind == "recode":
        to = t["missing"] if rule["to"] is None else q(rule["to"])
        return tpl.format(column=rule["column"], from_=", ".join(q(v) for v in rule["from"]), to=to)
    if kind == "range":
        return tpl.format(
            column=rule["column"],
            min=f.num(rule["min"], 2) if rule["min"] is not None else "−∞",
            max=f.num(rule["max"], 2) if rule["max"] is not None else "+∞",
        )
    return tpl.format(
        column=rule["column"], values=", ".join(t["missing"] if v is None else q(v) for v in rule["values"])
    )


def _effect_text(rule: dict[str, Any], t: dict[str, Any]) -> str:
    e = rule.get("effect") or {}
    if not rule.get("enabled", True):
        return t["disabled"]
    if e.get("paused"):
        return t["effect_paused"]
    if e.get("error"):
        return t["effect_error"]
    parts = []
    if e.get("rows_removed"):
        parts.append(t["effect_rows"].format(n=e["rows_removed"]))
    if e.get("cells_changed"):
        key = "effect_cells"
        if rule["kind"] in ("compute", "classes", "date"):
            key = "effect_created"
        elif rule["kind"] == "check":
            key = "effect_flagged"
        parts.append(t[key].format(n=e["cells_changed"]))
    if e.get("columns_added"):
        parts.append(t["effect_columns"].format(names=", ".join(e["columns_added"])))
    return ", ".join(parts) or t["effect_none"]


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:] if text and not text[:2].isupper() else text


def _narrative(ind: dict[str, Any], an: dict[str, Any], t: dict[str, Any], f: Fmt) -> list[str]:
    unit = ind["unit"]
    usable = [r for r in an["rounds"] if "error_key" not in r["result"]]
    name = t["change_name_share"].format(name=_lower_first(ind["name"])) if unit == "percent" else ind["name"]
    out = []
    comp = an.get("comparison")
    if comp and "error_key" not in comp and comp.get("p_value") is None:
        a = next(r for r in usable if r["dataset_id"] == comp["a_id"])
        b = next(r for r in usable if r["dataset_id"] == comp["b_id"])
        out.append(
            t["change_plain"].format(
                name=name,
                a=f.value(comp["a"]["estimate"], unit),
                when_a=t["round_phrase"][a["round"]],
                b=f.value(comp["b"]["estimate"], unit),
                when_b=t["round_phrase"][b["round"]],
                direction=t["up"] if comp["difference"] >= 0 else t["down"],
                diff=f.points(comp["difference"], unit, t),
            )
        )
    elif comp and "error_key" not in comp:
        a = next(r for r in usable if r["dataset_id"] == comp["a_id"])
        b = next(r for r in usable if r["dataset_id"] == comp["b_id"])
        out.append(
            t["change"].format(
                name=name,
                a=f.value(comp["a"]["estimate"], unit),
                when_a=t["round_phrase"][a["round"]],
                b=f.value(comp["b"]["estimate"], unit),
                when_b=t["round_phrase"][b["round"]],
                direction=t["up"] if comp["difference"] >= 0 else t["down"],
                diff=f.points(comp["difference"], unit, t),
                low=(f.num(comp["ci_low"] * 100) if unit == "percent" else f.num(comp["ci_low"], 2)),
                high=(f.num(comp["ci_high"] * 100) if unit == "percent" else f.num(comp["ci_high"], 2)),
            )
        )
        out.append((t["sig"] if comp["p_value"] < 0.05 else t["nonsig"]).format(p=f.p(comp["p_value"], t)))
    elif usable:
        r = usable[-1]
        res = r["result"]
        out.append(
            t["single"].format(
                name=name,
                value=f.value(res["estimate"], unit),
                when=t["round_phrase"][r["round"]],
                low=f.value(res.get("ci_low"), unit),
                high=f.value(res.get("ci_high"), unit),
                n=f.num(res["n"], 0),
            )
        )
    if an.get("target") is not None and an.get("current") is not None:
        if an["status"] == "achieved" and (an.get("achievement") is None or an["achievement"] >= 1):
            out.append(t["target_reached"].format(target=f.value(an["target"], unit)))
        elif an.get("achievement") is not None:
            out.append(t["target_rate"].format(target=f.value(an["target"], unit), rate=f.pct(an["achievement"], 0)))
    return out


def _routine_section(doc: Any, svc: Any, ind: dict[str, Any], an: dict[str, Any], lang: str, f: Fmt, workdir: Path):
    """A routine monitoring indicator: reading, chart of the values to date, table of the periods."""
    t, rt = T[lang], routine.TEXT[lang]
    unit = ind["unit"]
    doc.add_paragraph(" ".join(routine.sentences(ind, an, lang, f)))
    done = [p for p in an["periods"] if p.get("to_date") is not None]
    if not done:
        return
    png = workdir / f"chart_{ind['id']}.png"
    svc.bridge.call(
        "chart",
        {
            "out": str(png),
            "labels": [p["period"] for p in done],
            "values": [p["to_date"] for p in done],
            "lows": [None for _ in done],
            "highs": [None for _ in done],
            "target": an.get("target"),
            "percent": unit == "percent",
            "title": "",
            "ylab": t["chart_ylab_percent"] if unit == "percent" else (ind.get("unit_label") or ""),
            "target_label": t["chart_target"],
            "decimal": "," if lang == "fr" else ".",
        },
    )
    doc.add_picture(str(png), width=Cm(15))
    cats: list[str] = []  # breakdowns are shown by the tracking report (J5)
    header = [
        rt["col_period"],
        rt["col_achieved"],
        *cats,
        rt["col_planned"],
        rt["col_to_date"],
        rt["col_planned_to_date"],
    ]
    rows = [
        [
            p["period"],
            f.value(p.get("achieved"), unit),
            *[f.value(p.get("by", {}).get(c), unit) for c in cats],
            f.value(p.get("planned"), unit),
            f.value(p.get("to_date"), unit),
            f.value(p.get("planned_to_date"), unit),
        ]
        for p in an["periods"]
    ]
    _table(doc, header, rows)
    if ind.get("source"):
        p = doc.add_paragraph()
        r1 = p.add_run(t["source"])
        r1.font.size = Pt(9)
        r1.font.color.rgb = MUTED
        r2 = p.add_run(ind["source"])
        r2.font.size = Pt(9)
        r2.font.color.rgb = MUTED


def generate(svc: Any, path: Path, lang: str, template: bytes | None = None) -> dict[str, Any]:
    t = T[lang]
    f = Fmt(lang)
    snap = svc.snapshot()
    project = snap["project"]
    nodes = {n["id"]: n for n in snap["framework"]}
    analyses = {ind["id"]: svc.indicator_analysis(ind["id"]) for ind in snap["indicators"]}

    def readable(column: str, code: str | None = None) -> str:
        """Readable label of a column or of one of its codes, from the first dataset that has one."""
        for ds in snap["datasets"]:
            labels = ds.get("labels") or {}
            found = (
                xlsform.pick(labels.get("values", {}).get(column, {}).get(code), lang)
                if code is not None
                else xlsform.pick(labels.get("columns", {}).get(column), lang)
            )
            if found:
                return found
        return code if code is not None else column

    anchor = None
    if template:
        # The organisation's own template: its styles, cover page, headers and footers are kept.
        import io

        doc = Document(io.BytesIO(template))
        _fill_placeholders(
            doc,
            {
                "{{projet}}": project["name"],
                "{{project}}": project["name"],
                "{{date}}": f_date(lang),
                "{{titre_rapport}}": t["subtitle"],
                "{{report_title}}": t["subtitle"],
            },
        )
        anchor = next((p for p in doc.paragraphs if any(k in p.text for k in PLACEHOLDERS_CONTENT)), None)
    else:
        doc = Document()
        _setup(doc)
    doc_body = doc.element.body
    # New content is inserted before the final sectPr (page setup): count without it.
    start = len([el for el in doc_body if not el.tag.endswith("}sectPr")])
    if not template:
        doc.add_paragraph(project["name"], style="Title")
        sub = doc.add_paragraph(t["subtitle"])
        sub.runs[0].font.size = Pt(13)
        sub.runs[0].font.color.rgb = MUTED
    gen = doc.add_paragraph(t["generated"].format(date=f_date(lang), version=__version__))
    gen.runs[0].font.size = Pt(9)
    gen.runs[0].font.color.rgb = MUTED

    content = report_content.load(svc.project)
    shown = [i for i in snap["indicators"] if report_content.indicator(content, i["id"])["on"]]
    workdir = Path(svc.bridge.workdir)
    number = [0]

    def numbered(title: str) -> str:
        number[0] += 1
        return f"{number[0]}. {title}"

    def summary_section() -> None:
        _heading(doc, numbered(t["summary"]), level=1)
        counts = {"achieved": 0, "on_track": 0, "late": 0, "unknown": 0}
        rows = []
        for ind in shown:
            an = analyses[ind["id"]]
            counts[an["status"]] += 1
            node = nodes.get(ind["node_id"], {})
            rows.append(
                [
                    f"{node.get('code', '')} {ind['name']}".strip(),
                    f.value(an["baseline"], ind["unit"]),
                    f.value(an["current"], ind["unit"]),
                    f.value(an["target"], ind["unit"]),
                    f.pct(an["achievement"], 0),
                    t["status"][an["status"]],
                ]
            )
        doc.add_paragraph(t["summary_text"].format(n=len(rows), **counts))
        _table(
            doc,
            [t["col_indicator"], t["col_baseline"], t["col_current"], t["col_target"], t["col_rate"], t["col_status"]],
            rows,
            [6.4, 2, 2.2, 1.8, 2, 2.2],
        )

    def results_section() -> None:
        _heading(doc, numbered(t["results"]), level=1)
        for node in snap["framework"]:
            inds = [i for i in shown if i["node_id"] == node["id"]]
            if not inds:
                continue
            label = frameworks.name(project["framework_model"], node["level"], lang)
            _heading(
                doc,
                f"{label} {node['code']} : {node['title']}"
                if lang == "fr" and node["code"]
                else f"{label} {node['code']}: {node['title']}"
                if node["code"]
                else f"{label}: {node['title']}",
                level=2,
            )
            for ind in inds:
                an = analyses[ind["id"]]
                parts = report_content.indicator(content, ind["id"])
                _heading(doc, ind["name"], level=3)
                if ind.get("definition") and parts["definition"]:
                    p = doc.add_paragraph()
                    p.add_run(t["definition"]).bold = True
                    p.add_run(ind["definition"])
                if an.get("source") == "routine":
                    _routine_section(doc, svc, ind, an, lang, f, workdir)
                    continue
                usable = [r for r in an["rounds"] if "error_key" not in r["result"]]
                if not usable:
                    doc.add_paragraph(t["no_data"])
                    continue
                if parts["reading"]:
                    doc.add_paragraph(" ".join(_narrative(ind, an, t, f)))
                # Chart
                png = workdir / f"chart_{ind['id']}.png"
                if parts["chart"]:
                    svc.bridge.call(
                        "chart",
                        {
                            "out": str(png),
                            "labels": [t["rounds"][r["round"]] for r in usable],
                            "values": [r["result"]["estimate"] for r in usable],
                            "lows": [r["result"].get("ci_low") for r in usable],
                            "highs": [r["result"].get("ci_high") for r in usable],
                            "target": an.get("target"),
                            "percent": ind["unit"] == "percent",
                            # Counts and ratios keep their own scale on the chart.
                            "title": "",
                            "ylab": t["chart_ylab_percent"]
                            if ind["unit"] == "percent"
                            else (ind.get("unit_label") or ""),
                            "target_label": t["chart_target"],
                            "decimal": "," if lang == "fr" else ".",
                        },
                    )
                    doc.add_picture(str(png), width=Cm(15))
                # Breakdown
                if parts["breakdown"] and ind.get("disaggregation") and any(r["result"].get("by") for r in usable):
                    by_col = ind["disaggregation"]
                    doc.add_paragraph(t["by"].format(column=readable(by_col))).runs[0].bold = True
                    groups = sorted({g["group"] for r in usable for g in r["result"].get("by", [])})
                    body = []
                    for g in groups:
                        line = [readable(by_col, str(g))]
                        for r in usable:
                            hit = next((x for x in r["result"].get("by", []) if x["group"] == g), None)
                            line.append(
                                f"{f.value(hit.get('estimate'), ind['unit'])} (n = {f.num(hit['n'], 0)})"
                                if hit and hit.get("estimate") is not None
                                else f.none
                            )
                        body.append(line)
                    _table(doc, [t["col_group"], *[t["rounds"][r["round"]] for r in usable]], body)
                if ind.get("source"):
                    p = doc.add_paragraph()
                    r1 = p.add_run(t["source"])
                    r1.font.size = Pt(9)
                    r1.font.color.rgb = MUTED
                    r2 = p.add_run(ind["source"])
                    r2.font.size = Pt(9)
                    r2.font.color.rgb = MUTED

    def tests_section() -> None:
        saved = [x for x in snap.get("tests") or [] if content["tests"].get(x["id"], True)]
        if saved:
            _heading(doc, numbered(t["tests_title"]), level=1)
            label = svc.labeller(lang)
            for spec in saved:
                try:
                    res = stattests.run(svc, spec)
                except Exception as exc:  # noqa: BLE001 - a broken saved test must not stop the report
                    _heading(doc, spec.get("title") or t["test_untitled"], level=2)
                    doc.add_paragraph(t["test_failed"].format(detail=str(exc)))
                    continue
                _heading(doc, spec.get("title") or t["test_untitled"], level=2)
                doc.add_paragraph(" ".join(stattests.conclusion(spec, res, lang, f, label)))
                if spec["question"] == "groups":
                    unit = "percent" if spec["kind"] == "proportion" else "mean"
                    _table(
                        doc,
                        [label(spec["group"]), t["col_value"], t["col_ci"], "n"],
                        [
                            [
                                label(spec["group"], g["group"]),
                                f.value(g.get("estimate"), unit),
                                f"{f.value(g.get('ci_low'), unit)} ; {f.value(g.get('ci_high'), unit)}",
                                f.num(g.get("n"), 0),
                            ]
                            for g in res.get("groups", [])
                        ],
                    )
                tname = stattests.TEXT[lang]["tests"].get(res.get("test_key"), res.get("test_key"))
                p = doc.add_paragraph()
                run_ = p.add_run(t["test_used"].format(test=tname, n=f.num(res.get("n"), 0)))
                run_.font.size = Pt(9)
                run_.font.color.rgb = MUTED

    def framework_section() -> None:
        _heading(doc, numbered(t["framework"]), level=1)
        fw_rows = []
        for node in snap["framework"]:
            names = "; ".join(i["name"] for i in snap["indicators"] if i["node_id"] == node["id"])
            fw_rows.append(
                [
                    node["code"] or "",
                    frameworks.name(project["framework_model"], node["level"], lang),
                    node["title"],
                    names,
                ]
            )
        if any(n.get("assumptions") for n in snap["framework"]):
            # Logframe column: assumptions and risks of each element.
            for row, node in zip(fw_rows, snap["framework"], strict=True):
                row.insert(3, node.get("assumptions") or "")
            header = [t["col_code"], t["col_level"], t["col_title"], t["col_assumptions"], t["col_indicators"]]
            _table(doc, header, fw_rows, [1.2, 2.2, 5.4, 4, 4])
        else:
            _table(
                doc, [t["col_code"], t["col_level"], t["col_title"], t["col_indicators"]], fw_rows, [1.4, 2, 7.8, 5.4]
            )

    def annex_data_section() -> None:
        _heading(doc, t["annex_data"], level=1)
        for ds in snap["datasets"]:
            _heading(doc, f"{ds['name']} ({t['rounds'][ds['round']]})", level=2)
            doc.add_paragraph(
                t["ds_line"].format(
                    file=ds["source_name"],
                    sheet=ds.get("sheet") or "CSV",
                    date=f_date(lang, ds["imported_at"][:10]),
                    rows=f.num(ds["rows"], 0),
                    clean=f.num(ds["clean_rows"], 0),
                )
            )
            doc.add_paragraph(t["design"].format(text=_design_text(ds["design"], t)))
            if ds["rules"] and content["journal"]:
                doc.add_paragraph(t["rules"]).runs[0].bold = True
                _table(
                    doc,
                    ["#", t["col_rule"], t["col_effect"], t["col_note"]],
                    [
                        [str(i), _rule_text(r, t, f), _effect_text(r, t), r.get("note") or ""]
                        for i, r in enumerate(ds["rules"], start=1)
                    ],
                    [0.8, 7, 3.6, 5.2],
                )

    def annex_methods_section() -> None:
        _heading(doc, t["annex_methods"], level=1)
        doc.add_paragraph(t["methods_intro"].format(effect=t["effect_names"]))
        used_methods, used_tests = set(), set()
        for an in analyses.values():
            for r in an["rounds"]:
                if "method_key" in r["result"]:
                    used_methods.add(r["result"]["method_key"])
            if an.get("comparison") and "test_key" in an["comparison"]:
                used_tests.add(an["comparison"]["test_key"])
        for key in sorted(used_methods):
            _bullet(doc, t["methods"][key])
        for key in sorted(used_tests):
            _bullet(doc, t["tests"][key])
        for how in sorted({a["aggregation"] for a in analyses.values() if a.get("source") == "routine"}):
            _bullet(doc, routine.TEXT[lang]["method"].format(how=routine.TEXT[lang]["how"][how]))
        doc.add_paragraph(t["achievement_def"])

    def sources_section() -> None:
        attributions = [ds["attribution"] for ds in snap["datasets"] if ds.get("attribution")]
        if attributions:
            _heading(doc, t["sources"], level=1)
            for a in dict.fromkeys(attributions):
                _bullet(doc, a)

    def analyses_section() -> None:
        _analyses_section(doc, svc, snap, content, lang, t, f, workdir, numbered)

    sections = {
        "summary": summary_section,
        "results": results_section,
        "analyses": analyses_section,
        "tests": tests_section,
        "framework": framework_section,
        "annex_data": annex_data_section,
        "annex_methods": annex_methods_section,
        "sources": sources_section,
    }
    for sec in content["sections"]:
        if sec["on"]:
            sections[sec["id"]]()

    if anchor is not None:
        # The sectPr (page setup) stays last in the body; the content moves to the placeholder.
        generated = [el for el in doc_body if not el.tag.endswith("}sectPr")][start:]
        _move_after(anchor, generated)
    if path.suffix.lower() != ".docx":
        path = path.with_suffix(".docx")
    doc.save(path)
    return {"path": str(path), "indicators": len(shown)}


def _analyses_section(
    doc: Any,
    svc: Any,
    snap: dict[str, Any],
    content: dict[str, Any],
    lang: str,
    t: dict[str, Any],
    f: Fmt,
    workdir: Path,
    numbered: Any,
) -> None:
    """Analyses chosen on the Analyses screen: reading, tables, charts, R script."""
    import base64

    items = [a for a in snap.get("analyses") or [] if report_content.analysis(content, a)["on"]]
    if not items:
        return
    _heading(doc, numbered(t["analyses_title"]), level=1)
    for a in items:
        parts = report_content.analysis(content, a)
        _heading(doc, free_analyses.title(a, lang), level=2)
        ds = next((d for d in snap["datasets"] if d["id"] == a.get("dataset_id")), None)
        if ds:
            p = doc.add_paragraph(t["analysis_data"].format(name=ds["name"], round=t["rounds"][ds["round"]]))
            p.runs[0].font.size = Pt(9)
            p.runs[0].font.color.rgb = MUTED
        if a.get("note"):
            doc.add_paragraph(a["note"])
        try:
            res = free_analyses.run(svc, a, lang)
        except Exception as exc:  # noqa: BLE001 - one broken analysis must not stop the report
            doc.add_paragraph(t["analysis_failed"].format(detail=str(exc)[:300]))
            continue
        if res.get("paused"):
            doc.add_paragraph(t["analysis_paused"])
            continue
        if res.get("error"):
            detail = res.get("message") or ", ".join(res.get("columns") or []) or res["error"]
            doc.add_paragraph(t["analysis_failed"].format(detail=detail[:300]))
            continue
        if "script_result" in res:
            out = res["script_result"]
            if parts["tables"] and out.get("output"):
                para = doc.add_paragraph()
                r = para.add_run(out["output"][:6000])
                r.font.name = "Consolas"
                r.font.size = Pt(8)
            if parts["tables"] and out.get("table"):
                tab = out["table"]
                _table(doc, tab["columns"], [[_script_cell(v, f) for v in row] for row in tab["rows"][:60]])
            if parts["charts"]:
                for i, b64 in enumerate(out.get("plots") or []):
                    png = workdir / f"an_{a['id']}_{i}.png"
                    png.write_bytes(base64.b64decode(b64))
                    doc.add_picture(str(png), width=Cm(15))
            if parts["script"]:
                _code(doc, a["code"])
            continue
        if parts["reading"] and res.get("reading"):
            doc.add_paragraph(" ".join(res["reading"]))
        if parts["tables"]:
            for tab in res.get("tables") or []:
                if tab.get("title"):
                    doc.add_paragraph(tab["title"]).runs[0].bold = True
                header = [c["label"] for c in tab["columns"]]
                body = [
                    [free_analyses.cell(v, c["fmt"], f) for v, c in zip(row, tab["columns"], strict=False)]
                    for row in tab["rows"][:80]
                ]
                _table(doc, header, body)
            for test in res.get("tests") or []:
                p = doc.add_paragraph()
                stat = f", F = {f.num(test['statistic'], 2)}" if test.get("statistic") is not None else ""
                run_ = p.add_run(
                    t["analysis_test"].format(test=test["label"], stat=stat, p=_p_text(test.get("p_value"), f))
                )
                run_.font.size = Pt(9)
                run_.font.color.rgb = MUTED
            for note in res.get("notes") or []:
                doc.add_paragraph(note).runs[0].font.size = Pt(9)
        if parts["charts"]:
            for i, b64 in enumerate(res.get("charts") or []):
                png = workdir / f"an_{a['id']}_{i}.png"
                png.write_bytes(base64.b64decode(b64))
                doc.add_picture(str(png), width=Cm(15))
        if parts["script"] and res.get("script"):
            _code(doc, res["script"])


def _script_cell(v: str | None, f: Fmt) -> str:
    """A cell of a table returned by an R script: numbers written as in the report."""
    if v is None:
        return ""
    try:
        x = float(v)
    except ValueError:
        return v
    return free_analyses.cell(x, "int" if x.is_integer() else "num", f)


def _p_text(p: float | None, f: Fmt) -> str:
    if p is None:
        return "p " + f.none
    text = free_analyses.cell(p, "p", f)
    return f"p {text}" if text.startswith("<") else f"p = {text}"


def _code(doc: Any, code: str) -> None:
    para = doc.add_paragraph()
    r = para.add_run(code[:8000])
    r.font.name = "Consolas"
    r.font.size = Pt(8)


def f_date(lang: str, iso: str | None = None) -> str:
    d = date.fromisoformat(iso) if iso else date.today()
    if lang == "fr":
        months = [
            "janvier",
            "février",
            "mars",
            "avril",
            "mai",
            "juin",
            "juillet",
            "août",
            "septembre",
            "octobre",
            "novembre",
            "décembre",
        ]
        return f"{d.day} {months[d.month - 1]} {d.year}"
    months = [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ]
    return f"{d.day} {months[d.month - 1]} {d.year}"
