import { Component, onWillDestroy, onWillStart, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Layout } from "@web/search/layout";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { EvChargingBanner } from "@ev_charging/components/ev_charging_banner";
import { formatElapsed, useClock } from "@ev_charging/components/ev_charging_timer";

const GRID_COLUMNS = 6;
const DRAG_THRESHOLD = 4;

export class EvChargingMap extends Component {
    static template = "ev_charging.EvChargingMap";
    static components = { Layout, EvChargingBanner };

    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({ locations: [], locationId: false, drag: null });
        this.clock = useClock();
        this.dragPlan = null;
        this.preventClick = false;
        const bus = useService("bus_service");
        const unsubscribe = bus.subscribe("ev_charging/refresh", () => this.load());
        bus.start();
        onWillDestroy(unsubscribe);
        onWillStart(() => this.load());
    }

    async load() {
        const locations = await this.orm.call("ev.charger", "get_map_data", []);
        this.state.locations = locations;
        if (!locations.some((location) => location.id === this.state.locationId)) {
            this.state.locationId = locations[0]?.id || false;
        }
    }

    selectLocation(locationId) {
        this.state.locationId = locationId;
    }

    get location() {
        return this.state.locations.find((location) => location.id === this.state.locationId);
    }

    get planStyle() {
        const location = this.location;
        if (!location?.image_unique) {
            return "";
        }
        const url = `/web/image/hr.work.location/${location.id}/ev_map_image?unique=${location.image_unique}`;
        return `background-image: url('${url}');`;
    }

    get legend() {
        return Object.entries(this.stateLabels).map(([state, label]) => ({ state, label }));
    }

    get stateLabels() {
        return {
            free: _t("Free"),
            reserved: _t("Reserved"),
            charging: _t("Charging"),
            full: _t("Car Full"),
        };
    }

    /**
     * Chargers never placed yet (0, 0) get a grid position, so a new location is readable at once.
     */
    getPosition(charger, index) {
        const drag = this.state.drag;
        if (drag && drag.chargerId === charger.id && drag.moved) {
            return { x: drag.x, y: drag.y };
        }
        if (charger.x || charger.y) {
            return { x: charger.x, y: charger.y };
        }
        const rows = Math.ceil(this.location.chargers.length / GRID_COLUMNS);
        return {
            x: ((index % GRID_COLUMNS) + 0.5) * (100 / GRID_COLUMNS),
            y: (Math.floor(index / GRID_COLUMNS) + 0.5) * (100 / rows),
        };
    }

    getChargerClass(charger) {
        const drag = this.state.drag;
        return {
            [`o_ev_charging_map_${charger.state}`]: true,
            o_ev_charging_map_mine: charger.is_mine,
            o_ev_charging_map_movable: this.location.can_move,
            o_ev_charging_map_dragging: Boolean(drag?.moved && drag.chargerId === charger.id),
        };
    }

    getChargerIcon(charger) {
        return {
            free: "fa-plug",
            reserved: "fa-clock-o",
            charging: "fa-bolt",
            full: "fa-battery-full",
        }[charger.state];
    }

    getChargerStyle(charger, index) {
        const { x, y } = this.getPosition(charger, index);
        return `left: ${x}%; top: ${y}%;`;
    }

    getElapsed(charger) {
        return charger.session_start ? formatElapsed(deserializeDateTime(charger.session_start), this.clock.now) : "";
    }

    formatTime(value) {
        return formatDateTime(deserializeDateTime(value), { format: "HH:mm" });
    }

    onPointerDown(ev, charger, index) {
        if (!this.location.can_move) {
            return;
        }
        this.dragPlan = ev.currentTarget.closest(".o_ev_charging_map_plan");
        const { x, y } = this.getPosition(charger, index);
        this.state.drag = {
            chargerId: charger.id,
            startX: ev.clientX,
            startY: ev.clientY,
            x,
            y,
            moved: false,
        };
        ev.currentTarget.setPointerCapture(ev.pointerId);
    }

    onPointerMove(ev) {
        const drag = this.state.drag;
        if (!drag) {
            return;
        }
        const distance = Math.hypot(ev.clientX - drag.startX, ev.clientY - drag.startY);
        if (!drag.moved && distance < DRAG_THRESHOLD) {
            return;
        }
        const rect = this.dragPlan.getBoundingClientRect();
        drag.moved = true;
        drag.x = Math.min(Math.max(((ev.clientX - rect.left) / rect.width) * 100, 0), 100);
        drag.y = Math.min(Math.max(((ev.clientY - rect.top) / rect.height) * 100, 0), 100);
    }

    async onPointerUp() {
        const drag = this.state.drag;
        if (!drag) {
            return;
        }
        this.preventClick = drag.moved;
        if (drag.moved) {
            await this.orm.write("ev.charger", [drag.chargerId], {
                map_position_x: drag.x,
                map_position_y: drag.y,
            });
            await this.load();
        }
        this.state.drag = null;
    }

    async onChargerClick(charger) {
        if (this.preventClick) {
            this.preventClick = false;
            return;
        }
        await this.action.doAction(
            {
                type: "ir.actions.act_window",
                res_model: "ev.charger",
                res_id: charger.id,
                views: [[false, "form"]],
                target: "new",
            },
            { onClose: () => this.load() }
        );
    }
}

registry.category("actions").add("ev_charging.map", EvChargingMap);
