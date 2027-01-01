[Català](../../ca/admin/equipment-external.md) | [Castellano](equipment-external.md) | [English](../../en/admin/equipment-external.md)

---

# Comparar los portátiles con INDIC y GLPI

Ver qué no cuadra entre EMS, la lista de la Generalitat (INDIC) y lo que se ha visto en la red (GLPI), y qué hay que hacer.

**Quién lo usa:** la coordinación TAC, Dirección y jefatura de estudios. Secretaría consulta los avisos.

> INDIC y GLPI solo informan: nunca cambian un préstamo ni dan de baja ningún portátil.

---

## Subir un fichero

**Equipamiento → Inventario → INDIC y GLPI → Comparar con un fichero**

1. Elige **INDIC** o **GLPI** y sube el fichero (Excel o CSV) tal como lo da la aplicación.
2. Revisa qué es cada columna. El número de serie es obligatorio; deja en blanco las que no hagan falta.
3. Haz clic en **Comparar** y después en **Ver los avisos**.

![Elegir las columnas](../../assets/admin/admin-equipment-compare.png)

- De INDIC, sube siempre la lista completa: lo que no aparece en el fichero se considera que ya no está en INDIC.
- De GLPI, incluye la fecha del último inventario.
- Elige también la columna **Tipo de equipo**: así EMS no avisa de los ordenadores de sobremesa, los proyectores y otros equipos que no lleva.
- EMS recuerda las columnas elegidas para la próxima vez.
- Solo se guardan las columnas elegidas. Los nombres, los DNI y las claves del fichero no se guardan en ningún sitio.
- Si un portátil no tiene código SACE en EMS, se copia el de INDIC.

Sube el de INDIC una vez al mes y el de GLPI, si puede ser, cada semana.

---

## Revisar los avisos

**Equipamiento → Inventario → INDIC y GLPI → Avisos**

![Avisos](../../assets/admin/admin-equipment-warnings.png)

| Aviso | Qué significa y qué hay que hacer |
|-------|-----------------------------------|
| **Robado o perdido, pero se ha visto en la red** | Se ha conectado después de la baja. Avisa a quien lleva la denuncia y no liberes su dirección de VPN. La coordinación TAC también lo recibe enseguida |
| **De baja en EMS, pero no en INDIC** | Pide que lo corrijan en INDIC |
| **Desaparecido en INDIC, pero se ha visto en la red** | Alguien lo ha usado hace poco. Localízalo y pide que lo corrijan en INDIC |
| **El código SACE no coincide** | Comprueba la etiqueta y corrige lo que esté mal |
| **Aún no aparece en INDIC** | Hace más de 3 meses que se recibió de la Generalitat. Reclámalo |
| **Sustituido, pero no se sabe por cuál** | En la ficha, rellena **Sustituido por** |
| **Preparado, pero nunca se ha visto en la red** | Hace más de una semana que se preparó. Revisa su instalación |
| **Prestado, pero hace semanas que no se ve en la red** | Hace más de 30 días. Pregunta a quien lo tiene |
| **Está en INDIC, pero no en EMS** | Búscalo en el centro y, si está, regístralo |
| **Visto en la red, pero no está en EMS** | Regístralo |

Los avisos desaparecen solos cuando se soluciona su causa. Para uno que no haya que seguir (un ordenador de aula, por ejemplo), haz clic en **No avisar más**; también puedes marcar varios a la vez.

Para recuperar un aviso, ve a **Qué dicen INDIC y GLPI**, aplica el filtro **Sin avisos**, márcalo y haz clic en **Volver a avisar**.

---

## Estados de INDIC

**Equipamiento → Parámetros → Estados de INDIC**

Los estados aparecen aquí con el primer fichero. Comprueba que **Ya no está en el centro** esté marcado solo en los que lo significan (desaparecido, baja...): así EMS sabe cuándo INDIC ya tiene registrada una baja.

---

## Tipos de equipo

**Equipamiento → Parámetros → Tipos en INDIC y GLPI**

Los tipos también aparecen con el primer fichero. Marca **Se lleva en EMS** en los que queráis controlar: EMS solo avisa de que un equipo no está registrado cuando es de uno de estos tipos.

---

[← Volver al índice](index.md)
