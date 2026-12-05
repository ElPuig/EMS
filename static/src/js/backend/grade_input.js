/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";

// What a teacher types in a grade cell, shared by the session's grade matrix and the tutors' view.
// A number from 0 to 10 (rounded, comma or dot), empty to clear it. Whether the grade is provisional
// is never typed: the whole outcome column is ticked on the session (issue #931).

// {score, is_scored} for the typed text, or null when it is not a grade.
export function parseGradeInput(raw) {
    const value = (raw || "").trim().replace(",", ".");
    if (value === "") {
        return { score: 0, is_scored: false };
    }
    const parsed = Math.round(parseFloat(value));
    if (Number.isNaN(parsed)) {
        return null;
    }
    return { score: Math.max(0, Math.min(10, parsed)), is_scored: true };
}

// The text a cell shows: "6", "6*" when provisional, "" when empty.
export function formatGradeInput(score, isScored, isProvisional) {
    if (!isScored) {
        return "";
    }
    return isProvisional ? `${score}*` : String(score);
}

export const SECOND_SITTING = "4";

// What both grids show in a grade cell with no grade (issue #934): still pending, or, for an outcome
// of the second sitting and the grades that come from it, not sat.
export function missingGradeLabel(didNotSit = false) {
    return didNotSit ? _t("Did not sit") : _t("Pending");
}

// Learning outcomes' acronyms in natural order, RA2 before RA10 (issue #934).
export function compareAcronyms(a, b) {
    return (a || "").localeCompare(b || "", undefined, { numeric: true });
}
