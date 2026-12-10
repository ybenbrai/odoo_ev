import { Component, onMounted, onWillDestroy, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

const { DateTime } = luxon;

/**
 * Reactive clock ticking every second while the component is alive.
 */
export function useClock() {
    const clock = proxy({ now: DateTime.now() });
    let interval;
    onMounted(() => {
        interval = setInterval(() => (clock.now = DateTime.now()), 1000);
    });
    onWillDestroy(() => clearInterval(interval));
    return clock;
}

/**
 * Format the time elapsed since ``start`` (luxon DateTime) as h:mm:ss.
 */
export function formatElapsed(start, now) {
    if (!start) {
        return "";
    }
    const seconds = Math.max(Math.floor(now.diff(start, "seconds").seconds), 0);
    const hours = Math.floor(seconds / 3600);
    const minutes = String(Math.floor((seconds % 3600) / 60)).padStart(2, "0");
    return `${hours}:${minutes}:${String(seconds % 60).padStart(2, "0")}`;
}

export class EvChargingTimerField extends Component {
    static template = "ev_charging.EvChargingTimerField";

    props = useProps(standardFieldProps);

    setup() {
        this.clock = useClock();
    }

    get isCharging() {
        return this.props.record.data.state === "charging";
    }

    get elapsed() {
        return formatElapsed(this.props.record.data[this.props.name], this.clock.now);
    }
}

registry.category("fields").add("ev_charging_timer", {
    component: EvChargingTimerField,
    supportedTypes: ["datetime"],
});
