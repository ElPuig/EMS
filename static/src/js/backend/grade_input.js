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

// A centre or final grade that cannot be computed yet; a convalidated subject has its own display.
// `subject` holds the grade subject line's values.
export function isCentreMissing(subject, overridden) {
    return !subject.is_convalidated && !overridden && !subject.internal_is_scored;
}

export function isFinalMissing(subject) {
    return !subject.is_convalidated && !subject.has_final;
}

// With a centre grade, only the work placement is missing from the final one: that is pending.
export function missingFinalLabel(subject, secondSitting) {
    return missingGradeLabel(secondSitting && !subject.internal_is_scored);
}

// Learning outcomes' acronyms in natural order, RA2 before RA10 (issue #934).
export function compareAcronyms(a, b) {
    return (a || "").localeCompare(b || "", undefined, { numeric: true });
}
