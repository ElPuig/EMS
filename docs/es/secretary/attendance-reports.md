[Català](../../ca/secretary/attendance-reports.md) | [Castellano](attendance-reports.md) | [English](../../en/secretary/attendance-reports.md)

---

# Informes de asistencia

**Asistencia → Informes** abre la pantalla de **Informes de asistencia**: una tabla dinámica que puedes explorar y exportar tú mismo, además de 3 informes PDF imprimibles (por grupo, por alumno, por asignatura) accesibles desde su cabecera.

**Rol necesario:** Secretaría

---

## Explorar los informes de asistencia

1. Ve a **Asistencia → Informes**. Se abre directamente con una **tabla dinámica**, mostrando **todo el centro** por defecto.
2. La tabla agrupa por **asignatura y luego por alumno**. Se abre desplegada hasta los alumnos; haz clic en una fila para plegarla o desplegarla. Cuando hay demasiadas filas para mostrarlas todas a la vez, un aviso azul indica que algunas se han plegado: despliega las que necesites o acota la tabla con los filtros. El número principal es el **% de faltas por alumno** — la columna **Número** (las sesiones contabilizadas) y el **Recuento de strikes** se muestran al lado, así puedes saber si un 33% sale de 3 sesiones o de 30, y si viene acompañado de strikes disciplinarios. Una asignatura que el horario divide en partes impartidas por separado (su **tema**, por ejemplo la Educación física de un módulo de CFGB) aparece como una asignatura propia, «Asignatura - Tema».

   ![Tabla dinámica de los informes de asistencia, desplegada por asignatura y alumno](../../assets/teachers/informes-01-taula-dinamica.png)
3. Usa la barra de búsqueda para filtrar más (por alumno, grupo, asignatura o estado), y **Agrupar por** para cambiar cómo se pliega la tabla. El grupo es el del alumno en la fecha de cada sesión: una sesión compartida por varios grupos cuenta a cada alumno solo en su grupo.
4. Usa el icono de **hoja de cálculo/descarga** de la cabecera para exportar la tabla dinámica actual a Excel.
5. Cambia a la vista de **gráfico** (iconos arriba a la derecha) para ver un resumen visual — por defecto muestra el **% de absentismo por asignatura**, así puedes detectar de un vistazo qué asignaturas tienen más absentismo. El gráfico muestra una medida a la vez — usa el desplegable **Medidas** de su cabecera para cambiar a **Recuento de strikes** si quieres ver los strikes disciplinarios por asignatura.

---

## Desde la ficha del alumno

Para consultar la asistencia de un solo alumno, abre su ficha y haz clic en el botón **Asistencia** de la parte superior, junto a **Reuniones** y **Relaciones**. Se abre la misma tabla dinámica, ya filtrada por ese alumno (el filtro **Alumno** de la barra de búsqueda, que puedes quitar con su **×**). Verás todas las asignaturas de ese alumno. La vista de gráfico y los informes PDF funcionan exactamente como se describe en este manual.

![El botón Asistencia en la ficha del alumno](../../assets/tutors/tutor-informes-02-boto-fitxa.png)

![Tabla dinámica de asistencia filtrada por un alumno](../../assets/tutors/tutor-informes-03-alumne.png)

---

## Imprimir un informe PDF

En la pantalla de **Informes de asistencia**, haz clic en el botón de la **impresora**, el último de la fila de encima de la tabla (junto al de descarga), también en la vista de gráfico. También está en el menú **⚙ (engranaje)**, como **Imprimir informe de asistencia**. Si la tabla está filtrada por un alumno, un grupo o una asignatura (en la barra de búsqueda), el formulario se abre en ese informe con el filtro ya elegido: desde la ficha de un alumno, por ejemplo, es el informe de ese alumno. En el formulario, elige el **Tipo de informe** — por grupo, por alumno o por asignatura — y los campos se adaptan a tu elección. Las listas ofrecen exactamente los alumnos, grupos y asignaturas que ves en la tabla dinámica (solo el curso actual), y el PDF incluye las mismas sesiones que la tabla.

**Informe de asistencia (por grupo):**
1. Selecciona un **Grupo**.
2. El **Tutor/a** y las fechas **Desde**/**Hasta** se rellenan automáticamente a partir del grupo y su rango de sesiones.
3. Haz clic en **Imprimir**. El PDF se abre con un resumen global de asistencia/ausencia, un recuento por estado y las notas de sesión registradas durante el periodo. Incluye al alumnado del grupo, según el grupo de cada alumno en la fecha de cada sesión.

   ![Formulario para imprimir el informe de asistencia, con un grupo seleccionado y los campos rellenados](../../assets/teachers/informes-02-imprimir.png)

**Informe de asistencia (por alumno):**
1. Selecciona un **Alumno**.
2. El **Tutor/a** y las fechas **Desde**/**Hasta** se rellenan automáticamente a partir del alumno y su rango de sesiones.
3. Haz clic en **Imprimir**. El PDF se abre con un resumen global de asistencia/ausencia, un recuento por estado y las notas de sesión registradas durante el periodo.

**Informe de asistencia (por asignatura):**
1. Selecciona una **Asignatura**.
2. El campo **Grupos** se rellena automáticamente con todos los grupos que imparten esa asignatura, y **Tutores** muestra sus tutores como referencia. Quita los grupos que no quieras en el informe — **Grupos** se queda editable.
3. Las fechas **Desde**/**Hasta** se rellenan automáticamente para cubrir todo el rango de sesiones de tu selección.
4. Haz clic en **Imprimir**. El PDF se abre con un resumen global de asistencia/ausencia, un recuento por estado y las notas de sesión registradas durante el periodo.

**Para cualquier tipo de informe**, dos controles gobiernan el detalle por línea en el PDF:
- **Estados de detalle** — qué estados aparecen en las tablas "Detalles". Por defecto solo incluye estados
  de ausencia (**Falta**, **Falta justificada**, **Retraso grave**) para que el informe se mantenga de un
  tamaño razonable; añade más y aparece un aviso de que el informe puede volverse lento de generar para
  selecciones grandes.
- **Incluir los strikes** (activado por defecto) — añade tablas de los strikes disciplinarios del periodo.
- **Longitud** — un informe puede tener hasta 1.000 páginas. Si el tuyo tuviera más, un mensaje te indica
  cuántas; elige un periodo más corto, menos grupos o menos estados de detalle.

El PDF descargado lleva el nombre del informe y del alumno, grupo o asignatura seleccionados (p. ej. `Informe de asistencia_ por estudiante_Nombre_Apellido.pdf`), para poder distinguir varias descargas.

---

[← Volver a los manuales de Secretaría](index.md)
