/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openRecord } from "@ems/../tests/tours/erasmus_path_helpers";
import { checkActions, clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Issue #1048 - the money of a project: its three cards, the short expense dialog and the partner's
// payment. Seeded by tests/test_erasmus_project_money.py (TestErasmusProjectMoneyTour): the example of
// the issue, 100,000 € with 20,000 € for the partner.

const MONEY = ".o_form_view .o_ems_money_tiles";
const card = (name, text, content) => ({ trigger: `${MONEY} div[name='${name}'] .o_ems_money_number:contains('${text}')`, content });
const addExpense = (look) => `${MONEY} div[name='support_card'] button.o_ems_path_${look}[name='action_add_support_expense']`;

registry.category("web_tour.tours").add("ems_erasmus_project_money_team", {
    test: true,
    steps: () => [
        card("grants_card", "0", "Nothing is left for grants"),
        card("support_card", "7,000", "The support left"),
        card("account_card", "10,000", "What there is in the account"),
        {
            trigger: ".o_form_view .o_ems_path_now .o_ems_path_primary[name='action_add_agreement']",
            content: "The step has its own main button",
        },
        {
            trigger: addExpense("secondary"),
            content: "so this one is white",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='project_id'] input:value('2019-VET · 7,000')",
            content: "The dialog says what the project has left",
        },
        {
            trigger: ".modal .o_field_widget[name='concept'] input",
            content: "What it is",
            run: "edit Tour fair",
        },
        {
            trigger: ".modal .o_field_widget[name='amount'] input",
            content: "Too much",
            run: "edit 7001 && press Tab",
        },
        {
            trigger: ".modal .alert-warning .o_field_widget[name='support_excess']:contains('1.00')",
            content: "It warns",
        },
        {
            trigger: ".modal .o_field_widget[name='amount'] input",
            content: "The right amount",
            run: "edit 300 && press Tab",
        },
        {
            trigger: ".modal:not(:has(.alert-warning:visible)) .modal-footer button[special='save'], .modal:not(:has(.alert-warning:visible)) .modal-footer .btn-primary",
            content: "Save",
            run: "click",
        },
        card("support_card", "6,700", "The support left is lower at once"),
        card("account_card", "10,000", "and the account is not, until it is paid"),
        {
            trigger: ".o_form_view details[name='movements'] > summary",
            content: "The movements",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_money_table tr:contains('Tour fair') .o_ems_money_to_pay",
            content: "say who pays it",
        },
        {
            trigger: ".o_form_view div[name='partners_card'] button[name='action_add_partner_payment']",
            content: "Pay the partner",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='amount'] input:value('5,000.00')",
            content: "What is left of its part",
        },
        {
            trigger: ".modal .modal-footer .btn-primary",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view div[name='partners_card']:not(:has(button[name='action_add_partner_payment'])) .o_ems_money_why:contains('5,000')",
            content: "Everything is asked for: no button left",
        },
        openRecord(),
        {
            trigger: ".o_form_view .o_field_widget[name='partner_share_ids'] .o_data_row td[name='name']:contains('Institut Soci')",
            content: "The partners are in the Economy tab",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='partner_payment_ids'] .o_data_row:has(.text-bg-warning) button[name='get_formview_action']",
            content: "Open the payment",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_statusbar .o_arrow_button_current[data-value='to_pay']",
            content: "It is to pay: the team does not pay it",
        },
        {
            trigger: ".o_form_view:not(:has(button[name='action_register_transfer'])):not(:has(.o_ems_actions_toggle))",
            content: "with no action of the Secretary",
        },
    ],
});

registry.category("web_tour.tours").add("ems_erasmus_project_money_secretary", {
    test: true,
    steps: () => [
        ...clickAction("action_register_transfer", "The Secretary pays the partner"),
        {
            trigger: ".modal .o_field_widget[name='partner_payment_ids'] .o_data_row td[name='share_id']:contains('Institut Soci')",
            content: "The wizard lists it",
        },
        {
            trigger: ".modal .o_field_widget[name='reference'] input",
            content: "The bank's reference",
            run: "edit TR-PARTNER",
        },
        {
            trigger: ".modal-footer button[name='action_confirm']",
            content: "Register the transfer",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_statusbar .o_arrow_button_current[data-value='paid']",
            content: "Paid",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='transfer_reference']:contains('TR-PARTNER')",
            content: "with its reference",
        },
    ],
});

// The list: the closed project shows while it has support left, and its state is a word.
registry.category("web_tour.tours").add("ems_erasmus_project_money_list", {
    test: true,
    steps: () => [
        {
            trigger: ".o_control_panel .o_switch_view.o_list",
            content: "The list, the second view (issue #1056)",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:has(td[name='project_state']:contains('Under way')):has(td[name='display_name']:contains('2019-HED'))",
            content: "An open project",
        },
        {
            trigger: ".o_list_view .o_data_row:has(td[name='project_state']:contains('Closed')):has(td[name='support_balance']:contains('13,000')):has(td[name='account_amount']:contains('13,000')) td[name='display_name']:contains('2019-VET')",
            content: "The closed one, with its support left",
            run: "click",
        },
        card("support_card", "13,000", "The same figure on its form"),
        {
            trigger: ".o_form_view:not(:has(.o_ems_path_now)) .o_ems_project_tag:contains('Closed')",
            content: "It is closed, with no step",
        },
        ...checkActions({ offered: ["action_open_reopen_wizard"], notOffered: ["action_open_balance_wizard"] }, "Only what a closed project admits"),
        {
            trigger: addExpense("primary"),
            content: "Its only button is the main one",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='project_id'] input:value('2019-VET (closed) · 13,000')",
            content: "It is offered although closed",
        },
        {
            trigger: ".modal .modal-footer .btn-secondary",
            content: "Not now",
            run: "click",
        },
        {
            trigger: ".o_form_view:not(:has(.o_form_dirty)) .o_ems_money_tiles",
            content: "Back on the project",
        },
    ],
});

// On a phone the cards go one below the other, and no amount is cut.
registry.category("web_tour.tours").add("ems_erasmus_project_money_phone", {
    test: true,
    steps: () => [
        {
            trigger: `${MONEY} .o_ems_money_number`,
            content: "Three cards in one column",
            run() {
                const tiles = [...this.anchor.closest(".o_ems_money_tiles").children];
                const columns = new Set(tiles.map((tile) => Math.round(tile.getBoundingClientRect().left)));
                const cut = tiles.filter((tile) => tile.scrollWidth > tile.clientWidth + 1 || tile.getBoundingClientRect().right > window.innerWidth);
                if (tiles.length !== 3 || columns.size !== 1 || cut.length) {
                    throw new Error(`${tiles.length} cards, ${columns.size} columns, ${cut.length} cut`);
                }
            },
        },
        {
            trigger: addExpense("primary"),
            content: "The Secretary registers an expense too",
        },
    ],
});

// On a phone the list opens as cards, where every amount fits.
registry.category("web_tour.tours").add("ems_erasmus_project_money_phone_list", {
    test: true,
    steps: () => [
        {
            trigger: ".o_kanban_view .o_kanban_group:contains('Finished') .o_kanban_load_more button",
            content: "The closed ones are folded (issue #1056)",
            run: "click",
        },
        {
            trigger: ".o_kanban_view .o_kanban_record:contains('2019-VET'):contains('13,000')",
            content: "The closed project, with its support left",
            run: "click",
        },
        card("account_card", "13,000", "opens its form"),
    ],
});
