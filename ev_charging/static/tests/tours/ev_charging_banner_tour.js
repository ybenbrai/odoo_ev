import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ev_charging_banner_tour", {
    steps: () => [
        {
            trigger: ".o_ev_charging_banner:contains(not charging or waiting)",
            content: "The banner shows the idle state",
        },
        {
            trigger: ".o_kanban_record:contains(Tour Charger):contains(Notify Me)",
            content: "The busy charger offers to notify me",
        },
        {
            trigger: ".o_ev_charging_banner button:contains(Join the Queue)",
            content: "Join the queue from the banner",
            run: "click",
        },
        {
            trigger: ".o_ev_charging_banner:contains(#1):contains(min wait)",
            content: "The banner shows my position and the estimated wait",
        },
        {
            trigger: ".o_ev_charging_banner button:contains(Leave queue)",
            run: "click",
        },
        {
            trigger: ".o_ev_charging_banner:contains(not charging or waiting)",
        },
    ],
});
