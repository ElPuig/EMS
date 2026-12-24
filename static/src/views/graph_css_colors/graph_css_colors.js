/** @odoo-module **/
import { DEFAULT_BG, lightenColor } from "@web/core/colors/colors";
import { patch } from "@web/core/utils/patch";
import { GraphRenderer } from "@web/views/graph/graph_renderer";

// Issue #597 - graph views take their series colours from the CSS custom properties
// --ems-chart-color-1, -2, ... (hex, #rrggbb), so a style sheet can change them: Odoo's own are
// hardcoded in JavaScript. They are read on the chart's canvas, so any ancestor selector can give
// one screen its own colours. With none defined, Odoo's palette stays.

export function cssChartPalette(element) {
    const style = getComputedStyle(element);
    const palette = [];
    for (let number = 1; ; number++) {
        const color = style.getPropertyValue(`--ems-chart-color-${number}`).trim();
        if (!/^#[0-9a-f]{6}$/i.test(color)) {
            return palette;
        }
        palette.push(color);
    }
}

patch(GraphRenderer.prototype, {
    getChartConfig() {
        const config = super.getChartConfig();
        const palette = cssChartPalette(this.canvasRef.el);
        if (!palette.length) {
            return config;
        }
        const colorAt = (index) => palette[index % palette.length];
        const { mode } = this.model.metaData;
        if (mode === "pie") {
            // The grey "no data" slice stays grey.
            const recolor = (color, index) => (color === DEFAULT_BG ? color : colorAt(index));
            for (const dataset of config.data.datasets) {
                dataset.backgroundColor = dataset.backgroundColor.map(recolor);
                dataset.hoverBackgroundColor = dataset.backgroundColor;
            }
            const labels = config.options.plugins.legend.labels;
            const generateLabels = labels.generateLabels;
            labels.generateLabels = (chart) =>
                generateLabels(chart).map((item) => ({ ...item, fillStyle: recolor(item.fillStyle, item.index) }));
            return config;
        }
        // Only the model's own series: a bar chart may carry an extra overlay line.
        this.model.data.datasets.forEach((dataset, index) => {
            const color = colorAt(index);
            if (mode === "bar") {
                dataset.backgroundColor = color;
            } else {
                dataset.borderColor = dataset.hoverBackgroundColor = dataset.pointBackgroundColor = color;
                dataset.backgroundColor = lightenColor(color, 0.5);
            }
        });
        return config;
    },
});
