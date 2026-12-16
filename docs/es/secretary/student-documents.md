[Català](../../ca/secretary/student-documents.md) | [Castellano](student-documents.md) | [English](../../en/secretary/student-documents.md)

---

# Revisar los documentos del alumnado

Esta guía explica cómo revisar los documentos que envían alumnos y familias — DNI/NIE, tarjeta sanitaria, IBAN y justificantes de bonificaciones/exenciones — y qué ocurre al aprobar, rechazar o reabrir un documento.

---

## Contenido

1. [Dónde se revisan los documentos](#dónde-se-revisan-los-documentos)
2. [Añadir un documento que la familia ha enviado por correo](#añadir-un-documento-que-la-familia-ha-enviado-por-correo)
3. [Aprobar, rechazar, cancelar](#aprobar-rechazar-cancelar)
4. [Qué hace aprobar un IBAN](#qué-hace-aprobar-un-iban)
5. [Qué hace aprobar un documento de beneficio](#qué-hace-aprobar-un-documento-de-beneficio)
6. [Qué hace aprobar un DNI, pasaporte o tarjeta sanitaria](#qué-hace-aprobar-un-dni-pasaporte-o-tarjeta-sanitaria)
7. [Notificaciones](#notificaciones)
8. [Descargar las credenciales de Google](#descargar-las-credenciales-de-google)

---

## Dónde se revisan los documentos

Ve a **Gestión académica > Documentos del alumnado**. La lista se abre mostrando solo las tramitaciones **Pendientes** por defecto (quita el filtro para verlas todas). Esta es la única pantalla donde se revisan los documentos. Al abrir un documento, su fichero se ve bajo los datos cuando es un PDF o una imagen, así que lo podéis revisar sin descargarlo. La lista de la ficha del alumno (sección **Documentación** de la pestaña **Secretaría**) muestra sus documentos y sirve para añadir otros nuevos (ver la sección siguiente).

![Lista de documentos del alumnado filtrada por Pendiente, con los iconos de aprobar (✓) y rechazar (✗) en cada fila](../../assets/secretary/documents-01-pendents.png)

## Añadir un documento que la familia ha enviado por correo

Cuando una familia no consigue subir un documento desde el portal y os lo envía por correo (DNI, tarjeta sanitaria, IBAN, justificante de una bonificación...), lo podéis registrar vosotros en la ficha del alumno:

1. Abre la ficha del alumno y ve a la pestaña **Secretaría**.
2. En la sección **Documentación**, pulsa **Añadir una línea**.
3. Elige el **Tipo de documento** y rellénalo:
   - **Cuenta bancaria (IBAN):** el IBAN, el titular de la cuenta y, si procede, la fecha de caducidad.
   - **Bonificación / Exención:** el tipo de bonificación y el fichero del justificante.
   - **DNI / NIE, Pasaporte o Tarjeta sanitaria (TIS):** el número del documento, el fichero y, si procede, la fecha de caducidad.
   - **Cualquier otro tipo:** el fichero (el PDF o la imagen que os han enviado) y, si procede, la fecha de caducidad.
4. Pulsa **Guardar y cerrar** y guarda la ficha del alumno.

![Ventana para añadir un documento desde la ficha del alumno](../../assets/secretary/documents-03-afegir.png)

El documento queda **aprobado** directamente, porque ya lo habéis revisado vosotros: no genera ninguna tarea de revisión ni envía ningún correo a la familia. Tiene los mismos efectos que aprobarlo (un IBAN pasa a ser la cuenta bancaria activa del alumno, una bonificación se añade a sus beneficios, el número de un documento de identidad se copia a la ficha del alumno) y sustituye al documento aprobado anterior del mismo tipo. Una vez guardado, el tipo, el fichero y los datos ya no se pueden cambiar: si hay que corregirlo, añadid uno nuevo.

## Aprobar, rechazar, cancelar

- **Aprobar** (✓ desde la lista, o el desplegable **Acciones** de la ficha): marca el documento como revisado y aplica sus efectos (ver más abajo). Si ya había otro documento del mismo tipo aprobado para ese alumno, se elimina automáticamente — solo se conserva el último aprobado.
- **Rechazar** (✗ desde la lista, o el desplegable **Acciones**): escribe primero el motivo (en el campo **Motivo de rechazo**) — un solo clic en Rechazar cierra inmediatamente la tramitación, no hay ningún paso de confirmación aparte.
- **Cancelar envío**: en el desplegable **Acciones** de la ficha, cuando hay que retirar una tramitación sin marcarla como rechazada (por ejemplo, se subió por error).
- **Reabrir para revisión**: disponible en un documento aprobado o rechazado, por si hay que revisar una decisión — reabre la revisión (se asigna una nueva tarea a los revisores).

![Un documento de IBAN pendiente, con el desplegable Acciones abierto (Aprobar, Rechazar, Cancelar envío) y el campo Motivo de rechazo](../../assets/secretary/documents-02-revisio.png)

## Qué hace aprobar un IBAN

Aprobar un documento de IBAN lo marca como la cuenta bancaria activa del alumno: cualquier otra cuenta que tuviera se desactiva, y esta queda marcada como utilizable para pagos por domiciliación. Si el mismo IBAN ya estaba registrado (inactivo), se reactiva con el nombre del titular actualizado en lugar de crear uno duplicado.

Solo puedes tener **una tramitación de IBAN pendiente** por alumno a la vez — una segunda queda bloqueada hasta que la primera se aprueba, rechaza o cancela.

## Qué hace aprobar un documento de beneficio

Aprobar un documento de bonificación/exención crea la entrada correspondiente en los beneficios del alumno (ver [Gestión de contactos de alumnado y familia](student-contacts.md#bonificaciones-y-exenciones)), sustituyendo cualquier beneficio anterior del **mismo** tipo — un alumno puede tener varios beneficios activos de tipos distintos a la vez (por ejemplo, familia numerosa **y** una beca), de modo que aprobar uno nunca elimina otro no relacionado.

## Qué hace aprobar un DNI, pasaporte o tarjeta sanitaria

La familia escribe el número del documento cuando sube el escaneo. Antes de aprobarlo, comprobad que coincide con la copia, que el formulario muestra bajo los datos (**Previsualización del documento**) cuando es un PDF o una imagen, sin tener que descargarla: mientras el documento está pendiente, podéis corregir el campo **Número del documento** en el formulario. Al aprobarlo, el número se copia a la ficha del alumno (DNI/NIE, pasaporte o tarjeta sanitaria) y sustituye al que había. Cuando un DNI sustituye a un NIE, el NIE se conserva en el campo **DNI/NIE anterior** del alumno. Un DNI/NIE con la letra de control incorrecta no se acepta, ni en el portal ni aquí.

![Un DNI pendiente con el número que ha escrito la familia, que podéis corregir antes de aprobarlo, y el escaneo debajo](../../assets/secretary/documents-04-numero.png)

## Notificaciones

El alumno recibe un correo cuando su documento se aprueba o rechaza. Los revisores (configurados en *Gestión académica > Configuración > Matrícula > Asignación de tareas*) reciben una tarea pendiente en lugar de un correo por cada nueva tramitación pendiente — consulta tus Actividades para ver "Review document: ...".

## Descargar las credenciales de Google

Para descargar de golpe el PDF de credenciales de Google de varios alumnos: en **Comunidad educativa → Estudiantes → Listado de estudiantes**, en vista de lista, marca los alumnos, abre **Acciones** y pulsa **Descargar credenciales de Google**. Se descarga un ZIP con un PDF por alumno.

---

[← Volver al índice de Secretaría](index.md)
