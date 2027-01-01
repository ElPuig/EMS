/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #1104: the colours of the guard duty board that say something, as the browser really shows
// them - a style sheet loaded after EMS's own can hide them without any class changing. Seed data
// comes from TestGuardBoardColorsTour (tests/test_guard_board_colors_tour.py), which runs both tours
// with the centre's style on and off.

const COVER_COLORS = [0, 1, 2, 3, 4, 5, 6, 7];
const MIN_CONTRAST = 4.5; // WCAG AA, normal text

function check(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
}

function one(selector, text) {
    const found = [...document.querySelectorAll(selector)].filter((el) => el.textContent.includes(text));
    check(found.length === 1, `${found.length} '${selector}' with '${text}', 1 expected`);
    return found[0];
}

const row = (teacher) => one(".o_guard_board_absence_row", teacher);
const badge = (guard) => one("td:has(.o_guard_board_block_time) .o_guard_board_guard_badge", guard);
const fill = (el) => getComputedStyle(el).backgroundColor;
const bar = (el) => getComputedStyle(el).borderLeftColor;
const parse = (color) => color.match(/[\d.]+/g).map(Number);
const over = ([r, g, b, a = 1], back) => [r, g, b].map((channel, index) => channel * a + back[index] * (1 - a));

// The element's own text colour and the colour behind it, every transparency on the way included.
function shownColors(el) {
    const chain = [];
    for (let node = el; node; node = node.parentElement) {
        chain.push(node);
    }
    let back = [255, 255, 255];
    let text = null;
    const layers = [];
    for (const node of chain.reverse()) {
        const style = getComputedStyle(node);
        layers.push({ before: back, opacity: Number(style.opacity) });
        back = over(parse(style.backgroundColor), back);
    }
    text = over(parse(getComputedStyle(el).color), back);
    for (const { before, opacity } of layers.reverse()) {
        text = over([...text, opacity], before);
        back = over([...back, opacity], before);
    }
    return [text, back];
}

function contrast(el) {
    const [light, dark] = shownColors(el).map((color) => {
        const [r, g, b] = color.map((channel) => {
            const value = channel / 255;
            return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
        });
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    }).sort((a, b) => b - a);
    return (light + 0.05) / (dark + 0.05);
}

// Every piece of text of `el` (its own, or of what is inside it).
function checkReadable(el, where) {
    for (const node of [el, ...el.querySelectorAll("*")]) {
        if ([...node.childNodes].some((child) => child.nodeType === Node.TEXT_NODE && child.textContent.trim())) {
            const value = contrast(node);
            check(value >= MIN_CONTRAST, `${where}: contrast ${value.toFixed(2)} in '${node.textContent.trim()}'`);
        }
    }
}

// Paints `el` with cover colour `color` while `callback` runs.
function withColor(el, color, callback) {
    const before = el.className;
    el.className = `${before.replace(/o_guard_board_cover_\d/g, "")} o_guard_board_cover_${color}`;
    callback();
    el.className = before;
}

function checkPairs() {
    const fills = [["Marta", "Guard One"], ["Jordi", "Guard Two"], ["Laura", "Guard Three"], ["Anna", "Guard Four"]].map(([teacher, guard]) => {
        const shown = [row(teacher), row(teacher).querySelector(".o_guard_board_cover_tag"), badge(guard)];
        check(new Set(shown.map(fill)).size === 1, `${teacher}'s class, tag and guard: ${shown.map(fill)}`);
        check(new Set(shown.map(bar)).size === 1, `${teacher}'s class, tag and guard, borders: ${shown.map(bar)}`);
        return fill(shown[0]);
    });
    check(new Set(fills).size === fills.length, `One colour per guard: ${fills}`);
    const uncovered = row("Pere");
    check(!fills.includes(fill(uncovered)), "An uncovered class takes no guard's colour");
    const [red, green, blue] = parse(getComputedStyle(uncovered.querySelector(".o_guard_board_absent")).color);
    check(red > 2 * green && red > 2 * blue, "The teacher of an uncovered class is in red");
}

function checkPartial() {
    for (const el of [row("Anna"), row("Anna").querySelector(".o_guard_board_cover_tag"), badge("Guard Four")]) {
        check(getComputedStyle(el).borderLeftStyle === "dotted", "A partial cover has a dotted border");
    }
    for (const el of [row("Marta"), row("Marta").querySelector(".o_guard_board_cover_tag"), badge("Guard One")]) {
        check(getComputedStyle(el).borderLeftStyle === "solid", "A whole cover has a solid border");
    }
}

function checkPalette() {
    const palette = COVER_COLORS.map((color) => {
        let shown;
        for (const [el, where] of [[row("Marta"), "covered class"], [row("Anna"), "partly covered class"],
                [badge("Guard One"), "guard who can be sent"], [badge("Guard Two"), "guard who cannot be sent"]]) {
            withColor(el, color, () => {
                shown = fill(el);
                checkReadable(el, `Colour ${color}, ${where}`);
            });
        }
        return shown;
    });
    const weight = (guard) => Number(getComputedStyle(badge(guard)).fontWeight);
    check(weight("Guard One") > weight("Guard Two"), "The guard who can be sent stands out from the ones who cannot");
    check(new Set(palette).size === COVER_COLORS.length, `Eight different colours: ${palette}`);
}

// Tags that tell something pending through their border, and a class a co-teacher is giving.
function checkOtherMeanings() {
    const missing = getComputedStyle(row("Anna").querySelector(".o_guard_board_missing_tag"));
    check(missing.borderTopStyle === "dashed" && missing.borderTopColor === missing.color, "The part still missing is dashed, in its own red");
    const tag = row("Marta").querySelector(".o_guard_board_cover_tag").cloneNode(true);
    row("Pere").append(tag);
    for (const [name, style] of [["proposed_tag", "dashed"], ["arrangement_tag o_guard_board_arrangement_pending", "dashed"],
            ["moved_tag", "dashed"], ["options_tag", "dashed"], ["unchecked_tag", "dotted"], ["authorized_tag", "solid"], ["arrangement_tag", "solid"]]) {
        tag.className = `o_guard_board_absence_tag o_guard_board_${name}`;
        check(getComputedStyle(tag).borderTopStyle === style, `${name}: ${getComputedStyle(tag).borderTopStyle}, ${style} expected`);
    }
    tag.remove();
    check(bar(row("Rosa")) !== bar(row("Pere")) || getComputedStyle(row("Rosa")).borderLeftWidth === "0px",
        "A class given by a co-teacher has no red bar");
}

registry.category("web_tour.tours").add("ems_guard_board_cover_colors", {
    test: true,
    steps: () => [
        {
            trigger: ".o_guard_board_absence_struck:contains('Marta'):contains('Guard One')",
            content: "The absences table",
        },
        {
            trigger: ".o_guard_board_guard_badge.o_guard_board_cover_partial:contains('Guard Four')",
            content: "A class, the tag of its guard and the guard's badge share their colour",
            run: () => {
                checkPairs();
                checkPartial();
            },
        },
        {
            trigger: ".o_guard_board_duty_table",
            content: "The eight colours are different, and every text on them reads well",
            run: checkPalette,
        },
        {
            trigger: ".o_guard_board_duty_table",
            content: "The other marks of the board are seen too",
            run: checkOtherMeanings,
        },
    ],
});

registry.category("web_tour.tours").add("ems_guard_board_absent_guard_color", {
    test: true,
    steps: () => [
        {
            trigger: ".o_guard_board_table:not(.o_guard_board_duty_table) .o_guard_board_guard_badge.o_guard_board_absent:contains('Guard Away')",
            content: "On the timetable, a guard who is away is told apart from the ones who are in",
            run: () => {
                const color = (guard) => getComputedStyle(badge(guard)).color;
                check(color("Guard Away") !== color("Guard One"), `Both guards in ${color("Guard One")}`);
            },
        },
    ],
});
