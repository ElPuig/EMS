[Català](../../ca/admin/equipment.md) | [Castellano](equipment.md) | [English](../../en/admin/equipment.md)

---

# Inventario de portátiles

Qué portátiles tiene el centro, dónde están y si siguen ahí. Todo está en el menú **Equipamiento**.

**Quién lo usa:** la coordinación TAC (lo puede hacer todo), Dirección y jefatura de estudios (registrar, editar, contar y dar de baja) y Secretaría (solo consulta).

---

## Consultar los portátiles

**Equipamiento → Inventario → Equipamiento**

Busca por número de serie, código SACE, modelo o lugar. Los filtros separan los portátiles del alumnado y los del profesorado, los que no se han verificado y los que están de baja.

![Lista de portátiles](../../assets/admin/admin-equipment-list.png)

---

## Leer una etiqueta

**Equipamiento → Inventario → Leer una etiqueta**

1. Escribe el número de serie, usa el lector de códigos de barras o haz clic en **Cámara** y enfoca el código.
2. Si el portátil está registrado, se abre su ficha.
3. Si no lo está, se abre una ficha nueva con el número de serie puesto: revísalo, complétala y guarda.

![Leer una etiqueta](../../assets/admin/admin-equipment-scan.png)

> La cámara del móvil solo funciona si has entrado en EMS por la dirección habitual (https).

---

## La ficha de un portátil

![Ficha de un portátil](../../assets/admin/admin-equipment-form.png)

- **Para**: si se presta al alumnado o al profesorado. Hay que indicarlo antes de poner la dirección de VPN.
- **Dirección de VPN**: la que reparte la coordinación TAC. No se puede repetir ni quedar fuera de los rangos de su colectivo.
- **Usuario del portátil**: el que hay creado. EMS lo actualiza cuando se prepara un préstamo. En un portátil que ya usaba alguien antes, escríbelo a mano o en la columna `installed_username` de la importación: si está vacío, Ansible lo instala desde cero.
- **Lugar**: el aula o el almacén donde se guarda.
- **Préstamo actual**: quién lo tiene. La pestaña **Préstamos** guarda su historial. Para prestarlo, haz clic en **Acciones → Presta** (ver [Préstamo de portátiles](equipment-loans.md)).
- **Visto por última vez**: el último día que alguien leyó su etiqueta. Si está vacío, nadie ha comprobado todavía que esté en el centro.

---

## Importar los portátiles que ya tenéis

1. En la lista, haz clic en la rueda dentada ⚙ → **Importar registros**.
2. Descarga la **Plantilla para el equipamiento** y rellena una fila por portátil. Solo el número de serie (`serial`) es obligatorio.
3. En la columna `audience` escribe `student` (alumnado) o `staff` (profesorado).
4. Sube el fichero, haz clic en **Probar** y, si no hay errores, en **Importar**.

Los portátiles importados quedan sin verificar hasta que alguien lee su etiqueta.

---

## Contar lo que hay en un lugar

**Equipamiento → Inventario → Recuentos**

1. Haz clic en **Nuevo** y elige el lugar.
2. Lee las etiquetas una por una. Para cada una, EMS dice si está en su sitio, si es de otro lugar, si está de baja o si no está registrada.
3. Si no está registrada, haz clic en **Registrar** en su línea.
4. La pestaña **Pendientes de leer** muestra lo que falta.
5. Haz clic en **Terminar el recuento**.

Al terminar, todo lo leído queda registrado en ese lugar con la fecha de hoy, y lo que no se ha leído sale como **Falta**. Si se lee un portátil prestado, consta como **Prestado** y no cambia de lugar. Ningún portátil se da de baja solo.

![Recuento de un aula](../../assets/admin/admin-equipment-count.png)

---

## Dar de baja un portátil

1. En la ficha, haz clic en **Acciones → Dar de baja**. Para varios a la vez, márcalos en la lista.
2. Elige el motivo (robado, perdido, retirado, devuelto a la Generalitat...), la fecha y los detalles, como el número de denuncia.

Si recibís otro en su lugar después de una avería, elige **Sustituido por una avería** e indica el nuevo en **Sustituido por**. Para una denuncia o la aseguradora, consulta [Recepción de portátiles y albaranes](equipment-delivery.md).

Si el portátil está prestado, registra antes su devolución, salvo que lo hayan robado o se haya perdido.

La ficha se conserva con todo el historial. Para encontrarla, usa el filtro **De baja**.

- **Deshacer la baja**: el portátil vuelve al inventario, sin lugar.
- **Liberar sus direcciones**: permite dar su VPN a otro portátil. Hazlo solo cuando se haya revocado su clave.

---

## Configuración (coordinación TAC)

- **Equipamiento → Configuración → Rangos de VPN**: la primera y la última dirección reservadas para el alumnado y para el profesorado. Cada colectivo puede tener más de uno. Mientras no haya ninguno, se acepta cualquier dirección.
- **Equipamiento → Configuración → Categorías**: para controlar otras cosas además de los portátiles. Desmarca **Tiene número de serie** si se identifican con un código propio (llaves, por ejemplo).

![Rangos de VPN](../../assets/admin/admin-equipment-vpn.png)

---

[← Volver al índice](index.md)
