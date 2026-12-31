[Català](../../ca/secretary/student-contacts.md) | [Castellano](student-contacts.md) | [English](../../en/secretary/student-contacts.md)

---

# Gestión de contactos de alumnado y familia

Esta guía explica cómo gestionar los contactos de tipo **alumno, familia, aspirante y proveedor**: cómo cambia el tipo de contacto a medida que avanza por el centro, cómo vincular un familiar a un alumno y cómo registrar bonificaciones y exenciones.

---

## Contenido

1. [Tipos de contacto](#tipos-de-contacto)
2. [La ficha del alumno](#la-ficha-del-alumno)
3. [Añadir un contacto familiar a un alumno](#añadir-un-contacto-familiar-a-un-alumno)
4. [Contactos familiares sin nombre](#contactos-familiares-sin-nombre)
5. [Matricular a un alumno en asignaturas](#matricular-a-un-alumno-en-asignaturas)
6. [Bonificaciones y exenciones](#bonificaciones-y-exenciones)
7. [Filtros aplicados al abrir la lista de alumnado](#filtros-aplicados-al-abrir-la-lista-de-alumnado)
8. [Columnas que se muestran en la vista de lista de alumnado](#columnas-que-se-muestran-en-la-vista-de-lista-de-alumnado)
9. [Campos que solo ven admin/secretaría/Jefatura de Estudios/tutores](#campos-que-solo-ven-adminsecretaríajefatura-de-estudiostutores)

---

## Tipos de contacto

Cada persona o entidad en EMS es un contacto con un **tipo**: Alumno, Familia, Aspirante, Extitulado, Baja o Proveedor. El tipo de un contacto cambia automáticamente a medida que avanza por su recorrido habitual — un aspirante pasa a alumno una vez admitido, un alumno pasa a extitulado (si se ha graduado) o baja (si no lo ha hecho) al marcharse, y ambos pueden volver a ser alumno en una nueva matrícula. Añadir un contacto nuevo bajo un alumno o proveedor existente (desde la pestaña "Contactos y direcciones") le asigna automáticamente el tipo Familia o Proveedor — nunca hace falta elegirlo manualmente ahí.

**ID de estudiante (IDALU).** Rellene el campo **ID de estudiante** (en la parte superior de la ficha, columna **Identificación**) al crear un alumno: EMS no guarda un alumno nuevo sin él. Cada IDALU pertenece a un único contacto de todo el centro, archivados incluidos — si escribe uno que ya está en uso, EMS le indica qué contacto lo tiene (por ejemplo, un antiguo alumno que vuelve): abra esa ficha en lugar de crear una nueva. Una vez un alumno tiene ID de estudiante, se puede corregir, pero ya no se puede volver a dejar vacío.

Una ficha de alumno que ya existía sin ID de estudiante sigue funcionando con normalidad — edición, cambio de curso, baja, graduación — no hace falta rellenarlo a mano solo porque falte; EMS lo guardará la próxima vez que disponga de uno para ese alumno.

> **Desde la versión 18.0.0.25.0:** el ID de estudiante es obligatorio para los alumnos nuevos y único para todos los contactos.

**Número de expediente.** El campo **Número de expediente** (columna **Identificación**, debajo del ID de estudiante) recoge el número correlativo que el centro asigna a cada alumno nuevo. Es un número entero y cada número pertenece a un único contacto de todo el centro, archivados incluidos: si escribe uno que ya está en uso, EMS le indica qué contacto lo tiene. Solo pueden cambiarlo la secretaría, la jefatura de estudios y la administración. Para rellenarlo de muchos alumnos a la vez, use [Actualizar datos del alumnado desde un CSV](student-update-csv.md). En la lista de alumnado, el filtro **Sin número de expediente** muestra los alumnos que todavía no lo tienen; para encontrar a un alumno por su número, escríbalo en la barra de búsqueda.

**DNI/NIE anterior.** El campo **DNI/NIE anterior** (columna **Identificación**, debajo del DNI/NIE) conserva el documento de identidad que tenía el alumno antes del actual, normalmente el NIE de un alumno que después ha obtenido el DNI. EMS lo rellena solo la primera vez que sustituye un NIE por un DNI en el campo **Documento de identidad (DNI/NIE)**, llegue como llegue el cambio (en la ficha, al aprobar un documento DNI/NIE, desde los datos de contacto de la familia o con una importación de Esfera). Una vez tiene un valor, no hay nada automático: puede cambiar los dos campos libremente y, si los cambia a la vez, EMS guarda exactamente lo que ha escrito. Solo pueden cambiarlo la secretaría, la jefatura de estudios y la administración; el tutor del alumno lo ve solo de lectura. El alumno también se encuentra por este número en la barra de búsqueda, y un certificado hecho con el documento anterior se acepta como suyo.

> Cómo marcar una graduación o tramitar una baja, y todo lo que ocurre con los datos de un alumno al hacerlo, se documenta en [Marcar una graduación y tramitar una baja](graduation-withdrawal.md).

## La ficha del alumno

La parte superior de la ficha reúne los datos del alumno sin tener que cambiar de pestaña:

- **Nombre** y **Apellidos**, con el **Correo personal** y el **Correo corporativo** debajo. Un nombre escrito todo en mayúsculas o todo en minúsculas se guarda con las iniciales en mayúscula ("ASHLEY BUENO" pasa a "Ashley Bueno"); si mezcla mayúsculas y minúsculas, se guarda tal como se ha escrito.
- Tres columnas: **Contacto** (dirección, teléfonos e idioma), **Identificación** (DNI/NIE, DNI/NIE anterior, pasaporte, identificador de estudiante, número de expediente, identificación médica, NUSS y matrícula del vehículo) y **Datos personales** (fecha de nacimiento, si es mayor de edad, país de nacimiento, ciudadanía, beneficios y necesidades específicas de apoyo educativo).
- **Autorizaciones**: el resumen Sí/No de los derechos de imagen, las excursiones escolares, los datos de salud, compartir con la familia y salir del centro.

![Parte superior de la ficha de un alumno: nombres, correos, las columnas Contacto, Identificación y Datos personales, y el resumen de autorizaciones](../../assets/secretary/fitxa-alumne-01-capcalera.png)

La **fecha de nacimiento** es obligatoria para dar de alta un alumno/a nuevo: sin ella, EMS lo trata como menor de edad. Un alumno/a que no la tiene muestra un aviso en la parte superior de la ficha hasta que se rellena, y el filtro **Sin fecha de nacimiento** de la lista de alumnos los muestra todos.

Debajo están las pestañas: **Horario** (la que se abre por defecto), **Estudios** (grupo, matrícula por asignaturas e histórico académico), **Contactos y direcciones** (familiares), **Secretaría** (lista de autorizaciones, bonificaciones y exenciones, documentación y cuentas bancarias) y las notas: consulta [Notas públicas y notas privadas del alumno](../teachers/student-notes.md).

## Añadir un contacto familiar a un alumno

Abre la ficha del alumno y, en la pestaña **Contactos y direcciones**, haz clic en **Añadir contacto**:

![Pestaña Contactos y direcciones con el botón Añadir contacto y los familiares, cada uno con su papelera](../../assets/tutors/contactes-familia-01-pestanya.png)

- Elige la **relación** (Padre, Madre, Tutor legal, Hermano/a…).
- Puedes elegir un contacto **ya existente** en EMS, o rellenar los datos de uno **nuevo** — un contacto nuevo necesita como mínimo un nombre o apellido, un documento de identificación (DNI/NIE o pasaporte) y una vía de contacto (teléfono, móvil o correo).
- Guarda. La nueva relación aparece inmediatamente en la lista de contactos del alumno, con la dirección del alumno precargada (editable si el familiar vive en otro lugar).

![Ventana Nuevo contacto de alumno/a, eligiendo la relación](../../assets/tutors/contactes-familia-02-afegir.png)

La misma relación también aparece en la ficha del familiar, indicando con qué alumno(s) está relacionado.

> **Desde la 18.0.0.26.0:** cualquier dirección de correo introducida en un contacto (personal o del alumno/corporativa) debe tener un formato válido (`nombre@dominio`) — EMS no permite guardar un valor que no lo sea, como un número de teléfono escrito por error en el campo equivocado.

El **correo personal** de un alumno, aspirante o familiar no puede ser una dirección del dominio del centro (por ejemplo, `@elpuig.xeill.net`): esa es la cuenta corporativa, que EMS crea y gestiona por sí mismo (se muestra como **Correo corporativo**). EMS no permite guardarlo y pide una dirección personal.

Si el correo principal de un alumno es el mismo que el de un familiar (frecuente cuando el centro recibe una sola dirección para toda la familia), la ficha del alumno muestra un aviso amarillo en la parte superior. No bloquea nada: el usuario del portal con ese correo es de la familia, y el alumno entra con la cuenta del centro. Ved [Cuando el alumno y la familia comparten el correo](../tutors/acces-portal.md#cuando-el-alumno-y-la-familia-comparten-el-correo).

**Para quitar un familiar**, pulsa el icono de la papelera de su fila y confirma con **Aceptar**. El familiar deja de estar vinculado al alumno. Si no queda relacionado con ningún otro alumno y no tiene usuario (acceso al portal), también se borra su contacto; si no, se conserva.

## Contactos familiares sin nombre

Cuando de un familiar solo se ha escrito una palabra, EMS la guarda como **Apellidos** y deja el **Nombre** vacío. A menudo esa palabra es el nombre, pero EMS no puede saberlo: hay que revisarlo a mano.

1. Ve a **Comunidad educativa > Familias**, abre el desplegable de la barra de búsqueda y elige el filtro **Solo apellidos**. La lista muestra todos los familiares activos con el campo **Nombre** vacío. La columna **Nombre** de la lista muestra el nombre completo, que en estos contactos son solo los apellidos.
2. Abre un contacto. **Nombre** y **Apellidos** están en la parte superior de la ficha.
3. Escribe cada parte en su campo y guarda. Si la palabra era el nombre, pásala a **Nombre** y escribe los apellidos en **Apellidos** (o déjalo vacío si todavía no los sabes). EMS guarda cada parte en el campo donde la has escrito.

Cuando un contacto ya tiene nombre, deja de aparecer en esta lista.

![Lista de familias con el filtro Solo apellidos aplicado: tres contactos con una sola palabra como nombre completo](../../assets/secretary/families-01-nomes-cognoms.png)

El filtro solo lo ven la secretaría, la jefatura de estudios, la dirección y la administración, que son quienes pueden corregir cualquier contacto familiar.

## Matricular a un alumno en asignaturas

El grupo principal de un alumno (pestaña **Estudios**) no lo matricula por sí solo en ninguna asignatura — es un paso independiente, justo debajo, en la misma pestaña: añade una línea por asignatura, eligiendo la asignatura y el grupo en el que se imparte (normalmente el grupo principal del alumno, pero uno distinto si cursa la asignatura en otro grupo, por ejemplo un grupo de refuerzo). Una vez añadida una asignatura aquí, el alumno empieza a aparecer en las hojas de asistencia y en las sesiones de evaluación de esa asignatura. Una asignatura ya añadida no se puede volver a elegir — desaparece automáticamente de la lista de selección.

La lista de selección solo ofrece asignaturas del estudio del alumno (a un alumno de DAM nunca se le ofrece una asignatura de GA). Al elegir una asignatura, el grupo se rellena solo con el curso en el que la ofrece la plantilla de matrícula del estudio: una asignatura de 1º añadida a un alumno de 2º va al grupo equivalente de 1º (la misma letra, o el primer grupo de ese curso), y cualquier otra asignatura se queda en el grupo principal del alumno. Después puedes cambiar el grupo a mano; si antes de elegir la asignatura habías escogido un grupo de refuerzo, se mantiene.

Eliminar una línea de asignatura queda bloqueado una vez que el alumno ya tiene notas registradas para ella, para evitar perder trabajo evaluado sin querer — desmatricula antes de que se introduzca ninguna nota si hace falta corregir un error.

**Solo Secretaría y Administración pueden añadir, quitar o cambiar las matrículas** (la asignatura o el grupo). Para indicar a qué sesiones asiste el alumno (repartir una asignatura entre grupos, o marcarla como no presencial), usa el horario personalizado, que también pueden hacer el tutor/a y los cargos por encima: ver [Horario personalizado de un alumno](../tutors/custom-schedule.md).

> **Nota:** desde la versión 18.0.0.33.0, la Jefatura de Estudios y el profesorado tutor ya no pueden añadir ni quitar matrículas.

**Cambiar el grupo principal de un alumno también mueve sus matrículas por asignatura.** Si cambias el campo **Grupo principal** (pestaña Estudios), cualquier matrícula que estuviera en el grupo antiguo pasa automáticamente al grupo nuevo — una asignatura ya matriculada a través de un grupo distinto (por ejemplo, un grupo de refuerzo) se mantiene igual. Esto se rechaza, por el mismo motivo que arriba, si alguna asignatura del grupo antiguo ya tiene notas registradas. El tutor/a del grupo (y los cargos por encima) también puede hacerlo para sus alumnos, pero solo a un grupo equivalente: mismo estudio, curso y turno — ver [Cambiar el grupo de un alumno](../tutors/change-student-group.md).

**Cambiar el estudio de un alumno actualiza sus matrículas por asignatura a partir de la plantilla de matrícula del nuevo estudio.** Cambia el campo **Estudios** en sí (no solo el Grupo principal) y, al guardar, EMS elige automáticamente el primer grupo del nuevo estudio (por orden alfabético) como nuevo Grupo principal y regenera las líneas de matrícula por asignatura a partir de la plantilla de matrícula configurada para ese estudio y curso — las mismas asignaturas que ofrecería una propuesta de matrícula para ese estudio/curso. Si el nuevo estudio todavía no tiene ningún grupo, no se matricula nada automáticamente hasta que se cree uno; añade entonces las líneas de asignatura a mano. Las matrículas antiguas que no formen parte de la nueva plantilla se eliminan, salvo las que ya tengan notas registradas — esas se mantienen tal cual y se anotan en el registro de mensajes (chatter) del alumno para que las revises a mano. Si el alumno ya tenía Grupo principal y cambias **Estudios** y **Grupo principal** a la vez en el mismo guardado, sus matrículas antiguas se mueven al grupo nuevo en lugar de regenerarse a partir de la plantilla — ver "Cambiar el grupo principal de un alumno" justo arriba.

**La misma colocación automática también ocurre al colocar a un alumno por primera vez** — ya sea al crear la ficha de un alumno nuevo, o al rellenar el campo **Estudios** de un alumno o solicitante existente que nunca había tenido Grupo principal. Pon **Estudios** (dejando el Grupo principal vacío) y, al guardar, EMS elige automáticamente el Grupo principal y genera las matrículas por asignatura a partir de la plantilla de ese estudio — sin ningún paso adicional. **También puedes rellenar tú mismo el Grupo principal en el mismo guardado** (la forma habitual de completar la pestaña Estudios en orden) — como no hay ningún grupo anterior del que mover matrículas, EMS igualmente genera las matrículas por asignatura a partir de la plantilla, usando el Grupo principal que hayas elegido.

## Bonificaciones y exenciones

Los **beneficios** de cuota de un alumno (bonificaciones, que descuentan parte de la cuota de matrícula, y exenciones, que la eximen totalmente) se registran en la pestaña **Secretaría** de la ficha del alumno:

- Añade una línea por beneficio, eligiendo su **tipo** (familia numerosa, familia monoparental, beca del ministerio, discapacidad, otros) y adjuntando el **documento justificativo**.
- La **fecha de renovación/revisión** se precarga automáticamente (9 meses para una beca, 2 años para el resto) pero se puede ajustar.
- El distintivo de **Beneficios** del alumno (visible en la ficha) refleja el beneficio de mayor prioridad registrado: una exención siempre tiene preferencia sobre una bonificación.

Las bonificaciones y exenciones son datos económicos de la familia: solo las ven administración, secretaría, la jefatura de estudios, orientación, convivencia y el tutor/a del alumno (con los cargos por encima de él/ella). El resto del profesorado no ve esta sección, solo el distintivo **Beneficios** de la parte superior de la ficha.

![Pestaña Secretaría con dos beneficios registrados, su categoría, documento y fecha de renovación](../../assets/secretary/contactes-01-bonificacions.png)

Que un beneficio cambie realmente la cuota de matrícula depende del estado de la matrícula correspondiente: un beneficio registrado **antes** de que la matrícula se confirme se aplica a ella inmediatamente; uno registrado **después de confirmarla** no modifica retroactivamente su importe — hay que volver a aplicarlo explícitamente (desde la matrícula). Consulta el manual de la matrícula para esa acción.

## Filtros aplicados al abrir la lista de alumnado

La barra de búsqueda se abre con dos filtros ya aplicados: **Alumnado**, que oculta al alumnado antiguo, y **Mi alumnado**, que limita la lista a los grupos de quien esté conectado. Como secretaría y administración no están asignadas a ningún grupo, **Mi alumnado** no te oculta nada — con el filtro puesto la lista muestra igualmente todo el alumnado. Quita cualquiera de los dos filtros haciendo clic en su **×**.

Para encontrar a un alumno, escribe en la barra de búsqueda su nombre, el ID de estudiante (IDALU), el DNI/NIE (el actual o el anterior) o el número de expediente y pulsa Intro.

## Columnas que se muestran en la vista de lista de alumnado

Cambiar la pantalla de Alumnado de vista Kanban a vista de Lista muestra, por defecto, la mayoría de campos ya usados en la exportación oficial de datos de alumnado del centro (documento de identidad/DNI-NIE, número de expediente, fecha de nacimiento, si el alumno es mayor de edad, número de la seguridad social, nacionalidad, dirección y código postal), más los cinco distintivos de autorización (derechos de imagen, salidas escolares, datos de salud, compartir con la familia, salir del centro). Cualquier columna se puede ocultar — haz clic en el icono a la derecha de las cabeceras de columna y desmarca las que no necesites; la elección se recuerda para tu próxima visita.

## Campos que solo ven admin/secretaría/Jefatura de Estudios/tutores

Los datos personales (dirección y teléfonos del alumno, documentos, fecha de nacimiento, información médica, necesidades específicas de apoyo educativo) quedan ocultos para cualquier persona que no sea admin, secretaría, Jefatura de Estudios/Jefatura de Estudios Adjunta/Dirección, ni el tutor propio del alumno. El resto del profesorado ve, solo en lectura, los dos correos, el identificador de estudiante, el número de expediente, si es mayor de edad, el distintivo de beneficios y el resumen de autorizaciones; para llamar a casa tiene los teléfonos de los familiares en la pestaña **Contactos y direcciones**. Jefatura de Estudios/Jefatura de Estudios Adjunta/Dirección tienen el mismo acceso completo que secretaría aquí, para **cualquier** alumno de todo el centro, no solo sus propios tutorizados. Un tutor también puede editar la ficha de un alumno que tutoriza y la de sus familiares, pero ve un conjunto de campos editables más reducido que secretaría/admin/Jefatura de Estudios. También puede añadir y quitar los contactos familiares de los alumnos que tutoriza. Orientación ve y edita las necesidades específicas de apoyo educativo de cualquier alumno.

---

[← Volver al índice de Secretaría](index.md)
