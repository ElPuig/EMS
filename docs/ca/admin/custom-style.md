[Català](custom-style.md) | [Castellano](../../es/admin/custom-style.md) | [English](../../en/admin/custom-style.md)

---

# Estil personalitzat (colors del centre)

L'EMS es pot mostrar amb els colors i l'aspecte del centre mitjançant un full d'estil (CSS). L'estil afecta la pantalla d'entrada, l'EMS i el portal de famílies i alumnes. Només canvia l'aspecte: no amaga cap opció ni modifica cap dada.

Només ho pot configurar l'administrador.

## Activar l'estil

1. Aneu a **Configuració** i obriu l'apartat de l'EMS.
2. A **Aparença**, marqueu **Estil personalitzat**.
3. Desplegueu **Full d'estil (CSS)** i enganxeu-hi el full. El de l'Institut Puig Castellar és al fitxer [institute.css](https://github.com/ElPuig/EMS/blob/main/static/src/custom_style/institute.css).
4. Deseu i recarregueu la pàgina.

![L'opció Estil personalitzat a la configuració, amb el full d'estil desplegat](../../assets/admin/admin-custom-style.png)

Per tornar a l'aspecte d'Odoo, desmarqueu l'opció i deseu. El full es conserva.

## Si una pantalla deixa de funcionar

Afegiu `?ems_nocss=1` al final de l'adreça (per exemple, `https://el-vostre-ems/odoo/settings?ems_nocss=1`). La pàgina es carrega sense l'estil i podeu corregir el full o desactivar-lo.

## Colors dels gràfics

Els colors de les barres, les línies i els sectors dels gràfics també es canvien des del full, amb una línia com aquesta:

```css
body.o_web_client { --ems-chart-color-1: #970a2c; --ems-chart-color-2: #e58a12; --ems-chart-color-3: #2b6cb0; }
```

Els colors s'escriuen en format `#rrggbb` i es numeren des de l'1 sense saltar-ne cap. Si hi ha més sèries que colors, es tornen a fer servir des del primer.
