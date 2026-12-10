import { Component, onWillDestroy, onWillStart, proxy } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";

export class EvChargingBanner extends Component {
    static template = "ev_charging.EvChargingBanner";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({ status: { type: "none" } });
        const bus = useService("bus_service");
        const reload = () => this.load();
        const unsubscribe = bus.subscribe("ev_charging/refresh", reload);
        bus.start();
        onWillDestroy(unsubscribe);
        onWillStart(() => this.load());
    }

    async load() {
        this.state.status = await this.orm.call("ev.charge.queue", "get_my_status", []);
    }

    formatTime(value) {
        return formatDateTime(deserializeDateTime(value), { format: "HH:mm" });
    }

    async joinQueue() {
        const action = await this.orm.call("ev.charge.queue", "action_join", []);
        if (action && action.res_model === "ev.charge.queue.join") {
            await this.action.doAction(action, { onClose: () => this.load() });
        }
        await this.load();
    }

    async leaveQueue() {
        await this.orm.call("ev.charge.queue", "action_leave", [[this.state.status.entry_id]]);
        await this.load();
    }

    async stopWatching() {
        await this.orm.call("ev.charge.queue", "action_stop_watching", []);
        await this.load();
    }
}
