[Català](../../ca/admin/absences.md) | [Castellano](absences.md) | [English](../../en/admin/absences.md)

---

# Configurar las ausencias del personal

**Rol necesario:** Administrador/a

---

## Los parámetros

**Ajustes > EMS > Configuración de ausencias del personal**:

| Parámetro | Por defecto | Qué hace |
|---|---|---|
| Ausencia de día entero | 7:30 | Horas que vale una ausencia de día entero. Siempre cuenta esas horas, tenga la persona las clases que tenga programadas ese día |
| Crédito de horas por motivos de salud | 15:00 | Horas de ausencia por motivos de salud que puede usar cada persona por curso |
| Recordatorio de ausencias | 1 día | Una vez pasada una ausencia que todavía espera a la persona (el justificante, o solicitar una ausencia detectada que su jefe de estudios le ha pedido que justifique), se le recuerda cada este número de días |
| Aviso de ausencias pendientes | 3 días | Lo que todavía falta también se comunica pasados estos días desde la ausencia (un justificante, a quien aprueba la ausencia) o desde que el jefe de estudios pidió la justificación (una ausencia detectada aún no solicitada, al jefe de estudios del docente) |
| Aviso de ausencia | 2 horas | Con esta antelación antes de que empiece una ausencia, el jefe de departamento y el jefe de seminario del departamento de la persona reciben un correo, para que puedan organizar la sustitución. Cada ausencia avisa una sola vez; si cambian sus fechas, vuelve a avisar. Con 0, el aviso queda desactivado |
| Ausencias detectadas | (vacío) | Las áreas cuyos docentes siguen el circuito de ausencias detectadas: un día que un docente no ha fichado (o ha fichado después de su primera clase) se convierte en una ausencia detectada, y el jefe de estudios del docente revisa cada ausencia detectada antes de que se le recuerde al docente. Vacío, el circuito está desactivado. Para empezar, elige solo el área de FP |

El crédito **avisa, no bloquea**: quien lo supera recibe un aviso y la solicitud queda marcada para la jefatura de estudios, pero se tramita igual.

Cada recordatorio y cada aviso espera al inicio de la jornada de quien lo recibe, de modo que nadie los recibe fuera de su horario. Quien no tiene ningún horario se rige por el marco horario por defecto del centro.

Un docente pertenece a un área por su departamento. Las ausencias detectadas se explican en el [manual del jefe de estudios](../head_of_studies/absences.md#ausencias-detectadas).

![Bloque de configuración de ausencias del personal, con los campos de día entero, crédito de salud, recordatorio, aviso y ausencias detectadas](../../assets/admin/admin-absences-settings.png)

### Cambios de horario en el cuadro de guardias

**Ajustes > EMS > Configuración del cuadro de guardias** decide qué cambios puede proponer el cuadro de guardias cuando falta un docente. Los tres están **desactivados por defecto**: con todos desactivados, las clases sin docente siempre se cubren con una guardia.

| Parámetro | Qué propone el cuadro cuando está activado |
|---|---|
| Entrar más tarde | Si las primeras clases del día de un grupo no tienen docente, avisar al alumnado y a las familias de que pueden entrar más tarde (o de que no tienen clase, si ninguna clase tiene docente) |
| Salir antes | Si las últimas clases del día no tienen docente, avisar al alumnado y a las familias de que pueden salir antes |
| Patio más largo | Si las clases justo antes o después de un patio no tienen docente, alargar el patio. Solo se avisa al alumnado, y los menores de 18 años siguen sin poder salir del centro, así que esas clases siguen necesitando un profesor de guardia |

Entrar más tarde y salir antes solo se ofrecen a los grupos de los niveles de la lista **Niveles que pueden entrar más tarde o salir antes** (aparece cuando alguno de los dos está activado), por ejemplo CFGM y CFGS: los grupos de cualquier otro nivel, como la educación obligatoria (ESO), tienen una guardia. **Si la lista está vacía, no se ofrece ninguno de los dos cambios a ningún grupo**, aunque estén activados, así que indica en ella todos los niveles que los pueden tener. El patio más largo no depende de esta lista.

Desactivar uno no deshace lo que ya se ha comunicado: si la ausencia cambia después, el cuadro sigue ofreciendo la corrección.

### Quién recibe el aviso de una clase sin cubrir

Cuando un docente está ausente y nadie cubre una de sus clases o guardias, EMS avisa a quien elijas en cada área. En **Ajustes > EMS > Configuración del cuadro de guardias > Clases y guardias sin cubrir**, haz clic en **A quién se avisa en cada área**:

![Ventana para elegir a quién se avisa en cada área, con una casilla para el jefe de estudios o adjunto y otra para los jefes de departamento y de seminario](../../assets/admin/admin-uncovered-duty-areas.png)

| Casilla | A quién se avisa |
|---|---|
| Avisar al jefe de estudios o adjunto | Al responsable del área (la columna **Responsable de área**) |
| Avisar a los jefes de departamento y de seminario | A los del departamento del docente ausente, no a todos los del área |

Al principio, un área dirigida por un jefe de estudios adjunto tiene las dos casillas marcadas, y una dirigida por un jefe de estudios, solo la suya. Si después cambias el cargo del responsable en el departamento, las casillas vuelven a esos valores. **Con las dos casillas desmarcadas, en esa área no se avisa a nadie**: es lo que conviene en un área que no organiza sus guardias con EMS.

Si el ausente es quien debería recibir el aviso y no queda nadie más, lo recibe el director o la directora. Cuándo llega el aviso se explica en [Organizar las ausencias](../department_chiefs/absences.md#el-aviso-cuando-nadie-cubre-una-clase-o-una-guardia).

---

## El catálogo de tipos de ausencia

**Ausencias > Configuración > Tipos de ausencia**. Hay nueve, y el nombre de cada uno es el texto completo del permiso que se concede.

Cada tipo lleva cuatro indicadores que deciden cómo salen propuestas las solicitudes nuevas:

| Indicador | Marcado en |
|---|---|
| Suma las horas al informe mensual | Todos menos `Baja laboral` |
| Consume el crédito de salud | Solo `Salud` |
| Día entero por defecto | `Salud` y `Prueba médica invasiva` |
| Se tramita por ATRI | Solo `ATRI` |

Son **valores propuestos**: el gestor de las ausencias los puede cambiar solicitud a solicitud. **Se tramita por ATRI** es la excepción: solo decide si el formulario de solicitud muestra al empleado los enlaces al portal ATRI, y siempre sigue el tipo.

El indicador nativo **Documentos de apoyo** de cada tipo decide si sus solicitudes esperan un justificante después de que el jefe las dé por recibidas. Está marcado en todos los tipos menos `Salud` y `ATRI`. Viene de los datos del propio módulo, así que un cambio hecho aquí se deshace en la siguiente actualización: pídelo al equipo del EMS.

---

## Festivos y días de cierre

**Ausencias > Configuración > Días festivos**. El EMS no trae ningún calendario de festivos: hay que introducirlos todos a mano, una vez por curso:

- Los **nacionales** (1 de noviembre, 6 y 8 de diciembre, Navidad, Año Nuevo, Reyes, Viernes Santo, 1 de mayo...).
- Los **de Cataluña** (Lunes de Pascua, San Juan, 11 de septiembre, San Esteban...).
- Los **dos locales del municipio del centro**: los de la población donde está el instituto, no los de Barcelona.
- Los **días en que el centro está cerrado** aunque no sean festivos oficiales: días de libre disposición, vacaciones de Navidad y de Semana Santa, agosto... Un periodo de varios días puede introducirse en una sola línea.

Cada festivo se aplica **a todo el personal**, sea cual sea su horario. Hay que indicar el nombre y las fechas de inicio y de fin (para un día entero, de 00:00 a 23:59).

Introdúcelos **antes** de que lleguen. Cada noche, el EMS registra una ausencia sin justificar (un fichaje en rojo, que cuenta como horas en negativo) a quien no fichó el día anterior, salvo que ese día no tuviera horas previstas. Si un festivo se introduce tarde, al guardarlo se borran solos los fichajes en rojo de esos días y las horas en negativo correspondientes. Lo mismo ocurre cuando se aprueba tarde una ausencia de día entero.

---

## Motivos de descarte de ausencias detectadas

**Ausencias > Configuración > Motivos de descarte de ausencias detectadas**. Cuando el jefe de estudios o el jefe de estudios adjunto descarta una ausencia detectada, elige por qué de esta lista (mira [Ausencias detectadas](../head_of_studies/absences.md#revisar-una-ausencia-detectada)). El EMS trae tres: **Huelga**, **Error** y **Otros**. El administrador y los jefes de estudios pueden añadir más, cambiarles el nombre o reordenarlos arrastrándolos (el primero es el que se ofrece por defecto). Un motivo que ya se ha usado no se puede borrar: archívalo, para que deje de ofrecerse y las ausencias descartadas con él lo conserven.

## Quién aprueba

No se configura aquí. Sale del organigrama: el aprobador de cada persona es **el responsable de su departamento de nivel superior**, que se define en el formulario del departamento (campo *Responsable de área*).

Si las ausencias de un área se quedan sin aprobador, comprueba que esa persona **tenga usuario en EMS**: el aprobador debe ser un usuario, no solo una ficha de empleado.
