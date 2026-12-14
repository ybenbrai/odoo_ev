import { Component, onWillDestroy, onWillStart, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Layout } from "@web/search/layout";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { EvChargingBanner } from "@ev_charging/components/ev_charging_banner";
import { formatElapsed, useClock } from "@ev_charging/components/ev_charging_timer";

const GRID_COLUMNS = 6;
const DRAG_THRESHOLD = 4;

export class EvChargingMap extends Component {
    static template = "ev_charging.EvChargingMap";
    static components = { Layout, EvChargingBanner };

    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ locations: [], locationId: false, drag: null });
        this.clock = useClock();
        this.dragPlan = null;
        this.preventClick = false;
        const bus = useService("bus_service");
        const reload = () => this.load();
        bus.subscribe("ev_charging/refresh", reload);
        bus.start();
        onWillDestroy(() => bus.unsubscribe("ev_charging/refresh", reload));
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
            out_of_order: _t("Out of Order"),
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
            o_ev_charging_map_out_of_order: charger.out_of_order,
            o_ev_charging_map_mine: charger.is_mine,
            o_ev_charging_map_movable: this.location.can_move,
            o_ev_charging_map_dragging: Boolean(drag?.moved && drag.chargerId === charger.id),
        };
    }

    getChargerIcon(charger) {
        if (charger.out_of_order && !charger.user_id) {
            return "fa-wrench";
        }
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
        this.state.drag = null;
        this.preventClick = drag.moved;
        if (!drag.moved) {
            return;
        }
        const charger = this.location.chargers.find((charger) => charger.id === drag.chargerId);
        if (charger) {
            Object.assign(charger, { x: drag.x, y: drag.y });
        }
        try {
            await this.orm.write("ev.charger", [drag.chargerId], {
                map_position_x: drag.x,
                map_position_y: drag.y,
            });
        } finally {
            await this.load();
        }
    }

    onPointerCancel() {
        this.state.drag = null;
    }

    getAvatarUrl(userId) {
        return `/web/image/res.users/${userId}/avatar_128`;
    }

    get stats() {
        const counts = this.location.counts;
        return [
            { state: "free", label: _t("Free"), value: counts.free },
            { state: "charging", label: _t("Charging"), value: counts.charging },
            { state: "full", label: _t("Car Full"), value: counts.full },
            { state: "waiting", label: _t("Waiting"), value: this.location.queue.length },
        ];
    }

    async addCharger() {
        await this.action.doAction(
            {
                type: "ir.actions.act_window",
                name: _t("New Charger"),
                res_model: "ev.charger",
                views: [[false, "form"]],
                target: "new",
                context: {
                    default_location_id: this.location.id,
                    default_map_position_x: 50,
                    default_map_position_y: 50,
                },
            },
            { onClose: () => this.load() }
        );
    }

    async editPlan() {
        await this.action.doAction(
            {
                type: "ir.actions.act_window",
                name: _t("Parking Plan"),
                res_model: "hr.work.location",
                res_id: this.location.id,
                views: [[false, "form"]],
                target: "new",
            },
            { onClose: () => this.load() }
        );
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
