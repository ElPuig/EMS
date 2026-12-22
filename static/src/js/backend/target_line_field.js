/** @odoo-module **/

import { Component, onWillStart, useEffect, useRef } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

// Issue #1044 - the evolution of one indicator, a point per course, with its target as a dashed line.
// A Json field: {target, target_label, points: [{label, value, text, cut}]}; `cut` breaks the line
// before that point (the figure is counted another way from there on).
//
// Drawn with Chart.js, the library Odoo ships and its own charts use. Its two renderers do not fit:
// the graph view draws one measure of a model grouped by a field, with no target line and no cut,
// and the dashboard's (journal_dashboard_graph) has no axis nor a second line either.

const BLUE = "#003399";
const INK = "#1c2434";
const MUTED = "#5b6577";
const LINE = "#e1e8f5";

// Every point says its figure: a handful of courses, and it reads without hovering.
const pointLabels = {
    id: "emsPointLabels",
    afterDatasetsDraw(chart, _args, { texts, target }) {
        const { ctx } = chart;
        ctx.save();
        ctx.font = `700 13px ${window.Chart.defaults.font.family}`;
        ctx.fillStyle = INK;
        ctx.textAlign = "center";
        chart.getDatasetMeta(0).data.forEach((point, index) => {
            // Away from the target line: under it when the figure is.
            const below = chart.data.datasets[0].data[index] < target;
            ctx.fillText(texts[index], point.x, point.y + (below ? 22 : -12));
        });
        ctx.restore();
    },
};

export class EmsTargetLineField extends Component {
    static template = "ems.TargetLineField";
    static props = { ...standardFieldProps };

    setup() {
        this.canvasRef = useRef("canvas");
        onWillStart(() => loadBundle("web.chartjs_lib"));
        useEffect(
            (canvas) => {
                if (!canvas) {
                    return;
                }
                const chart = new window.Chart(canvas, this.config());
                return () => chart.destroy();
            },
            () => [this.canvasRef.el, JSON.stringify(this.data)]
        );
    }

    get data() {
        return this.props.record.data[this.props.name] || { points: [] };
    }

    // The table under the charts has every figure; this is what a screen reader says of the drawing.
    get description() {
        return this.data.points.map((point) => `${point.label}: ${point.text}`).join(", ");
    }

    config() {
        const { points, target, target_label: targetLabel } = this.data;
        const values = points.map((point) => point.value);
        const low = Math.min(target, ...values);
        const high = Math.max(target, ...values);
        const margin = (high - low || 1) * 0.35;
        return {
            type: "line",
            data: {
                labels: points.map((point) => point.label),
                datasets: [
                    {
                        data: values,
                        borderColor: BLUE,
                        borderWidth: 2,
                        backgroundColor: BLUE,
                        pointBorderColor: "#fff",
                        pointBorderWidth: 2,
                        pointRadius: 6,
                        pointHoverRadius: 8,
                        pointHitRadius: 18,
                        segment: {
                            borderColor: ({ p1DataIndex }) => (points[p1DataIndex].cut ? "transparent" : undefined),
                        },
                    },
                    {
                        data: points.map(() => target),
                        borderColor: MUTED,
                        borderDash: [5, 4],
                        borderWidth: 1.5,
                        pointRadius: 0,
                        pointHitRadius: 0,
                        pointHoverRadius: 0,
                    },
                ],
            },
            options: {
                animation: false,
                maintainAspectRatio: false,
                layout: { padding: { left: 24, right: 24, top: 8 } },
                scales: {
                    x: { grid: { display: false }, border: { color: LINE }, ticks: { color: MUTED, font: { size: 13 } } },
                    y: { display: false, min: low - margin, max: high + margin },
                },
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        displayColors: false,
                        filter: (item) => item.datasetIndex === 0,
                        callbacks: {
                            label: (item) => points[item.dataIndex].text,
                            footer: () => targetLabel,
                        },
                    },
                    emsPointLabels: { texts: points.map((point) => point.text), target },
                },
            },
            plugins: [pointLabels],
        };
    }
}

registry.category("fields").add("ems_target_line", {
    component: EmsTargetLineField,
    supportedTypes: ["json"],
});
