[Català](../../ca/admin/equipment.md) | [Castellano](equipment.md) | [English](../../en/admin/equipment.md)

---

# Inventario de portátiles

Qué portátiles tiene el centro, dónde están y si siguen ahí. Todo está en el menú **Equipamiento**.

**Quién lo usa:** la coordinación TAC (lo puede hacer todo), Dirección y jefatura de estudios (registrar, editar, contar y dar de baja) y Secretaría (solo consulta).

---

## Por dónde pasa un portátil

| Estado | Qué quiere decir | Dónde está |
|--------|------------------|------------|
| **Recibido** | Sale en un albarán y todavía no se ha leído su etiqueta | Recepción → Registro de equipos |
| **Registrado** | Ya está en EMS, pero hay que configurarlo | Configuración → Equipos por configurar |
| **Disponible** | Se puede prestar | Inventario → Equipamiento |
| **Asignado** | Se sabe para quién será, pero todavía no lo tiene | Inventario, y Configuración mientras se tiene que preparar |
| **En préstamo** | Lo tiene el alumno o la persona del personal | Inventario y Préstamos |
| **De baja** | Robado, perdido, retirado... | Inventario, con el filtro **De baja** |

EMS cambia el estado solo, según lo que se va haciendo.

---

## Consultar los portátiles

**Equipamiento → Inventario → Equipamiento**

Busca por número de serie, código SACE, modelo o lugar. De entrada se ven los disponibles, los asignados y los que están en préstamo; quita los filtros para verlos todos. Los demás filtros separan los portátiles del alumnado y los del profesorado, los que no se han verificado, los que no tienen albarán y los que están de baja.

![Lista de portátiles](../../assets/admin/admin-equipment-list.png)

---

## Encontrar un portátil por la etiqueta

**Equipamiento → Inventario → Busca por etiqueta**

Escribe el número de serie, usa el lector de códigos de barras o la cámara, o elige una foto de la etiqueta. Se abre la ficha del portátil. Si no está registrado, EMS te lo dice: regístralo en [Recepción](equipment-delivery.md).

![Encontrar un portátil por la etiqueta](../../assets/admin/admin-equipment-scan.png)

> La cámara del móvil solo funciona si has entrado en EMS por la dirección habitual (https). La foto funciona siempre.

---

## La ficha de un portátil

![Ficha de un portátil](../../assets/admin/admin-equipment-form.png)

- **Para**: si se presta al alumnado o al profesorado. Hay que indicarlo antes de poner la dirección de VPN.
- **Dirección de VPN**: la que reparte la coordinación TAC. No se puede repetir ni quedar fuera de los rangos de su colectivo.
- **Usuario del portátil**: el que hay creado. EMS lo actualiza cuando se prepara un préstamo. En un portátil que ya usaba alguien antes, escríbelo a mano o en la columna `installed_username` de la importación: si está vacío, Ansible lo instala desde cero.
- **Lugar**: el aula o el almacén donde se guarda.
- **Préstamo actual**: quién lo tiene. La pestaña **Préstamos** guarda su historial. Para prestarlo, haz clic en **Acciones → Presta** (ver [Préstamo de portátiles](equipment-loans.md)).
- **Foto de la etiqueta**: la de cuando se registró. Si no hay, se puede subir desde la pestaña.
- **Visto por última vez**: el último día que alguien leyó su etiqueta. Si está vacío, nadie ha comprobado todavía que esté en el centro.

---

## Configurar los portátiles

**Equipamiento → Configuración → Equipos por configurar** (coordinación TAC, Dirección y jefatura de estudios)

![Equipos por configurar](../../assets/admin/admin-equipment-configure.png)

La columna **Por hacer** dice qué necesita cada uno:

| Por hacer | Qué hay que hacer |
|-----------|-------------------|
| **Escribir las direcciones** | Abre su ficha y rellena **Para**, **Dirección de VPN** y **Dirección IP de Wi-Fi**, o [asígnalas a varios a la vez](#asignar-las-direcciones-a-varios-portátiles). El portátil pasa a **Disponible** |
| **Prepararlo para quien lo tendrá** | Está asignado a alguien: descarga el [fichero para Ansible](equipment-loans.md#preparar-y-entregar), ejecútalo y haz clic en **Ya está configurado** |
| **Prepararlo con el usuario invitado** | Lo mismo, con el usuario `convidat` |
| **Revisarlo: lo han devuelto** | Compruébalo y haz clic en **Ya está configurado** |
| **Cambiar la contraseña** | Descarga el fichero para Ansible, ejecútalo y haz clic en **Ya está configurado** |

La columna **Fichero de Ansible** dice si el portátil ya sale en un fichero (**Generado**) o aún no (**Sin generar**). Si después cambia el usuario, la contraseña o alguna dirección, hace falta otro fichero. Para separarlos, usa los filtros **Sin el fichero de Ansible** y **Con el fichero de Ansible**.

La columna **Reserva en Kea** dice lo mismo de la [reserva de su dirección de Wi-Fi](#reservar-las-direcciones-en-kea).

Para varios a la vez, márcalos y usa **Acciones**.

Al hacer clic en **Ya está configurado**, EMS te pide confirmación, te avisa si de alguno no se ha generado el fichero y te dice a qué estado pasa cada portátil. Cuando lo confirmas, salen de esta lista: los encontrarás en **Inventario → Equipamiento**.

![Confirmar que están configurados](../../assets/admin/admin-equipment-configured.png)

**Usuario invitado**: márcalo si el portátil tiene que funcionar con el usuario `convidat`, sin ninguna persona concreta. EMS no guarda su contraseña.

Para volver a configurar un portátil disponible, haz clic en **Acciones → Devolverlo a configuración**, en la lista del inventario o en su ficha.

### Asignar las direcciones a varios portátiles

1. Márcalos en la lista y haz clic en **Acciones → Asigna direcciones**.
2. Elige si son para el alumnado o para el profesorado. EMS propone la primera dirección de VPN libre del rango.
3. Escribe la primera dirección de Wi-Fi.
4. Revisa cuáles recibirá cada portátil y haz clic en **Asígnalas**.

![Asignar direcciones](../../assets/admin/admin-equipment-addresses.png)

Las direcciones se reparten seguidas y se saltan las que ya están ocupadas. Los portátiles que ya tienen las conservan.

### Reservar las direcciones en Kea

Con su reserva, cada portátil recibe siempre la misma dirección de Wi-Fi.

1. Ve a **Equipamiento → Configuración → Fichero para Kea**. Salen los portátiles que no tienen la reserva o que han cambiado de dirección. Para elegirlos tú, márcalos en la lista y haz clic en **Acciones → Fichero para Kea**.
2. Haz clic en **Descargar el fichero**.
3. En la configuración de Kea, añade lo que hay en el fichero a las `reservations` de la red Wi-Fi.
4. Comprueba la configuración con `kea-dhcp4 -t` y vuelve a cargarla.

![Fichero para Kea](../../assets/admin/admin-equipment-kea.png)

- Si la columna **Reserva en Kea** dice **Ha cambiado: sustituidla en Kea**, sustituye la reserva antigua: Kea no acepta la misma MAC dos veces.
- Los que no tienen la MAC o la dirección de Wi-Fi quedan fuera del fichero. Para encontrarlos, usa el filtro **Sin dirección MAC**.

---

## Importar los portátiles que ya tenéis

1. En la lista, haz clic en la rueda dentada ⚙ → **Importar registros**.
2. Descarga la **Plantilla para el equipamiento** y rellena una fila por portátil. Solo el número de serie (`serial`) es obligatorio.
3. En la columna `audience` escribe `student` (alumnado) o `staff` (profesorado).
4. Si ya están en uso, escribe también el usuario que tienen (`installed_username`): EMS da por hecha su reserva en Kea.
5. Sube el fichero, haz clic en **Probar** y, si no hay errores, en **Importar**.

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

1. En la ficha, haz clic en **Acciones → Dar de baja**. Para varios a la vez, márcalos en la lista y usa **Acciones**.
2. Elige el motivo (robado, perdido, retirado, devuelto a la Generalitat...), la fecha y los detalles, como el número de denuncia.
3. Si lo han robado o se ha perdido y ya tienes la denuncia, súbela. Si no, añádela más adelante con **Acciones → Adjunta la denuncia**: la misma sirve para varios portátiles.

Si recibís otro en su lugar después de una avería, elige **Sustituido por una avería** e indica el nuevo en **Sustituido por**. Para una denuncia o la aseguradora, consulta [Recepción de portátiles y albaranes](equipment-delivery.md).

Si el portátil está prestado, registra antes su devolución, salvo que lo hayan robado o se haya perdido.

La ficha se conserva con todo el historial. Para encontrarla, usa el filtro **De baja**.

- **Deshacer la baja**: el portátil vuelve al inventario, sin lugar.
- **Liberar sus direcciones**: permite dar su VPN y su Wi-Fi a otro portátil. Hazlo solo cuando se haya revocado su clave y quitado su reserva de Kea.

---

## Parámetros (coordinación TAC)

- **Equipamiento → Parámetros → Rangos de VPN**: la primera y la última dirección reservadas para el alumnado y para el profesorado. Cada colectivo puede tener más de uno. Mientras no haya ninguno, se acepta cualquier dirección.
- **Equipamiento → Parámetros → Categorías**: para controlar otras cosas además de los portátiles. Desmarca **Tiene número de serie** si se identifican con un código propio (llaves, por ejemplo) y **Necesita direcciones de VPN y de Wi-Fi** si no van a la red: quedan disponibles enseguida.

![Rangos de VPN](../../assets/admin/admin-equipment-vpn.png)

---

[← Volver al índice](index.md)
