/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #597 - the colours of a graph view come from the style sheet, and are Odoo's without one.

function check(colorOf, expected) {
    return function () {
        const chart = window.Chart.getChart(this.anchor);
        const color = colorOf(chart);
        if (color.toLowerCase() !== expected) {
            throw new Error(`Chart colour is ${color}, expected ${expected}`);
        }
    };
}

const bar = (chart) => chart.data.datasets[0].backgroundColor;

registry.category("web_tour.tours").add("ems_graph_css_colors", {
    steps: () => [
        { trigger: ".o_graph_renderer canvas", run: check(bar, "#112233") },
        { trigger: ".o_graph_button[data-mode='line']", run: "click" },
        { trigger: ".o_graph_button[data-mode='line'].active" },
        { trigger: ".o_graph_renderer canvas", run: check((chart) => chart.data.datasets[0].borderColor, "#112233") },
        { trigger: ".o_graph_button[data-mode='pie']", run: "click" },
        { trigger: ".o_graph_button[data-mode='pie'].active" },
        { trigger: ".o_graph_renderer canvas", run: check((chart) => chart.data.datasets[0].backgroundColor[1], "#445566") },
        { trigger: ".o_graph_renderer canvas", run: check((chart) => chart.legend.legendItems[0].fillStyle, "#112233") },
    ],
});

registry.category("web_tour.tours").add("ems_graph_default_colors", {
    steps: () => [{ trigger: ".o_graph_renderer canvas", run: check(bar, "#4ea7f2") }],
});
