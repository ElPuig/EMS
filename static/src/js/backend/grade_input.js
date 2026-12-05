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

// What both grids show in a learning outcome's cell while it has no grade (issue #934).
export function pendingGradeLabel() {
    return _t("Pending");
}
