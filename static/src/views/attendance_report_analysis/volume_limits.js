/** @odoo-module **/
import { GraphModel } from "@web/views/graph/graph_model";
import { PivotModel } from "@web/views/pivot/pivot_model";

// Odoo's pivot has no limit: it asks for every group of every level and draws them all, so grouping
// the centre's roll-calls by subject, student and date froze the browser for good (issue #1077).
// These models bound what is asked to the server and what is drawn, whatever the volume of data.
// An object, so that the tours can lower the limits instead of creating thousands of roll-calls.
export const VOLUME_LIMITS = {
    groups: 10000, // groups asked to the server per level (pivot) or per chart (graph)
    cells: 30000, // values drawn: ~10,000 pivot rows with the screen's three measures
};

function countNodes(tree) {
    let count = 1;
    for (const subTree of tree.directSubTrees.values()) {
        count += countNodes(subTree);
    }
    return count;
}

function countLeaves(tree) {
    let count = 0;
    for (const subTree of tree.directSubTrees.values()) {
        count += countLeaves(subTree);
    }
    return count || 1;
}

function fold(tree) {
    tree.directSubTrees.clear();
    delete tree.sortedKeys; // set when the table is sorted, and read to draw the rows
}

function foldLevel(tree, level) {
    if (level === 0) {
        fold(tree);
        return;
    }
    for (const subTree of tree.directSubTrees.values()) {
        foldLevel(subTree, level - 1);
    }
}

// A level that doesn't fit stays folded, and 'folded' tells the user why (see the renderer's alert).
// Each folded row can still be unfolded on its own.
export class LimitedPivotModel extends PivotModel {
    // In the metaData, which is what the pivot keeps while the user is on the graph.
    get folded() {
        return Boolean(this.metaData.folded);
    }

    async _getSubGroups(groupBy, params) {
        // One more than the limit, for _prepareData to know that there are too many.
        const kwargs = { ...params.kwargs, limit: VOLUME_LIMITS.groups + 1 };
        return super._getSubGroups(groupBy, { ...params, kwargs });
    }

    _prepareData(group, groupSubdivisions, config) {
        // A deeper level never has fewer groups than the one above it, so whatever is left out
        // leaves no orphans.
        const fitting = groupSubdivisions.filter(
            ({ subGroups }) => subGroups.length <= VOLUME_LIMITS.groups
        );
        if (fitting.length < groupSubdivisions.length) {
            config.metaData.folded = true;
        }
        super._prepareData(group, fitting, config);
    }

    async _loadData(config, prune = true) {
        // Native 'prune' keeps folded what was folded before: not what only the limit had folded.
        prune = prune && !this.folded;
        config.metaData.folded = false;
        await super._loadData(config, prune);
        this._foldToFit(config, ["row", "col"]);
    }

    async _expandGroup(groupId, type, config) {
        await super._expandGroup(groupId, type, config);
        if (type === "col") {
            // Columns multiply every row: fold rows before giving up on the columns asked for.
            this._foldToFit(config, ["row"]);
        }
        if (!this._fits(config)) {
            const tree = type === "row" ? config.data.rowGroupTree : config.data.colGroupTree;
            const values = type === "row" ? groupId[0] : groupId[1];
            fold(this._findGroup(tree, values));
            config.metaData.folded = true;
        }
    }

    _fits({ data, metaData }) {
        const rows = countNodes(data.rowGroupTree);
        const leaves = countLeaves(data.colGroupTree);
        const columns = leaves > 1 ? leaves + 1 : 1; // plus the total's
        const valuesPerCell = metaData.activeMeasures.length * metaData.origins.length;
        return rows * columns * valuesPerCell <= VOLUME_LIMITS.cells;
    }

    /** Folds the deepest levels, rows first, until the table fits. */
    _foldToFit(config, types) {
        const { data, metaData } = config;
        const sides = {
            row: [data.rowGroupTree, metaData.fullRowGroupBys.length],
            col: [data.colGroupTree, metaData.fullColGroupBys.length],
        };
        for (const type of types) {
            const [tree, depth] = sides[type];
            for (let level = depth - 1; level >= 0 && !this._fits(config); level--) {
                foldLevel(tree, level);
                config.metaData.folded = true;
            }
        }
    }
}

// The native graph draws 80 datasets at most, with an alert ('exceeds'), but still asks for every
// group, and its "Load everything anyway" link draws them all, which froze the browser too. The alert
// now also covers the groups left out by the limit, and the link is only offered when it all fits.
export class LimitedGraphModel extends GraphModel {
    setup() {
        super.setup(...arguments);
        const orm = this.orm;
        this.orm = Object.assign(Object.create(orm), {
            // readGroup: with a limit, web_read_group also counts all the groups left out.
            webReadGroup: async (model, domain, fields, groupby, kwargs) => {
                const limit = VOLUME_LIMITS.groups + 1;
                const groups = await orm.readGroup(model, domain, fields, groupby, { ...kwargs, limit });
                return { groups, length: groups.length };
            },
        });
    }

    _getData(dataPoints, forceUseAllDataPoints) {
        const complete = this.dataPoints.length <= VOLUME_LIMITS.groups;
        this.canLoadAll = complete && this._countValues(dataPoints) <= VOLUME_LIMITS.cells;
        const data = super._getData(dataPoints, forceUseAllDataPoints && this.canLoadAll);
        data.exceeds = data.exceeds || !complete;
        return data;
    }

    /** Values of the whole chart: every dataset has one per label, even where there is no data. */
    _countValues(dataPoints) {
        const datasets = new Set(dataPoints.map((dataPoint) => this._getDatasetLabel(dataPoint)));
        const labels = new Set(dataPoints.map((dataPoint) => dataPoint.labels[0]));
        return datasets.size * labels.size;
    }
}
