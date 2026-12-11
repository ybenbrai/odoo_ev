import { onWillDestroy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { KanbanRenderer } from "@web/views/kanban/kanban_renderer";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { EvChargingBanner } from "@ev_charging/components/ev_charging_banner";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";

function useEvChargingRefresh(controller) {
    const bus = useService("bus_service");
    const reload = () => controller.model.load();
    bus.subscribe("ev_charging/refresh", reload);
    bus.start();
    onWillDestroy(() => bus.unsubscribe("ev_charging/refresh", reload));
}

export class EvChargerKanbanController extends KanbanController {
    setup() {
        super.setup(...arguments);
        useEvChargingRefresh(this);
    }
}

export class EvChargerKanbanRenderer extends KanbanRenderer {
    static template = "ev_charging.EvChargerKanbanRenderer";
    static components = { ...KanbanRenderer.components, EvChargingBanner };
}

export class EvChargeQueueListController extends ListController {
    setup() {
        super.setup(...arguments);
        useEvChargingRefresh(this);
    }
}

registry.category("views").add("ev_charger_kanban", {
    ...kanbanView,
    Controller: EvChargerKanbanController,
    Renderer: EvChargerKanbanRenderer,
});
registry.category("views").add("ev_charge_queue_list", {
    ...listView,
    Controller: EvChargeQueueListController,
});
