import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ev_charging_map_tour", {
    steps: () => [
        {
            trigger: ".o_ev_charging_map button:contains(Map Office)",
            content: "Pick the location of the test",
            run: "click",
        },
        {
            trigger: ".o_ev_charging_map_charger.o_ev_charging_map_charging:contains(Tour Charger)",
            content: "The busy charger is shown in the charging colour",
            run: "click",
        },
        {
            trigger: ".modal .o_form_view:contains(Tour Charger) button:contains(Join Queue)",
            content: "Clicking a charger opens it with its actions",
            run: "click",
        },
        {
            trigger: ".o_ev_charging_banner:contains(#1)",
            content: "The banner shows my place in the queue",
        },
    ],
});
