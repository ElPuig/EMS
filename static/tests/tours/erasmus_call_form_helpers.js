/** @odoo-module **/

// Shared by every tour reading a call's form (issue #1065): its tabs, buttons, steps and history
// live in folded blocks, and a closed <details> renders nothing visible, so a tour opens it first.
// It sets `open` instead of clicking the summary, which would close it if it were already open.

export const CONFIG = "o_ems_call_config";
export const APPLICATIONS = "o_ems_call_applications";
export const HISTORY = "o_ems_call_history";
export const ALL_STEPS = "o_ems_call_all_steps";
// The folded blocks of an application's form.
export const ANSWERS = "o_ems_fold_answers";
export const CONDUCT = "o_ems_fold_conduct";
export const SCORING = "o_ems_fold_scoring";
export const STAFF_SCORING = "o_ems_fold_staff_scoring";

export function openFold(fold, content = "Open the folded block") {
    return {
        trigger: `.o_form_view details.${fold} > summary`,
        content,
        run() {
            this.anchor.closest("details").open = true;
        },
    };
}
