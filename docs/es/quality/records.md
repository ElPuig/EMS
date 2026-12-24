[Català](../../ca/quality/records.md) | [Castellano](records.md) | [English](../../en/quality/records.md)

---

# Registros: riesgos, no conformidades y mejoras

**Calidad → Registros** recoge los registros del sistema de calidad: **riesgos**, **no conformidades**,
**oportunidades de mejora**, **observaciones** y **planificación de cambios**. Todos comparten el mismo
formulario: de un tipo a otro solo cambia cómo se valora.

La coordinación de calidad, la comisión de calidad, la dirección y el administrador los ven y gestionan
todos.

---

## Panel de control

Es la primera pantalla que se abre al hacer clic en **Calidad** (también en **Calidad → Registros → Panel de control**).
Muestra de un vistazo cómo están los registros:

- **Arriba**, los registros abiertos, los que faltan por analizar, los que están en revisión, los de valoración alta y
  los que están fuera de plazo.
- **Una tarjeta por tipo** (riesgo, no conformidad, oportunidad de mejora, observación y planificación de cambios), con
  los registros abiertos repartidos por estado, los cerrados y los de valoración alta que siguen abiertos.
- **Registros abiertos por proceso**, con cuántos hay de cada tipo.

Haced clic en cualquier cifra para ver esos registros en tarjetas; si los hay de más de un tipo, salen en una columna por tipo. Haced clic en una tarjeta
para abrir el registro, o en el icono de lista de arriba a la derecha para verlos en lista. Al volver atrás, el panel conserva los filtros.

Los tres filtros de arriba a la derecha se aplican a todo el panel:

- **Mis procesos**: activado al abrirlo, muestra solo los procesos de los que responde vuestro cargo.
  Desactivadlo para verlos todos.
- **Origen**: dónde se detectaron los registros.
- **Valoración**: alta, media, baja o sin valorar.

![Panel de control de los registros de calidad](../../assets/quality/registres-04-panell.png)

Para ordenar las tarjetas, elegid un criterio en **Ordenar por**, arriba a la derecha: fecha de entrada, tipo, valoración, estado o código.
Si están en columnas, se ordenan dentro de cada columna.

![Registros en tarjetas, con una columna por tipo](../../assets/quality/registres-05-targetes.png)

## La lista de registros

**Calidad → Registros → Todos los registros** se abre con los filtros **Mis procesos** y **Abierta** aplicados, y los registros agrupados por **tipo** y, dentro de cada
tipo, por **proceso**, con el número de registros de cada uno. Haced clic en un proceso para ver sus registros:

- **Mis procesos**: los registros de los procesos de los que responde vuestro cargo. A la coordinación de calidad,
  además, le salen los que todavía no tienen proceso, como las propuestas nuevas del profesorado.
- **Abierta**: los que no están cerrados.

Para ver los registros de todos los procesos, quitad el filtro **Mis procesos** con la cruz. El cargo que
responde de cada proceso se pone en la [ficha del proceso](document-registry.md). Otros filtros útiles:

- Por tipo: **Riesgos**, **No conformidades**, **Oportunidades de mejora**, **Observaciones**,
  **Planificación de cambios**.
- **Por analizar**: los registros todavía en estado *Nuevo*, como las propuestas que envía el profesorado
  (ver [Mis propuestas](../teachers/quality-proposals.md)).
- **Fuera de plazo**: los registros abiertos con alguna acción que ha pasado su fecha límite. En la lista llevan
  la etiqueta roja *Fuera de plazo*. Solo cuentan las fechas: un plazo escrito con palabras no la tiene.
- Por estado (**Por analizar**, **Analizados**, **En proceso**, **En revisión**, **Cerrados**) y por valoración.
- **Curso actual**, y agrupar por tipo, proceso, estado, valoración o curso.

![Lista de registros agrupada por tipo y proceso](../../assets/quality/registres-01-llistat.png)

## Crear un registro

1. **Nuevo**.
2. Elegid el **tipo**. Una vez guardado el registro ya no se puede cambiar: si hacía falta otro tipo, abrid
   un registro nuevo y, si proviene del primero, indicadlo en **Deriva de**.
3. Rellenad la **fecha de entrada**, el **proceso** al que se refiere, el **origen** (dónde se ha detectado: una
   auditoría, una queja, una encuesta...) y **qué se ha detectado**.
4. Si ya lo podéis valorar, elegid el impacto y el resto de factores de su tipo (ver *Valoración*, más abajo).
5. Si deriva de otro registro (por ejemplo, una planificación de cambios que nace de una observación),
   elegidlo en **Deriva de**, en el bloque **Registros relacionados**.
6. Guardad. El **código** se asigna automáticamente: `NC-<curso>-<número>` para las no conformidades,
   `RISC-<curso>-<número>` para los riesgos y `OM-<curso>-<número>` para las oportunidades de mejora, las
   observaciones y la planificación de cambios.

La ficha lo muestra todo en una sola página. Arriba, qué se ha detectado y, debajo, dos líneas: los datos con la
valoración, y de dónde sale (el origen y los documentos). Después vienen el análisis, las acciones, la valoración
de la eficacia, la evolución y los registros relacionados.

![Ficha de un registro: qué se ha detectado, la valoración, el análisis, las acciones y la evolución](../../assets/quality/registres-02-formulari.png)

## Valoración

| Tipo | Qué rellenáis | Total | Baja / Media / Alta |
|---|---|---|---|
| Riesgo | Impacto sobre el sistema y probabilidad, del 1 al 5 | Impacto × probabilidad | hasta 8 / hasta 15 / más |
| Oportunidad de mejora, observación, planificación de cambios | Impacto sobre el sistema y evaluación de la oportunidad, del 1 al 10 | Impacto × oportunidad | menos de 30 / menos de 70 / el resto |
| No conformidad | Impacto sobre el sistema, del 1 al 10 | El impacto | menos de 5 / menos de 8 / el resto |

Cada valor se elige de un desplegable. Dejadlo en blanco mientras no esté valorado.

## Qué hay que rellenar en cada fase

EMS pide los datos a medida que el registro avanza. Si falta alguno, no lo guarda y os dice cuál:

| Para... | Hace falta |
|---|---|
| Abrirlo | El tipo, la fecha de entrada, el curso, qué se ha detectado, el proceso y el origen |
| Añadir la acción | Además, la valoración completa, la fecha de la propuesta y quién responde de cada acción. En una no conformidad, también el análisis de la causa raíz |
| Añadir evolución | Además, la acción (las dos, en una no conformidad), cuándo estará finalizada y cómo se medirá la eficacia |

Las propuestas del profesorado llegan sin proceso ni origen: los pone quien las analiza.

Un registro importado sin alguno de estos datos se puede corregir igualmente. EMS pide lo que le falta cuando se le
añade una acción o una entrada de evolución.

**Para descartar una propuesta**, añadid una entrada de evolución con el estado *Cerrada* que explique el motivo. Es el
único caso en que un registro se cierra sin ninguna acción.

## Análisis y acciones

1. En una no conformidad, escribid el **Análisis de la causa raíz**: por qué ha ocurrido.
2. En el bloque **Acciones**, indicad la **fecha de la propuesta**: cuándo se propuso el plan.
3. Añadid la acción con su botón: qué hay que hacer, quién responde de ella y la fecha límite. Cada registro tiene una sola
   acción, del tipo que le corresponde; una no conformidad tiene dos, la **reparadora** y la **correctiva**.
4. Si hace falta otro plan de actuación, abrid un registro nuevo e indicad este en **Deriva de**, en el bloque **Registros relacionados**.

Pueden responder de una acción un **cargo responsable**, uno o más **grupos de trabajo responsables** (como
el *Equip directiu*: todos sus miembros, también quien se incorpore más adelante) y **personas
responsables**, en cualquier combinación. Cada uno recibe la tarea de llevarla a cabo en su
[resumen diario](../teachers/daily-summary.md) mientras el registro está abierto.

En el bloque **Valoración de la eficacia**, escribid cuándo se considerará terminado y cómo se medirá su
eficacia.

## El estado sale de la evolución

El estado de un registro no se elige de un desplegable:

| Situación | Estado |
|---|---|
| Todavía sin acciones | Nuevo (pendiente) |
| Con acciones, sin ninguna entrada de evolución | Analizado (planificación) |
| Con evolución | El estado de la última entrada |

Para hacerlo avanzar, añadid una entrada al final del bloque **Evolución**: la fecha, el estado en que deja el
registro (se elige de un desplegable) y qué ha pasado. La entrada queda firmada con vuestro nombre, que no se puede cambiar.
Las entradas se leen de la más antigua, arriba, a la más nueva, abajo. Sus acciones toman el estado del registro: cuando se cierra el registro, las
tareas de las personas responsables se marcan como hechas.

La fecha no puede ser posterior a hoy ni anterior a la de la última entrada que ya existe; dos entradas pueden
tener la misma fecha. Si corregís la fecha de una entrada, debe quedar entre la anterior y la siguiente.

Las personas responsables de sus acciones también pueden leer el registro y añadirle entradas de
evolución, desde la propia acción con **Acciones → Añadir seguimiento** (en **Calidad → Acciones y
acuerdos**, o desde su tarea).

## Documentos y enlaces

En la segunda línea de datos, junto al **origen**:

- **Documentos y enlaces**: pegad un enlace, o un título con su enlace.
- Los **documentos controlados** y las **actas** de EMS con los que tiene relación.
- En una no conformidad, los **indicadores que la provocan**.

## Importar registros

Para traer a EMS registros de otro sitio (por ejemplo, los registros llevados hasta ahora en hojas de
cálculo), con sus acciones y su evolución:

1. En **Calidad → Registros → Todos los registros**, haced clic en **Importar registros**.
2. **Descargad la plantilla** y rellenadla. Tiene una pestaña con instrucciones, una para los registros, una
   para sus acciones y una para su evolución, enlazadas por la referencia del registro. El tipo, el
   proceso, el origen, el tipo de acción, el cargo responsable y el estado se eligen de listas
   desplegables, que llevan lo que tiene EMS en ese momento.
3. Subid la plantilla rellenada en **Plantilla rellenada** y haced clic en **Comprobar**. EMS muestra
   cuántos registros, acciones y entradas de evolución creará y, si los hay, todos los errores con su
   pestaña y fila. Todavía no se escribe nada.
4. Si hay errores, corregidlos en la hoja de cálculo, haced clic en **Subir otro archivo** y volved a
   comprobarlo.
5. Si hay avisos, revisad las fechas que indican: una fecha de entrada o de propuesta demasiado antigua o
   posterior a hoy, o un registro cerrado con una entrada de evolución posterior que lo deja abierto. Los
   avisos no impiden importar. En cambio, una fecha así en la evolución es un error, porque cambiaría el
   estado del registro.
6. Sin errores, haced clic en **Importar** y confirmad.

![Importar registros: el resumen después de comprobar la plantilla](../../assets/quality/registres-03-importacio.png)

Al importar:

- Cada registro conserva sus textos, fechas, personas responsables y evolución tal como están en la
  plantilla. El curso sale de la fecha de entrada.
- Las personas responsables de las acciones todavía abiertas reciben su tarea, pero nadie recibe ningún
  aviso.
- Un registro cuya referencia ya se había importado se deja como está, de modo que el mismo archivo se
  puede volver a subir después de añadirle filas.

## Orígenes

**Calidad → Orígenes** es la lista de los lugares donde se puede detectar un registro. La coordinación de
calidad puede añadir nuevos o archivar los que ya no se usan.
