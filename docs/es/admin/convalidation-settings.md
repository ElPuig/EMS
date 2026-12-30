[Català](../../ca/admin/convalidation-settings.md) | [Castellano](convalidation-settings.md) | [English](../../en/admin/convalidation-settings.md)

---

# Configuración de convalidaciones

Configura qué niveles admiten convalidaciones, cuándo se pueden presentar solicitudes desde el portal, los textos de la resolución oficial que emite la dirección y los documentos que se pueden pedir a un solicitante.

**Rol necesario:** Administrador (Configuración)

---

## Acceso

Navega a: **Ajustes → EMS Management → Configuración de convalidaciones**

---

## Niveles que admiten convalidaciones

Solo el alumnado de los estudios de estos niveles puede solicitar convalidaciones, desde el portal o a través de la secretaría. Una instalación nueva empieza con **CFGM** y **CFGS**.

1. En **Niveles que admiten convalidaciones**, añade o quita niveles.

   ![Niveles que admiten convalidaciones en la configuración](../../assets/admin/convalidations-settings-levels.png)

2. Guarda.

---

## Periodo de solicitud

El **periodo de solicitud** fija cuándo se pueden presentar solicitudes de convalidación nuevas desde el portal. Se repite cada año, sin ningún año que actualizar: solo hay que cambiarlo si el centro cambia las fechas.

![Periodo de solicitud en la configuración](../../assets/admin/convalidations-settings.png)

1. En **Apertura**, elige el día, el mes y la hora en que empieza el periodo.
2. En **Cierre**, elige el día, el mes y la hora en que termina. El minuto de cierre todavía forma parte del periodo.
3. Guarda.

Por defecto el periodo va del **1 de octubre a las 08:00** al **31 de marzo a las 23:59**. Las horas son en hora local del centro.

El periodo puede cruzar el cambio de año, como hace el de por defecto: si la apertura es más tarde en el calendario que el cierre, va desde la apertura hasta final de año, y desde el 1 de enero hasta el cierre.

La configuración no acepta un día que no exista en su mes (tampoco el 29 de febrero, para que el periodo sea igual cada año), ni un periodo que se abra y se cierre en el mismo momento.

### Qué limita el periodo y qué no

| Quién | Durante el periodo | Fuera del periodo |
|-------|--------------------|-------------------|
| Alumnado y familias, en el portal | Presentar solicitudes nuevas, consultar las suyas, responder al centro, anular las pendientes | Todo excepto presentar solicitudes nuevas. El portal indica cuándo se abrirá el periodo |
| Jefatura de Estudios, Dirección, secretaría | Todo | Todo: pueden registrar solicitudes recibidas en papel y tramitar cualquier solicitud en cualquier momento |

---

## Aviso sobre la asistencia

Cuando el alumnado o las familias solicitan una convalidación desde el portal, deben leer y aceptar un aviso sobre la asistencia y elegir, para cada módulo, si asistirán hasta la resolución. Si no asisten y el módulo no se convalida, esas clases cuentan como faltas (consulta [Convalidaciones en el portal](../families/manual-convalidacions.md#la-asistencia-mientras-se-resuelve)).

El texto del aviso se configura en **Solicitud: aviso sobre la asistencia**. Explica qué dicen las normas de organización y funcionamiento del centro (NOFC) sobre las faltas si se deniega un módulo. Escríbelo en cada idioma que leen las familias: el texto se guarda por idioma, como cualquier campo traducible (cambia el idioma de tu usuario para escribirlo en otro). Si lo dejas vacío, se usa un texto estándar que recuerda que la asistencia es obligatoria hasta la resolución y que se puede perder el derecho a la evaluación continua.

---

## Textos de la resolución

La resolución que emite la dirección se genera siempre en catalán. Tres parámetros permiten ajustar su contenido:

![Fundamentos de derecho de la resolución](../../assets/admin/convalidations-settings-resolution.png)

| Parámetro | Qué hace |
|-----------|----------|
| **Resolución: fundamentos de derecho** | Un texto para cada motivo de solicitud (estudios previos, certificado de profesionalidad, otro), que se añade al Real Decreto 1085/2020, artículo 8. |
| **Resolución: recurso** | El pie que indica cómo y ante quién se puede recurrir la resolución. |
| **Resolución: firma por delegación** | Si está marcado, la resolución indica **Per delegació** y muestra el nombre de quien la ha resuelto en lugar del de la persona que ocupa el cargo de director/a. |

Si dejas un texto vacío, se usa el texto estándar. El texto estándar del recurso menciona el órgano competente de forma general: escribe el órgano concreto cuando el centro lo tenga confirmado. Escribe los textos en catalán, la lengua de la resolución.

1. Escribe los textos que quieras personalizar y marca, si hace falta, **Resolución: firma por delegación**.
2. Guarda.

Los cambios se aplican a las resoluciones que se emitan a partir de ese momento.

---

## Documentos que se pueden pedir

Cuando Jefatura de Estudios o secretaría piden documentación a un solicitante, eligen los documentos de una lista. Tú mantienes esa lista.

**Rol necesario:** administrador del EMS, o jefe de estudios, jefe de estudios adjunto o dirección (pueden crear, editar y archivar documentos, no borrarlos)

Navega a: **Gestión académica → Configuración → Convalidaciones → Documentos que se pueden pedir**

- **Nombre:** el nombre del documento, que el solicitante lee en el correo y en el portal. Escríbelo en cada idioma con el botón de idioma junto al campo.
- **Lo verifica secretaría:** si está marcado, el solicitante tiene que llevar el original a secretaría, que lo comprueba y lo escanea; si no, lo adjunta en el portal. Es el valor que sale por defecto, y se puede cambiar en cada petición. Vienen marcados el certificado de notas y los títulos oficiales.
- **Orden:** arrastra las filas para ordenarlas. El primero ya aparece cuando se pide documentación, así que pon primero el más habitual (por defecto, **Certificado de notas oficial del centro de procedencia**).
- Para dejar de ofrecer un documento sin perder las solicitudes que lo han usado, archívalo.

---

## Motivos de denegación por módulo

Cuando Jefatura de Estudios deniega la convalidación de un módulo, elige el motivo de una lista. Tú mantienes esa lista.

**Rol necesario:** administrador del EMS, o jefe de estudios, jefe de estudios adjunto o dirección (pueden crear, editar y archivar motivos, no borrarlos)

Navega a: **Gestión académica → Configuración → Convalidaciones → Motivos de denegación por módulo**

- **Nombre:** el texto que la resolución y el portal muestran para el módulo denegado. Escríbelo en cada idioma con el botón de idioma junto al campo.
- **Orden:** arrastra las filas para ordenarlas. La primera aparece seleccionada cuando se deniega un módulo, así que pon primero el motivo más habitual (por defecto, **Los contenidos no son equivalentes**).
- Para dejar de ofrecer un motivo sin perder las solicitudes que lo han usado, archívalo.

---

Consulta [Convalidaciones](../head_of_studies/convalidations.md) para saber cómo se tramitan las solicitudes, y el [manual de las familias](../families/manual-convalidacions.md) para ver qué ve el alumnado.

---

[← Volver al índice](index.md)
