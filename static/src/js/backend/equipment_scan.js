/** @odoo-module **/

// Reads the label of a piece of equipment in any of its four ways (issue #1082): typed by hand, with
// a barcode reader (a keyboard that ends with Enter), with the camera of the phone or from a photo of
// the label. A code goes to the model's own `ems_scan(code)` and those of a photo, to
// `ems_scan_photo(codes)`; the server decides what a label means and answers as described in
// ems.equipment.scan_mixin.
import { Component, useRef, useState } from "@odoo/owl";
import { scanBarcode } from "@web/core/barcode/barcode_dialog";
import { isBarcodeScannerSupported } from "@web/core/barcode/barcode_video_scanner";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useAutofocus, useBus, useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { readLabelPhoto, reducePhoto } from "@ems/js/backend/label_photo";

export class EquipmentScan extends Component {
    static template = "ems.EquipmentScan";
    static props = {
        resModel: String,
        getIds: { type: Function, optional: true },
        // Before asking the server; false when it cannot go on.
        save: { type: Function, optional: true },
        // After the server has answered, with its answers.
        reload: Function,
    };
    static defaultProps = { getIds: () => [], save: () => true };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.input = useRef("autofocus");
        useAutofocus();
        this.fileInput = useRef("photo");
        // Those of the server, each with the `photo` it was read from.
        this.state = useState({ code: "", answers: [], busy: false });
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
            this.state.answers = [{ type: "danger", message: error.message }];
            return;
        }
        await this.read(code);
    }

    async read(code) {
        code = (code || "").trim();
        if (code) {
            await this.send(async () => [await this.ask("ems_scan", [code])]);
        }
    }

    async onPhotos(ev) {
        const files = [...ev.target.files];
        // The same photo can be chosen again.
        ev.target.value = "";
        await this.send(async () => {
            const answers = [];
            for (const photo of files) {
                try {
                    const codes = await readLabelPhoto(photo);
                    const read = await this.ask("ems_scan_photo", [codes]);
                    answers.push(...read.map((answer) => ({ ...answer, photo })));
                    await this.storePhoto(photo, read);
                } catch (error) {
                    if (error.name !== "LabelPhotoError") {
                        throw error;
                    }
                    answers.push({ type: "danger", message: _t("%s cannot be opened as a photo.", photo.name) });
                }
            }
            return answers;
        });
    }

    /** What the user chooses among what an answer offers. The other answers stay. */
    async onOption(answer, option) {
        const position = this.state.answers.indexOf(answer);
        await this.send(async () => {
            const result = { ...(await this.ask(option.method, option.args)), photo: answer.photo };
            await this.storePhoto(answer.photo, [result]);
            const options = answer.several ? answer.options.filter((other) => other !== option) : [];
            const answers = [...this.state.answers];
            answers.splice(position, 1, result, ...(options.length ? [{ ...answer, options }] : []));
            return answers;
        });
    }

    /** A photo is only uploaded when it is the one of an equipment, to be kept with it. */
    async storePhoto(photo, answers) {
        const ids = answers.map((answer) => answer.photo_for).filter(Boolean);
        if (photo && ids.length) {
            await this.orm.call("ems.equipment", "ems_store_label_photo", [ids, await reducePhoto(photo)]);
        }
    }

    ask(method, args) {
        return this.orm.call(this.props.resModel, method, [this.props.getIds(), ...args]);
    }

    /** `ask()` gives the answers of the server: an action to open or messages to show. */
    async send(ask) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            if (!(await this.props.save())) {
                return;
            }
            const answers = await ask();
            this.state.code = "";
            const action = answers.find((answer) => answer.res_model);
            if (action) {
                await this.action.doAction(action);
                return;
            }
            this.state.answers = answers;
            await this.props.reload(answers);
        } finally {
            this.state.busy = false;
            this.input.el?.focus();
        }
    }
}

/** The same, for the record of a form: `<widget name="ems_equipment_scan"/>`. With options="{'fill': true}"
 * the record is not saved first: the `values` of the answer are written on the form, like by hand. */
export class EquipmentScanWidget extends Component {
    static template = "ems.EquipmentScanWidget";
    static components = { EquipmentScan };
    static props = { ...standardWidgetProps, fill: { type: Boolean, optional: true } };

    get scanProps() {
        const { record } = this.props;
        if (this.props.fill) {
            return {
                resModel: record.resModel,
                reload: (answers) => record.update(Object.assign({}, ...answers.map((answer) => answer.values))),
            };
        }
        return {
            resModel: record.resModel,
            getIds: () => [record.resId],
            save: () => record.save(),
            reload: () => record.load(),
        };
    }
}

registry.category("view_widgets").add("ems_equipment_scan", {
    component: EquipmentScanWidget,
    extractProps: ({ options }) => ({ fill: Boolean(options.fill) }),
});
