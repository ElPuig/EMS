[Català](../../ca/admin/curriculum-subjects.md) | [Castellano](curriculum-subjects.md) | [English](../../en/admin/curriculum-subjects.md)

---

# Asignaturas

Las asignaturas son las **unidades de curso** individuales que componen un estudio (p. ej., Programación, Bases de datos). Cada asignatura puede pertenecer a varios estudios, tiene sus propios resultados de aprendizaje y contenidos, y es facturable automáticamente a través de las matrículas — el sistema crea y mantiene sincronizado el producto subyacente utilizado para la facturación, sin ningún paso manual.

**Rol requerido:** Administrador

---

## Acceso

Navega a: **Comunidad Educativa → Configuración → Currículum → Asignaturas**

---

## Consultar todas las asignaturas

Al abrir el menú se muestra una lista de todas las asignaturas ordenada por código. Cada fila muestra el código, el acrónimo, el nombre y los estudios a los que pertenece.

---

## Crear una asignatura

1. Haz clic en **Nuevo**.
2. Rellena los campos obligatorios:
   - **Código** *(obligatorio)*: Código oficial. Solo necesita ser único entre las asignaturas que comparten al menos un estudio — el mismo código puede reutilizarse en una asignatura que pertenezca a un estudio totalmente distinto (por ejemplo, un mismo código oficial que significa cosas distintas, con resultados de aprendizaje y horas distintas, en dos ciclos no relacionados). Guardar falla con "¡Código duplicado!" si el código ya lo usa otra asignatura que comparte un estudio con esta (o que todavía no tiene ningún estudio asignado).
   - **Acrónimo** *(obligatorio)*: Código corto que se utiliza en todo el sistema.
   - **Nombre** *(obligatorio)*: Nombre descriptivo completo.
3. Opcionalmente, rellena:
   - **Horas internas** / **Horas externas** (p. ej., horas de prácticas) — las **Horas totales** se calculan automáticamente.
   - **Créditos ECTS**.
   - **Tutoría**: marca si esta asignatura es una hora de tutoría.
   - **Lo analiza el departamento**: el departamento que [analiza sus resultados](../department_chiefs/evaluation-results.md) en todos los estudios. Rellénalo solo en las asignaturas transversales (idiomas, itinerario personal para la empleabilidad); si está vacío, lo hace el departamento que gestiona cada estudio.
4. En la pestaña **Estudios**, vincula los estudios a los que pertenece esta asignatura.
5. Usa las pestañas **Resultado de aprendizaje** y **Contenido** para construir el desglose curricular de la asignatura.
6. Opcionalmente, añade notas libres en la pestaña **Notas**.
7. Haz clic en **Guardar** (o usa las migas de pan para navegar — Odoo guarda automáticamente).

![Ficha de una asignatura, con los resultados de aprendizaje en la pestaña Resultado de aprendizaje](../../assets/admin/admin-subject-outcomes.png)

### Añadir resultados de aprendizaje

Los resultados de aprendizaje solo existen dentro de una asignatura — no hay un menú separado de "Resultados".

1. Abre una asignatura y ve a la pestaña **Resultado de aprendizaje**.
2. Haz clic en **Añadir una línea** y rellena el código, el acrónimo y el nombre directamente en la fila.
   - **Código**: debe empezar con el código de la propia asignatura (p. ej., asignatura `CFGS_ICB0`, resultado `CFGS_ICB0_RA1`) — Odoo rechaza el guardado si no es así.
3. Haz clic en el icono de lápiz (**Editar**) de una fila para abrir el formulario propio del resultado, donde también puedes gestionar sus **Criterios de evaluación** y añadir notas.
4. Guarda el formulario de la asignatura para persistir los cambios hechos en la fila.

### Añadir criterios de evaluación

Los criterios de evaluación solo existen dentro de un resultado de aprendizaje — un nivel más profundo que los propios resultados.

1. Abre una asignatura, ve a **Resultado de aprendizaje** y abre el formulario propio de un resultado (icono de lápiz).
2. En el popup del resultado, ve a la pestaña **Criterios de evaluación** y haz clic en **Añadir una línea**.
   - **Código**: debe empezar con el código del propio resultado, la misma regla que resultados-dentro-de-asignaturas.
3. Haz clic en el icono de lápiz de una fila de criterio para abrir su propio formulario y añadir notas.
4. Guarda el popup del resultado y después el formulario de la asignatura.

### Añadir contenidos

Los contenidos viven en la pestaña **Contenido**, separada de Resultado de aprendizaje, y pueden anidarse (un contenido puede tener subelementos "Composición").

1. Abre una asignatura y ve a la pestaña **Contenido**. Haz clic en **Añadir una línea** para crear un contenido de nivel superior (código, acrónimo, nombre).
2. Para añadir un subelemento bajo un contenido existente: haz clic en su icono de lápiz (**Editar**) para abrir su propio formulario, ve a la pestaña **Composición**, y haz clic en **Añadir una línea** ahí.
   - **Código**: el código de un subelemento debe empezar con el código de su padre directo — los contenidos de nivel superior no están obligados a empezar con el código de la asignatura.
3. Guarda el formulario de la asignatura (y cualquier popup abierto) para persistir los cambios.

> Al guardar se crea automáticamente un producto de facturación en segundo plano para que la asignatura pueda incluirse en matrículas. No necesitas crear ni gestionar este producto manualmente — se mantiene sincronizado cada vez que renombras la asignatura o cambias su código.

> **Asignaturas y actualizaciones.** Las asignaturas del currículo oficial vienen con la aplicación, y cada actualización restablece sus datos y los estudios a los que pertenecen. Las asignaturas propias del centro (por ejemplo, las optativas) se crean y se editan aquí: las actualizaciones no las modifican, ni tampoco los estudios a los que las asignes.

---

## Editar una asignatura

1. Abre la asignatura desde la lista.
2. Haz clic en cualquier campo para editarlo en línea, o haz clic en **Editar** si es necesario.
3. Realiza los cambios.
4. Haz clic en **Guardar**.

---

## Archivar o eliminar una asignatura

Una asignatura que ya no se imparte se archiva, no se elimina: eliminarla también eliminaría sus matrículas y asignaciones docentes.

1. Abre la asignatura (o selecciónala en la lista).
2. Haz clic en el menú **Acción** (⚙) y selecciona **Archivar**.

Una asignatura archivada ya no aparece en las listas ni en los desplegables, pero todo lo que ya la usa la sigue mostrando. Para volver a verla, abre las opciones de búsqueda (▾ a la derecha del cuadro de búsqueda) y elige el filtro **Archivado**; ábrela y usa **Acción** (⚙) → **Desarchivar** para recuperarla.

Solo puedes **Eliminar** una asignatura que todavía no use nada (por ejemplo, una creada por error). Si algo la usa, EMS no lo permite y te indica qué la usa.

Los resultados de aprendizaje, los contenidos y los criterios de evaluación no se archivan por separado: solo tienen sentido dentro de su asignatura. Corrige una errata directamente en el formulario de la asignatura; cuando cambie el currículo, archiva el estudio antiguo y sus asignaturas y crea las nuevas. Solo se pueden eliminar mientras nada los use.

---

[← Volver al índice de Administrador](index.md)
