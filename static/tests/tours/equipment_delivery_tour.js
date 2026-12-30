/** @odoo-module **/

import { registry } from "@web/core/registry";
import { clickAction, loneAction } from "@ems/../tests/tours/actions_dropdown_helpers";

const scan = (code) => [
    { trigger: ".o_ems_equipment_scan input", content: `Type ${code}`, run: `edit ${code}` },
    { trigger: ".o_ems_equipment_scan .o_ems_scan_read", content: "Read it", run: "click" },
];

/** A photo of the label of a box as a phone takes it: turned, on something dark, with every code. */
async function photoOfLabel(serial, mac) {
    const label = document.createElement("canvas");
    [label.width, label.height] = [1000, 900];
    const context = label.getContext("2d");
    context.fillStyle = "white";
    context.fillRect(0, 0, 1000, 900);
    const codes = [`S${serial}`, `1S83LGS08E00${serial}`, serial.slice(2), mac];
    for (const [index, code] of codes.entries()) {
        const image = new Image();
        image.src = `/report/barcode/Code128/${code}?width=700&height=100`;
        await image.decode();
        context.drawImage(image, 100, 60 + index * 200);
    }
    const photo = document.createElement("canvas");
    [photo.width, photo.height] = [1100, 1400];
    const turned = photo.getContext("2d");
    turned.fillStyle = "#7a1420";
    turned.fillRect(0, 0, 1100, 1400);
    turned.translate(550, 700);
    turned.rotate(-Math.PI / 2 + 0.03);
    turned.drawImage(label, -500, -450);
    const blob = await new Promise((resolve) => photo.toBlob(resolve, "image/jpeg", 0.85));
    return new File([blob], `${serial}.jpg`, { type: "image/jpeg" });
}

const choosePhotos = (content, makeFiles) => ({
    trigger: ".o_ems_equipment_scan:has(.o_ems_scan_photo:enabled)",
    content,
    run: async ({ anchor }) => {
        const transfer = new DataTransfer();
        for (const file of await makeFiles()) {
            transfer.items.add(file);
        }
        const input = anchor.querySelector("input[type='file']");
        input.files = transfer.files;
        input.dispatchEvent(new Event("change", { bubbles: true }));
    },
});

const newDeliveryNote = (number) => [
    { trigger: ".o_list_button_add", run: "click" },
    { trigger: ".o_field_widget[name='number'] input", run: `edit ${number}` },
    { trigger: ".o_form_button_save", run: "click" },
    { trigger: ".o_form_view .o_form_saved" },
    ...clickAction("action_add_serials"),
    { trigger: ".modal .o_field_widget[name='serials'] textarea", run: "edit TDTOUR01 TDTOUR02" },
    { trigger: ".modal button[name='action_confirm']", run: "click" },
    { trigger: "body:not(:has(.modal)) .o_data_row:contains('TDTOUR02'):contains('Received')" },
];

// A manager writes down a delivery note, reads the labels of what has arrived (a typing mistake of the
// note and one it does not list included) and prepares the documents of one laptop for a claim.
registry.category("web_tour.tours").add("ems_equipment_delivery", {
    test: true,
    url: "/odoo/action-ems.action_equipment_delivery",
    steps: () => [
        ...newDeliveryNote("TOUR-1"),
        ...clickAction("action_open_register"),
        { trigger: ".o_searchview_facet:contains('TOUR-1')", content: "Only those of this delivery note" },
        ...scan("STDTOUR01"),
        { trigger: ".o_ems_equipment_scan .alert-success:contains('TDTOUR01')" },
        { trigger: ".o_list_view:not(:has(.o_data_row:contains('TDTOUR01'))) .o_data_row:contains('TDTOUR02')" },
        ...scan("TDTOUR0X"),
        { trigger: ".o_ems_scan_option:contains('TDTOUR02')", run: "click" },
        { trigger: ".o_ems_equipment_scan .alert-success:contains('TDTOUR0X')" },
        { trigger: ".o_list_view:not(:has(.o_data_row:contains('TDTOUR')))" },
        ...scan("TDTOUR99"),
        { trigger: ".o_ems_scan_option:contains('without a delivery note')", run: "click" },
        { trigger: ".o_ems_equipment_scan .alert-success:contains('TDTOUR99')" },
        { trigger: ".o_menu_sections [data-menu-xmlid='ems.menu_equipment_section_configuration']", run: "click" },
        { trigger: ".dropdown-item[data-menu-xmlid='ems.menu_equipment_configure']", run: "click" },
        { trigger: ".o_data_row:contains('TDTOUR01'):contains('Write its addresses') td[name='serial']", run: "click" },
        { trigger: ".o_form_view .o_field_widget[name='serial'] input:value('TDTOUR01')" },
        { trigger: ".o_field_widget[name='audience'] select", run: "selectByLabel Students" },
        { trigger: ".o_field_widget[name='vpn_ip'] input", run: "edit 198.51.100.91" },
        { trigger: ".o_field_widget[name='lan_ip'] input", run: "edit 192.0.2.91" },
        { trigger: ".o_field_widget[name='guest_user'] input", run: "click" },
        { trigger: ".o_form_button_save", run: "click" },
        { trigger: ".o_form_view .o_form_saved" },
        ...clickAction("action_configured"),
        { trigger: ".modal-footer button:contains('It is configured')", content: "Ansible has prepared it", run: "click" },
        { trigger: ".o_arrow_button_current:contains('Available')" },
        { trigger: ".o_menu_sections [data-menu-xmlid='ems.menu_equipment_section_inventory']", run: "click" },
        { trigger: ".dropdown-item[data-menu-xmlid='ems.menu_equipment_list']", run: "click" },
        { trigger: ".o_list_view .o_data_row:contains('TDTOUR01'):contains('Available') td[name='serial']", run: "click" },
        { trigger: ".o_form_view .nav-link[name='deliveries']", run: "click" },
        { trigger: ".o_field_widget[name='delivery_line_ids'] .o_data_row:contains('TOUR-1')" },
        ...clickAction("action_claim_documents"),
        { trigger: ".modal .alert-warning:contains('TDTOUR01')", content: "The delivery note has no file yet" },
        { trigger: ".modal .btn-close", run: "click" },
        { trigger: "body:not(:has(.modal))" },
    ],
});

// The secretariat writes down delivery notes, but does not register equipment.
registry.category("web_tour.tours").add("ems_equipment_delivery_secretary", {
    test: true,
    url: "/odoo/action-ems.action_equipment_delivery",
    steps: () => [
        ...newDeliveryNote("TOUR-2"),
        loneAction("action_add_serials", "Registering is not offered"),
        { trigger: ".o_menu_sections:not(:has([data-menu-xmlid='ems.menu_equipment_section_configuration'])) [data-menu-xmlid='ems.menu_equipment_section_reception']", run: "click" },
        { trigger: ".o-dropdown--menu:not(:has([data-menu-xmlid='ems.menu_equipment_register'])) [data-menu-xmlid='ems.menu_equipment_delivery']" },
    ],
});

// The same without a barcode reader: with photos of the labels.
registry.category("web_tour.tours").add("ems_equipment_delivery_photo", {
    test: true,
    url: "/odoo/action-ems.action_equipment_delivery",
    steps: () => [
        { trigger: ".o_list_button_add", run: "click" },
        { trigger: ".o_field_widget[name='number'] input", run: "edit TOUR-3" },
        { trigger: ".o_form_button_save", run: "click" },
        { trigger: ".o_form_view .o_form_saved" },
        ...clickAction("action_add_serials"),
        { trigger: ".modal .o_field_widget[name='serials'] textarea", run: "edit TDPHOT01 TDPHOT02" },
        { trigger: ".modal button[name='action_confirm']", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_data_row:contains('TDPHOT02'):contains('Received')" },
        ...clickAction("action_open_register"),
        { trigger: ".o_searchview_facet:contains('TOUR-3')" },
        choosePhotos("Three photos at once", async () => [
            await photoOfLabel("TDPHOT01", "C895CE000001"),
            await photoOfLabel("TDPHOT99", "C895CE000099"),
            await photoOfLabel("TDPHOT02", "C895CE000002"),
        ]),
        { trigger: ".o_ems_equipment_scan .alert-success:contains('TDPHOT01')" },
        { trigger: ".o_ems_equipment_scan .alert-warning:contains('TDPHOT99') .o_ems_scan_option", run: "click" },
        { trigger: ".o_ems_equipment_scan .alert-success:contains('TDPHOT99')" },
        { trigger: ".o_ems_equipment_scan .alert-success:contains('TDPHOT02')", content: "The other answers stay" },
        choosePhotos("Something that is not a photo", () => [new File(["no"], "note.txt", { type: "text/plain" })]),
        { trigger: ".o_ems_equipment_scan .alert-danger:contains('note.txt')" },
    ],
});
