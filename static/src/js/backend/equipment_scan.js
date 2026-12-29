/** @odoo-module **/

// Reads the label of a piece of equipment in any of its three ways (issue #1082): typed by hand, with
// a barcode reader (a keyboard that ends with Enter) or with the camera of the phone. The code goes to
// the record's own `ems_scan(code)`, which answers an action to open or a message to show; the server
// decides what a label means (ems.equipment._ems_find_by_label).
import { Component, useRef, useState } from "@odoo/owl";
import { scanBarcode } from "@web/core/barcode/barcode_dialog";
import { isBarcodeScannerSupported } from "@web/core/barcode/barcode_video_scanner";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useAutofocus, useBus, useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

export class EquipmentScan extends Component {
    static template = "ems.EquipmentScan";
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.input = useRef("autofocus");
        useAutofocus();
        this.state = useState({ code: "", message: "", type: "info", busy: false });
        this.cameraSupported = isBarcodeScannerSupported();
        // A reader used while the cursor is somewhere else on the screen.
        const barcode = useService("barcode");
        useBus(barcode.bus, "barcode_scanned", (ev) => this.read(ev.detail.barcode));
    }

    get placeholder() {
        return _t("Serial number");
    }

    onKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            ev.stopPropagation();
            this.read(this.state.code);
        }
    }

    async onCamera() {
        let code;
        try {
            code = await scanBarcode(this.env);
        } catch (error) {
            this.state.type = "danger";
            this.state.message = error.message;
            return;
        }
        await this.read(code);
    }

    async read(code) {
        code = (code || "").trim();
        if (!code || this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const { record } = this.props;
            if (!(await record.save())) {
                return;
            }
            const answer = await this.orm.call(record.resModel, "ems_scan", [[record.resId], code]);
            this.state.code = "";
            if (answer.res_model) {
                await this.action.doAction(answer);
                return;
            }
            this.state.type = answer.type;
            this.state.message = answer.message;
            await record.load();
        } finally {
            this.state.busy = false;
            this.input.el?.focus();
        }
    }
}

registry.category("view_widgets").add("ems_equipment_scan", { component: EquipmentScan });
