/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";

// What a teacher types in a grade cell, shared by the session's grade matrix and the tutors' view.
// A number from 0 to 10 (rounded, comma or dot), empty to clear it. Whether the grade is provisional
// is never typed: the whole outcome column is ticked on the session (issue #931).

// {score, is_scored, is_pdac} for the typed text, or null when it is not a grade. "P" or "PDAC" is
// the loss of the right to continuous assessment (issue #934), which counts as a 1.
export function parseGradeInput(raw) {
    const value = (raw || "").trim().replace(",", ".");
    if (value === "") {
        return { score: 0, is_scored: false, is_pdac: false };
    }
    if (/^p(dac)?$/i.test(value)) {
        return { score: 1, is_scored: true, is_pdac: true };
    }
    const number = Number(value);
    if (Number.isNaN(number)) {
        return null;
    }
    return { score: Math.max(0, Math.min(10, Math.round(number))), is_scored: true, is_pdac: false };
}

// The text a cell shows: "6", "6*" when provisional, "PDAC", "" when empty.
export function formatGradeInput(score, isScored, isProvisional, isPdac) {
    if (!isScored) {
        return "";
    }
    if (isPdac) {
        return "PDAC";
    }
    return isProvisional ? `${score}*` : String(score);
}

export function pdacTitle() {
    return _t("Loss of the right to continuous assessment");
}

// The keys that open a cell's edit box with what was typed.
export const GRADE_KEYS = /^[0-9pP]$/;

export const SECOND_SITTING = "4";

// What both grids show in a grade cell with no grade (issue #934): still pending, or, for an outcome
// of the second sitting and the grades that come from it, not sat.
export function missingGradeLabel(didNotSit = false) {
    return didNotSit ? _t("Did not sit") : _t("Pending");
}

// A subject whose convalidation is requested and still to be resolved (issue #1091): the server keeps
// the grades typed before and refuses new ones, and both grids show this instead of every grade.
export function requestedLabel() {
    return _t("VR");
}

export function requestedTitle() {
    return _t("Convalidation requested and pending resolution");
}

export const REQUESTED_CELL = Object.freeze({
    score: 0, is_scored: false, is_provisional: false, is_pdac: false, disabled: false, locked: true, requested: true,
});

// A centre or final grade that cannot be computed yet; a convalidated subject has its own display.
// `subject` holds the grade subject line's values.
export function isCentreMissing(subject, overridden) {
    return !subject.is_convalidated && !subject.convalidation_requested && !overridden && !subject.internal_is_scored;
}

// Convalidated with nothing left to grade: not one whose work placement was left out (issue #1079).
export function isFullyConvalidated(subject) {
    return subject.is_convalidated && !subject.convalidated_without_em;
}

// Convalidated, and so with no grade to enter in this column: its placement may still be one.
export function isCellConvalidated(subject, isExternal) {
    return isExternal ? isFullyConvalidated(subject) : subject.is_convalidated;
}

// The grade of a learning outcome convalidated with its subject (issue #1079), as a cell nobody can edit;
// null for the ones graded in the evaluation. Json keys are strings.
export function convalidatedCell(subject, outcomeId) {
    const score = subject?.convalidated_without_em && subject.convalidated_outcomes?.[outcomeId];
    return score ? { score, is_scored: true, is_provisional: false, is_pdac: false, disabled: false, locked: true } : null;
}

// The final grade of a convalidated subject, marked as such: it is a resolution, not an evaluation.
// Convalidated without a grade, it is the mark alone; waiting for the work placement, pending
// qualification.
export function convalidatedFinal(subject, format) {
    if (!isFullyConvalidated(subject) && !subject.has_final) {
        return `${_t("PQ")} ${_t("CV")}`;
    }
    return subject.final_score ? `${format(subject.final_score)} ${_t("CV")}` : _t("CV");
}

// A final grade still to come; a second sitting not sat has its own: "NP".
export function isFinalMissing(subject) {
    return !isFullyConvalidated(subject) && !subject.convalidation_requested && !subject.is_not_sat && !subject.has_final;
}

// What the final column reads for a second sitting with nothing sat (Esfera's code).
export const NOT_SAT_FINAL = "NP";

// Learning outcomes' acronyms in natural order, RA2 before RA10 (issue #934).
export function compareAcronyms(a, b) {
    return (a || "").localeCompare(b || "", undefined, { numeric: true });
}
