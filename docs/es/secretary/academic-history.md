[Català](../../ca/secretary/academic-history.md) | [Castellano](academic-history.md) | [English](../../en/secretary/academic-history.md)

---

# Histórico académico: registros por curso del alumnado

Esta guía explica el **histórico académico**: un resumen permanente por curso de cada alumno/a (estudio, grupo, módulos con las notas por resultado de aprendizaje, asistencia y resultado académico). Es una **copia congelada** tomada del subsistema de notas al final de cada curso (o en el momento de una baja), de modo que se conserva después de que la transición de curso limpie los datos operativos del año saliente.

---

## Contenido

1. [Qué contiene el histórico](#qué-contiene-el-histórico)
2. [Cuándo se crean los registros](#cuándo-se-crean-los-registros)
3. [Consultar el histórico](#consultar-el-histórico)
4. [Ajustar el resultado académico](#ajustar-el-resultado-académico)
5. [Aplicar una revisión de calificaciones](#aplicar-una-revisión-de-calificaciones)
6. [Añadir un expediente anterior](#añadir-un-expediente-anterior)
7. [Añadir un expediente de un plan de estudios anterior](#añadir-un-expediente-de-un-plan-de-estudios-anterior)
8. [Eliminar un expediente añadido por error](#eliminar-un-expediente-añadido-por-error)
9. [Prácticas pendientes](#prácticas-pendientes)

---

## Qué contiene el histórico

Un registro por **alumno/a y curso**, con tres niveles:

- **Resumen del curso:** estudio, nivel, grupo, tutor/a y turno de ese curso, porcentaje global de asistencia, número de notificaciones de asistencia enviadas a la familia, resultado académico y si obtuvo el título ese año.
- **Módulos:** una línea por módulo cursado, con el grupo en el que se cursó (para una optativa de ESO, la propia optativa, p. ej. *Mediació (2n ESO)*), la nota interna, la nota de la estancia (EM), la nota final, el estado (**Superado / No superado / Pendiente de calificar**) y las ponderaciones congeladas vigentes ese curso.
- **Resultados de aprendizaje (RA):** dentro de cada módulo, la nota de cada RA convocatoria a convocatoria, con su peso.

> El histórico es una **copia, nunca se recalcula**: los valores son los que el subsistema de notas calculó durante el curso, congelados con las ponderaciones de la programación de ese año. Las notas conservan su significado aunque la programación cambie en años posteriores.

El estado de un módulo y su nota final siguen el mismo criterio que Esfer@:

- **Falta algún RA por calificar:** el módulo es **No superado** y no tiene nota final.
- **Todos los RA calificados y alguno suspendido:** **No superado**, con la nota final (4 como máximo), aunque las prácticas estén por hacer.
- **Todos los RA aprobados y las prácticas por hacer:** **Pendiente de calificar (PQ)**, sin nota final.
- **Todos los RA aprobados y sin prácticas, o con las prácticas aprobadas:** **Superado**, con la nota final.
- **Prácticas suspendidas:** **No superado** hasta que se repiten y se aprueban.

Cuando no hay nota final, la columna queda vacía o muestra **PQ**: nunca un 0. La columna **EM** muestra **PQ** mientras las prácticas están pendientes, y queda vacía en los módulos que no tienen.

## Cuándo se crean los registros

- **En una baja:** el [asistente de baja](graduation-withdrawal.md) congela el histórico del alumno/a **en ese momento**, antes de desvincularlo de su grupo. Quien deja el centro a mitad de curso conserva el registro de todo lo que hizo hasta ese día (módulos, notas, asistencia), con el resultado **Baja**. Una vez congelado el histórico, la baja **saca al alumno/a de todo lo operativo**: sus inscripciones a módulos, las líneas de notas de las sesiones vivas, las líneas y plantillas de asistencia, y el delegado del grupo si lo era. A partir de ese momento ya no aparece en el grupo, ni en la matriz de evaluación, ni en las sesiones de asistencia, ni en la calificación de las prácticas — solo en su histórico académico.
- **En la transición de curso:** el asistente de transición (ejecutado por el administrador al final del curso) genera los registros de todo el alumnado activo antes de limpiar los datos operativos.
- **Al completar una convalidación:** si el curso de la convalidación todavía no tiene registro, se abre uno marcado como **Curso actual**, con solo las asignaturas convalidadas (nota, marca **CV** y número de registro CONV). Así el profesorado ve la nota desde el primer día. Al cerrar el curso (transición, baja o graduación) el registro se completa con el resto de asignaturas y el resultado, y pierde la marca. Sobre un registro del curso actual no se puede aplicar una revisión de calificaciones: las notas del curso en marcha se corrigen en las sesiones de evaluación. Un módulo convalidado con la estancia en la empresa pendiente aparece como **Pendiente de calificar (PQ)**, con la nota del centro y la de cada RA, hasta que se califica la estancia.
- **Desde un certificado académico:** un curso de antes de EMS, de este centro o de otro, se añade a mano, ved [Añadir un expediente anterior](#añadir-un-expediente-anterior).

Volver a ejecutar la generación nunca duplica un registro: el que ya existe se actualiza.

## Consultar el histórico

Dos puntos de entrada:

- **Por alumno/a:** abra la ficha del alumno/a — la sección **Histórico académico**, al final de la pestaña **Estudios**, lista sus registros, ordenados por estudio y curso. Para el **antiguo alumnado** (graduados/as y bajas) la pestaña Estudios sigue visible, solo con esta sección: es su registro permanente.
- **Consultas de cohorte:** **Planificación y evaluación → Notas → Histórico académico** lista todos los registros. Filtre o agrupe por curso, estudio, grupo o resultado académico — p. ej. "todo el alumnado del estudio X en el curso Y", o todos los registros con la marca **Título obtenido**.

![Registro de un curso del histórico académico, con la pestaña de módulos y sus notas](../../assets/secretary/academic-history-record.png)

## Ajustar el resultado académico

El **resultado académico** (*Superado íntegramente*, *Superado parcialmente*, *Repite curso*, *Baja*) se propone automáticamente a partir de las notas y de la matrícula de destino, pero es un campo normal: secretaría y administradores pueden **ajustarlo a mano** en el registro cuando la propuesta automática no coincide con la realidad (p. ej. un estudio sin flujo de matrícula resuelto en septiembre).

## Aplicar una revisión de calificaciones

Una revisión de calificaciones corrige el histórico académico de un curso ya cerrado. Pueden aplicarla secretaría, administración, jefatura de estudios y dirección.

1. Abrid **Planificación y evaluación → Notas → Histórico académico** y abrid el registro del alumno/a del curso que hay que corregir.
2. Haced clic en **Revisión de calificaciones**.
3. Elegid qué hace la revisión:
   - **Corregir un módulo:** elegid el módulo y poned la **Nota resuelta** de cada resultado de aprendizaje que resuelve la revisión.
   - **Añadir un módulo que falta:** elegid el módulo. Las ponderaciones y los resultados de aprendizaje se proponen a partir de la programación del estudio **del mismo curso que se está corrigiendo** — no de la programación actual, así que una corrección de un curso antiguo usa siempre los pesos que estaban vigentes entonces; poned sus notas.
   - **Eliminar un módulo:** elegid el módulo que hay que quitar del registro.
4. Leed **Resultado de la revisión**: la nota interna (nota del centro), el estado y la nota final que da la corrección.
5. Leed **Resultado del curso**: el resultado propuesto se escribe en el registro mientras **Actualizar el resultado del curso** esté marcado. Desmarcadlo para conservar el actual.
6. Escribid la **Resolución** y haced clic en **Aplicar revisión**.

Un módulo queda superado cuando todos los resultados de aprendizaje se resuelven con 5 o más. Un módulo con la estancia (EM) todavía sin calificar queda **Pendiente de calificar (PQ)**; calificad la estancia desde la pantalla de estancia. *Repite curso* y *Baja* no los propone una revisión de calificaciones: ajustadlos a mano en el registro.

### Forzar la nota del centro manualmente

A veces Esfera registra un número ligeramente distinto al que da el cálculo de los resultados de aprendizaje (una diferencia de redondeo, típicamente). En vez de tener que inventar notas de RA que casualmente den ese número, **Resultado de la revisión** muestra la nota del centro en dos campos uno junto al otro: **Nota del centro (calculada)**, siempre de solo lectura, y **Nota del centro (aplicada)**, siempre editable y que empieza siendo igual a la calculada — escribid directamente el valor que consta en Esfera en el campo aplicada.

La nota final se recalcula automáticamente a partir de ese valor forzado (igual que siempre, combinándolo con la nota de la estancia si el módulo la tiene). El estado (superado/no superado) **nunca cambia** por forzar la nota: sigue dependiendo solo de los resultados de aprendizaje. Por eso el sistema no deja forzar una nota de 5 o más si algún RA está suspenso, ni una nota por debajo de 5 si todos los RA están aprobados — solo se puede ajustar el número dentro del lado que los RA ya determinan.

El módulo conserva la fecha, el autor/a y el texto de la última revisión que se le ha aplicado, y el filtro **Corregido por una revisión de calificaciones** de la lista del histórico muestra los registros que tienen alguna. El detalle de cada cambio queda registrado en el registro del alumno/a.

![Asistente de revisión de calificaciones, con la rejilla de resultados de aprendizaje y el resultado que se obtiene](../../assets/secretary/academic-history-grade-review.png)

## Añadir un expediente anterior

Cuando un alumno/a tiene cursos hechos antes de que el histórico se llevara en EMS, ya sea en otro centro (p. ej. viene a hacer segundo después de haber hecho primero en otro instituto) o en este mismo (un antiguo alumno/a de antes de EMS), esos cursos se añaden al histórico. Pueden hacerlo secretaría, administración, jefatura de estudios y dirección.

Abrid la ficha del alumno/a y, en el desplegable **Acciones**, haced clic en **Añadir un expediente anterior** (también en la ficha de un exalumno/a o de una baja). Elegid el **Tipo de expediente**:

- **Con módulos y notas por resultado de aprendizaje:** un curso de FP del currículo actual, a partir del expediente académico de Esfera o de cualquier otro certificado (los dos apartados siguientes).
- **Sin módulos (solo documento):** estudios de cualquier nivel y año, guardados con el documento que les da validez legal (ved [Sin módulos (solo documento)](#sin-módulos-solo-documento)).
- **Plan de estudios anterior:** un ciclo de FP de un plan de estudios anterior, organizado en unidades formativas (ved [Añadir un expediente de un plan de estudios anterior](#añadir-un-expediente-de-un-plan-de-estudios-anterior)).

### Con el expediente académico de Esfera (PDF)

1. En **Certificado académico**, subid el PDF del expediente académico de Esfera. También se acepta la pantalla del expediente de Esfera impresa en PDF, como la que entregan algunos centros privados.
2. Se rellenan solos el centro de procedencia, su código, el estudio y una rejilla con todos los módulos, resultados de aprendizaje (RA) y estancias del certificado. Los cursos que el alumno/a ya tiene en el histórico no se incluyen; si el certificado tiene cursos de más de un centro, cada curso conserva el suyo.
3. Revisad la rejilla:
   - **Calificación del certificado** es lo que dice el PDF; **Nota** y **Calificado** es lo que se guardará. Corregidlas si hace falta. Un RA *No assolit* o *Pendent* (*NA* o *PDT* en la pantalla impresa) queda sin nota, y el módulo, no superado.
   - Las líneas con **Aviso** necesitan atención: un curso que no existe en EMS no se importa (la administración académica tiene que crearlo antes); un módulo que no es del estudio no se importa; si hay uno equivalente, elegidlo en **Módulo** y marcad **Importar**.
   - Las optativas propias del otro centro no se importan como tales. Si hay alguna aprobada y sus horas suman al menos las de la optativa del centro, aparece una línea **Optativa reconocida** que la aprueba con la media de sus notas ponderada por horas; si no llegan, la línea queda con aviso y no se importa. La optativa reconocida queda en el histórico con la marca **Reconocido** y sin resultados de aprendizaje.
   - Cuando la nota del módulo del certificado no coincide con la que dan los RA con las ponderaciones del centro, se aplica la del certificado, siempre que ambas coincidan en superado o no superado.
4. Comprobad que **Alumno del certificado** es el alumno/a: si el identificador no coincide con su IDALU, o no se puede comprobar (el PDF no lo trae o el alumno/a no tiene IDALU), el expediente no se crea.
5. Haced clic en **Crear el expediente**. Se crean el registro y todos los módulos marcados a la vez, con el PDF adjunto.

![Asistente de expediente anterior con la rejilla de revisión leída del PDF: módulos, resultados de aprendizaje, estancia pendiente y optativa reconocida](../../assets/secretary/academic-history-previous-record-review.png)

### Con cualquier otro certificado

1. Rellenad **Curso** (solo se ofrecen cursos anteriores al actual que el alumno/a todavía no tiene en el histórico), **Estudio**, **Centro de procedencia** y, si lo tenéis, el **Código del centro de procedencia**. Podéis adjuntar el certificado en **Certificado académico**.
2. Haced clic en **Crear y añadir los módulos**. Se abre la **Revisión de calificaciones** para añadir el primer módulo.
3. Elegid el módulo y poned la nota de cada RA tal como consta en el certificado. Si la **Nota del centro (calculada)** no coincide con la del certificado, escribid la del certificado en **Nota del centro (aplicada)** (ved [Forzar la nota del centro manualmente](#forzar-la-nota-del-centro-manualmente)).
4. Haced clic en **Aplicar y añadir otro módulo** para pasar al módulo siguiente, con la misma resolución y fecha. En el último módulo, haced clic en **Aplicar revisión**.

### Después

Si el certificado todavía no tiene la nota de la estancia (EM) de un módulo, el módulo queda **Pendiente de calificar (PQ)** y el tutor/a del grupo actual del alumno/a la califica desde la pantalla de estancia.

![Expediente anterior creado en el histórico, con la cinta Expediente anterior, el centro de procedencia, el certificado y los módulos](../../assets/secretary/academic-history-previous-record.png)

El registro se muestra con la cinta **Expediente anterior**, el centro de procedencia y el certificado. El filtro **Expedientes anteriores** de la lista del histórico los muestra todos. Para corregirlo más adelante, usad la revisión de calificaciones como en cualquier otro registro.

### Sin módulos (solo documento)

Para estudios que no se guardan módulo a módulo: estudios extranjeros homologados a la ESO o al bachillerato por el Ministerio, un certificado de otro nivel, un título antiguo. El expediente guarda el documento y sus datos, para consultarlos.

1. En **Tipo de expediente**, elegid **Sin módulos (solo documento)**.
2. Rellenad el **Año de la titulación acreditada**: el año en que terminaron los estudios que acredita el documento. 2022 es el curso 2021-2022, que se muestra en **Nombre del curso**. Debe ser un curso anterior al actual que el alumno/a todavía no tenga en el histórico; si el curso no existe en EMS, se crea.
3. En **Estudio**, elegid el estudio equivalente (de cualquier nivel). Si no existe, la administración académica tiene que crearlo antes en el currículo.
4. En **Estudios según el documento**, escribid los estudios tal como los nombra el documento (p. ej. el título extranjero).
5. Rellenad el **Centro de procedencia**, el **País de procedencia** o ambos.
6. Elegid el **Tipo de documento** (*Certificado académico*, *Homologación*, *Convalidación* u *Otro*) y subid el documento en **Certificado académico**.
7. Si el documento acredita un título, marcad **Título obtenido** y rellenad la **Fecha del título**. También podéis escribir la **Nota media** (de 0 a 10).
8. Haced clic en **Crear el expediente**.

![Asistente de expediente anterior sin módulos: estudios extranjeros homologados a la ESO, con el documento, el país de procedencia, el título y la nota media](../../assets/secretary/academic-history-previous-record-document-wizard.png)

El expediente aparece en el **Histórico académico** del alumno/a con la cinta **Expediente anterior**, el tipo de documento y el documento, y sin módulos. Solo es de consulta: su título no cambia la situación del alumno/a (no sale del centro como titulado) y no cuenta como título obtenido en el centro en las solicitudes de convalidación. Secretaría y administración pueden corregir los datos del documento en el propio expediente.

![Expediente anterior sin módulos en el histórico, con el tipo de documento, el país de procedencia y el documento](../../assets/secretary/academic-history-previous-record-document.png)

## Añadir un expediente de un plan de estudios anterior

Un ciclo que el alumno/a cursó con un **plan de estudios anterior** (los ciclos LOE organizados en unidades formativas, UF, que gestionaba SAGA) no encaja en el histórico por cursos: se guarda aparte, tal como figura en el historial académico o en el certificado de calificaciones, para poder consultarlo, por ejemplo para resolver una solicitud de convalidación. Lo pueden añadir secretaría, administración, jefatura de estudios y dirección.

1. Abrid la ficha del alumno/a, haced clic en **Acciones → Añadir un expediente anterior**, elegid **Plan de estudios anterior** en **Tipo de expediente** y haced clic en **Continuar**.
2. En **Documento académico**, subid el PDF del historial académico (*Historial acadèmic*) o del certificado de calificaciones (*Certificat de qualificacions de mòduls i unitats formatives*).
3. Se rellenan el plan de estudios, el centro, los años (el certificado no los indica) y una tabla con todos los módulos y, debajo de cada uno, sus unidades formativas, con las horas, la nota y la convocatoria. Corregid cualquier nota o convocatoria que no se haya leído bien.
4. **Título obtenido** queda marcado cuando todos los módulos de la lista están superados, porque el documento no dice si el alumno/a se tituló. Con un certificado de calificaciones no se marca nunca, porque puede recoger solo una parte de los módulos. Confirmadlo o corregidlo y, si la sabéis, rellenad la **Fecha del título**.
5. Comprobad que el **Alumno del documento** es el alumno/a: el historial académico se comprueba con su IDALU y el certificado de calificaciones, que no trae IDALU, con su **Documento de identidad (DNI/NIE)** o su **DNI/NIE anterior**. Si no coinciden, o no se pueden comprobar, el expediente no se crea.
6. Haced clic en **Crear el expediente**.

![Asistente para añadir un expediente de un plan de estudios anterior con la tabla leída del PDF: módulos, unidades formativas, notas y convocatorias](../../assets/secretary/academic-history-previous-curriculum-review.png)

![Expediente de plan de estudios anterior con los módulos y las unidades formativas, el título y el documento adjunto](../../assets/secretary/academic-history-previous-curriculum.png)

El expediente aparece como una línea más del **Histórico académico** del alumno/a (pestaña **Estudios**), con los años en la columna **Curso** y **Plan de estudios anterior** marcado, y en la pestaña **Histórico académico** de las solicitudes de convalidación del alumno/a. Haced clic en la línea para abrirlo. **Planificación y evaluación → Notas → Planes de estudios anteriores** los muestra todos. Un título obtenido en este centro también hace aparecer el aviso **Tiene una titulación obtenida en el centro** en la solicitud de convalidación. Para corregir más adelante una nota, el título o las observaciones, abrid el expediente y modificadlo.

## Eliminar un expediente añadido por error

Un expediente anterior o un expediente de un plan de estudios anterior añadido por error (a otro alumno/a, dos veces) se puede eliminar. Pueden hacerlo secretaría, administración, jefatura de estudios y dirección.

1. Abrid el expediente: en la ficha del alumno/a, pestaña **Estudios**, haced clic en su línea del **Histórico académico**; o desde **Planificación y evaluación → Notas → Histórico académico** o **Planes de estudios anteriores**.
2. Haced clic en **Acciones → Borrar**. Cuando es la única acción del expediente, **Borrar** es un botón suelto.
3. Comprobad qué se eliminará: el alumno/a, el curso o los años, los estudios, el documento, el centro o el país de procedencia y el número de módulos.
4. Haced clic en **Borrar**.

![Confirmación antes de eliminar del histórico académico un expediente anterior sin módulos](../../assets/secretary/academic-history-delete.png)

El expediente se elimina con sus módulos y su documento, y la ficha del alumno/a conserva una nota con lo que se ha eliminado, quién lo ha hecho y cuándo. No se puede deshacer: para recuperarlo, volved a añadirlo.

Los registros que EMS crea a partir de las notas (en una baja o en la transición de curso) no se pueden eliminar: se corrigen con la [revisión de calificaciones](#aplicar-una-revisión-de-calificaciones).

## Prácticas pendientes

Los módulos con las prácticas (EM) por hacer, o por repetir porque se suspendieron, muestran la marca **Prácticas pendientes**. El filtro **Prácticas pendientes** de la lista del histórico da la lista de trabajo: cuando se evalúan las prácticas, la nota final y el estado del módulo archivado se completan con las ponderaciones congeladas.

---

[← Volver al índice principal](index.md)
