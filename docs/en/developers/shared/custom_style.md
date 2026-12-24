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
- `?ems_nocss=1` in the address skips it, to recover from a sheet that leaves the settings unusable.
- `static/src/custom_style/institute.css` holds Institut Puig Castellar's sheet. It is not loaded by
  itself: it is pasted into the setting.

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
