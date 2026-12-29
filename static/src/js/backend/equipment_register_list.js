/** @odoo-module **/

// The list of what has arrived (issue #1089), with the label reader above it: reading a label
// registers the equipment of its line.
import { registry } from "@web/core/registry";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";
import { EquipmentScan } from "@ems/js/backend/equipment_scan";

export class EquipmentRegisterListController extends ListController {
    static template = "ems.EquipmentRegisterList";
    static components = { ...ListController.components, EquipmentScan };

    async reload() {
        await this.model.load();
    }

    /** A line has no form of its own: it opens what was registered with it. */
    async openRecord(record) {
        const equipment = record.data.equipment_id;
        if (equipment) {
            await this.actionService.doAction({
                type: "ir.actions.act_window",
                res_model: "ems.equipment",
                res_id: equipment[0],
                views: [[false, "form"]],
            });
        }
    }
}

registry.category("views").add("ems_equipment_register_list", {
    ...listView,
    Controller: EquipmentRegisterListController,
});
