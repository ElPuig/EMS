[Català](../../ca/admin/custom-style.md) | [Castellano](../../es/admin/custom-style.md) | [English](custom-style.md)

---

# Custom style (centre colours)

EMS can be shown with the centre's colours and look through a style sheet (CSS). The style applies to the login page, to EMS and to the families and students portal. It only changes the look: it hides no option and changes no data.

Only the administrator can set it up.

## Turn the style on

1. Go to **Settings** and open the EMS section.
2. Under **Appearance Settings**, tick **Custom style**.
3. Unfold **Style sheet (CSS)** and paste the sheet. Institut Puig Castellar's is the file [institute.css](https://github.com/ElPuig/EMS/blob/main/static/src/custom_style/institute.css).
4. Save and reload the page.

![The Custom style option in the settings, with the style sheet unfolded](../../assets/admin/admin-custom-style.png)

To go back to Odoo's look, untick the option and save. The sheet is kept.

## If a screen stops working

Add `?ems_nocss=1` to the end of the address (for example, `https://your-ems/odoo/settings?ems_nocss=1`). The page loads without the style and you can fix the sheet or turn it off.

## Chart colours

The colours of bars, lines and pie slices in charts are also changed from the sheet, with a line like this:

```css
body.o_web_client { --ems-chart-color-1: #970a2c; --ems-chart-color-2: #e58a12; --ems-chart-color-3: #2b6cb0; }
```

Colours are written as `#rrggbb` and numbered from 1 without gaps. With more series than colours, they are used again from the first.
