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
