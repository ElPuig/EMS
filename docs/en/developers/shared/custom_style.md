# Custom style sheet (issue #597)

A centre can give the backend, the login page and the portal its own look with a CSS sheet, without
touching the module's code.

```mermaid
flowchart LR
    S[Settings] --> C["res.company<br/>ems_custom_style_enabled<br/>ems_custom_style_css"]
    C --> R["/ems/custom_style.css"]
    L["web.layout (views/shared/custom_style.xml)"] --> R
    R --> P[Backend, login page, portal]
    P --> G["Graph views read --ems-chart-color-N"]
```

- The sheet goes after every asset bundle, so it wins over them.
- It is on by default, on new and existing installations (the column is filled with the default when
  it is created). Settings shows the sheet in use, but
  `static/src/custom_style/institute.css` is never copied to the company: only a sheet that differs
  from it is stored (`res.company._ems_set_custom_style_sheet`), so its improvements keep arriving
  with each deploy. A centre with its own sheet gets no more of them until it restores the default.
- The settings field uses `ems_css_code` (`static/src/js/backend/css_code_field.js`), Odoo's code
  field with a 25-line editor: the native one grows to 200 lines and has no option to change it.
- The browser asks for it on every page and gets a 304 while it has not changed (`ETag`).
- Changing it means writing `res.company`: the administrator from Settings, and by RPC also
  Odoo's "Access Rights" level (`ems.group_settings`), which can give itself any right anyway. The
  route is public because the login page is styled too, and it returns nothing but the sheet.
- Why not `ir.asset` or SCSS variables: both need a change in the module or a bundle rebuild, and
  Community has no theme setting. A centre has to be able to change its look on its own.
- `?ems_nocss=1` in the address skips it, to recover from a sheet that leaves the settings unusable.
- `static/src/custom_style/institute.css` holds Institut Puig Castellar's sheet, the default one.

## Rules that reach every screen

The sheet loads on all of them, native Odoo's included, so a rule meant for one card or form names it:

- **Column widths belong to Odoo** (`column_width_hook.js`): it sets them inline, which is also what
  makes a column resizable. Never set `table-layout` or a width on `.o_list_table` or its `th` for
  every list; one column that needs a width of its own gets `width="125px"` in its view.
- **Long texts** wrap up to three lines, with or without the sheet: `xml/backend/list_wrap.xml` gives
  the cell's text a box (`o_ems_cell_text`) and `css/backend/list_wrap.css` limits it, also while Odoo
  measures the columns, so that one long text doesn't leave the others at their minimum. A badge and
  the name beside a photo wrap too.
- **Icon button columns** are 36px wide with one icon per row (`css/backend/ems.css`); with several, or
  with text, Odoo works the width out.
- **Cards**: heights, and a footer laid over the corner, only on cards with a photo
  (`:has(.o_kanban_aside_full)`).
- **Contact form**: the header of every contact shares the student's cards
  (`justify-content-start`); the authorizations' own layout is on `o_ems_student_authorizations`.
- **Colours that say something** (the guard duty board's, which pair each guard with their classes)
  are not the sheet's: EMS sets them with one class more in the selector, so they win over it. See
  [Colours](../attendance/guard_duty_board.md#colours).
- Guarded by the `ems_screen_layout*` tours (`tests/test_screen_layout_tour.py`).

## Erasmus+ keeps its blue

Erasmus+ has its own palette (`static/src/scss/shared/erasmus_palette.scss`), which the sheet would
paint over because it goes after every bundle. The last block of `institute.css` gives lists, links,
inputs, toggles and the accent variables back their blue while the top bar is Erasmus+'s
(`o_ems_erasmus_bar`) or the screen on show carries an `o_ems_erasmus_*` class (a direct link may
keep another app's bar).

- A new Erasmus+ screen needs such a class on its root (e.g. `<form class="o_ems_erasmus_host">`).
- Rules added to the sheet go before that block, which stays last.
- A general rule that paints something burgundy (tabs, status bars, secondary buttons, pivot
  headers...) needs its blue counterpart in that block.
- A centre's own sheet replaces the whole file, so it brings its own version of that block if it
  wants Erasmus+ in blue.
- Guarded by the `ems_erasmus_navbar` tour (accent colour inside and outside Erasmus+).

## Chart colours

Odoo hardcodes the colours of its graph views in JavaScript, so
`static/src/views/graph_css_colors/` patches `GraphRenderer` to take them from CSS:

```css
body.o_web_client { --ems-chart-color-1: #970a2c; --ems-chart-color-2: #e58a12; }
```

- Numbered from 1 without gaps, `#rrggbb` only. The series (or pie slices) use them in order and
  start again after the last one.
- They are read on the chart itself, so a more specific selector gives one screen its own colours.
- With none defined, Odoo's palette stays. The grey "no data" slice stays grey.
- Only graph views. Charts drawn by EMS widgets (`ems_target_line`, Erasmus+) keep their own colours.
