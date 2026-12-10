/** @odoo-module **/

import { onMounted, onPatched, useSubEnv } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

const ANALYSIS_FIELDS = ["analysis_results", "analysis_improvements", "analysis_planning", "analysis_harmonization"];

/**
 * The grade session's form (issue #878). Its grade matrix keeps the teacher's edits in a buffer of
 * its own until they are saved, so the record itself never looks dirty: Odoo's pager would move
 * to the next session and drop them without a word. The matrix registers its leave check here
 * (env.gradeMatrixLeaveGuard), and the pager asks it first, with the same dialog as leaving the
 * screen. Embedded in the evaluation screen (issue #958), whose own pager asks it the same way: it
 * passes the guard object in as the prop `leaveGuard`.
 */
export class GradeSubjectFormController extends FormController {
    static props = { ...FormController.props, leaveGuard: { type: Object, optional: true } };

    setup() {
        super.setup();
        this.gradeMatrixLeaveGuard = this.props.leaveGuard || { check: null };
        useSubEnv({ gradeMatrixLeaveGuard: this.gradeMatrixLeaveGuard });
        this.analysisOrm = useService("orm");
        this.analysisDialog = useService("dialog");
        // Embedded without a control panel, the form shows no save button of its own: the evaluation
        // screen draws one from this (the guard is its reactive state).
        const guard = this.gradeMatrixLeaveGuard;
        const publish = () => {
            guard.dirty = !!this.model.root && this.model.root.dirty;
            guard.save = () => this.model.root.save();
            // What a form button does when its dialog closes (the screen's own actions, issue #961).
            guard.reload = () => this.model.load();
        };
        onMounted(publish);
        onPatched(publish);
    }

    // A subject's teachers share the session (issue #917): a text somebody else wrote since this
    // form was loaded is never overwritten. The save is refused and what was typed stays.
    async onWillSaveRecord(record, changes) {
        const names = ANALYSIS_FIELDS.filter((name) => name in changes);
        if (record.resId && names.length) {
            const pick = (source) => Object.fromEntries(names.map((name) => [name, source[name] || ""]));
            const conflict = await this.analysisOrm.call("ems.grade_subject", "ems_analysis_conflict",
                [[record.resId], pick(record._values), pick(changes)]);
            if (conflict) {
                this.analysisDialog.add(AlertDialog, { title: _t("Evaluation analysis not saved"), body: conflict });
                return false;
            }
        }
        return super.onWillSaveRecord(record, changes);
    }

    // An action of the form (the spreadsheet's download and upload, issue #961) works on what is saved:
    // the grid's pending grades are written first, as when leaving the screen.
    async beforeExecuteActionButton(clickParams) {
        const check = this.gradeMatrixLeaveGuard.check;
        if (check && (await check()) === false) {
            return false;
        }
        return super.beforeExecuteActionButton(clickParams);
    }

    async onPagerUpdate(params) {
        const check = this.gradeMatrixLeaveGuard.check;
        if (check && (await check()) === false) {
            return;
        }
        return super.onPagerUpdate(params);
    }
}

registry.category("views").add("ems_grade_subject_form", {
    ...formView,
    Controller: GradeSubjectFormController,
});
