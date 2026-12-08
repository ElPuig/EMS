/** @odoo-module **/

// Writing the grades typed in a grid, shared by the session's grade matrix and the tutors' view.
// The server writes nothing when somebody else changed one of those cells since the grid was loaded
// (a subject's co-teachers share its session, issue #917): the user sees what would be overwritten
// and decides.
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";

// True once written; false when the user keeps editing instead of overwriting. `kwargs` carries what
// a grid writes besides the grades (the tutors' view: the board's comments, issue #898).
export async function applyGradeChanges(orm, dialog, args, loaded, kwargs = {}) {
    const result = await orm.call("ems.grade_session", "apply_grade_changes", args, { ...kwargs, loaded });
    if (!result.conflicts) {
        return true;
    }
    const list = result.conflicts
        .map((conflict) => _t("%(student)s - %(column)s: theirs %(theirs)s, yours %(yours)s", conflict))
        .join("\n");
    const overwrite = await new Promise((resolve) => {
        dialog.add(
            ConfirmationDialog,
            {
                title: _t("Somebody else changed these grades"),
                body: _t("Nothing has been saved yet.\n\n%(list)s", { list }),
                confirmLabel: _t("Overwrite with mine"),
                confirm: () => resolve(true),
                cancelLabel: _t("Cancel"),
                cancel: () => resolve(false),
            },
            { onClose: () => resolve(false) }
        );
    });
    if (overwrite) {
        await orm.call("ems.grade_session", "apply_grade_changes", args, kwargs);
    }
    return overwrite;
}
