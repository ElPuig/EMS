[Català](../../ca/admin/custom-style.md) | [Castellano](custom-style.md) | [English](../../en/admin/custom-style.md)

---

# Estilo personalizado (colores del centro)

EMS puede mostrarse con los colores y el aspecto del centro mediante una hoja de estilo (CSS). El estilo afecta a la pantalla de entrada, a EMS y al portal de familias y alumnos. Solo cambia el aspecto: no oculta ninguna opción ni modifica ningún dato.

Solo puede configurarlo el administrador.

## Activar, cambiar o desactivar el estilo

El estilo viene activado: no hay que hacer nada para verlo.

1. Vaya a **Ajustes** y abra el apartado de EMS.
2. En **Apariencia**, la opción **Estilo personalizado** lo activa o lo desactiva.
3. Despliegue **Hoja de estilo (CSS)** para ver la hoja en uso. Puede editarla allí mismo.
4. Guarde y recargue la página.
5. Para volver a la que trae EMS, pulse **Restaurar predeterminado**.

Mientras no cambie la hoja, las mejoras llegan solas con cada nueva versión. Si la cambia, se usa la suya y las mejoras no llegan hasta que restaure la predeterminada.

![La opción Estilo personalizado en los ajustes, con la hoja de estilo desplegada](../../assets/admin/admin-custom-style.png)

Si desmarca la opción y guarda, vuelve el aspecto de Odoo. Su hoja se conserva.

## Si una pantalla deja de funcionar

Añada `?ems_nocss=1` al final de la dirección (por ejemplo, `https://su-ems/odoo/settings?ems_nocss=1`). La página se carga sin el estilo y puede corregir la hoja o desactivarla.

## Colores de los gráficos

Los colores de las barras, las líneas y los sectores de los gráficos también se cambian desde la hoja, con una línea como esta:

```css
body.o_web_client { --ems-chart-color-1: #970a2c; --ems-chart-color-2: #e58a12; --ems-chart-color-3: #2b6cb0; }
```

Los colores se escriben en formato `#rrggbb` y se numeran desde el 1 sin saltarse ninguno. Si hay más series que colores, se vuelven a usar desde el primero.
