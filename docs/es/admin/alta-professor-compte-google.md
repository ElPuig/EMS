[Català](../../ca/admin/alta-professor-compte-google.md) | [Castellano](alta-professor-compte-google.md) | [English](../../en/admin/alta-professor-compte-google.md)

---

# Alta de un profesor y creación de la cuenta de correo corporativo (Google Workspace)

Esta guía explica cómo dar de alta a un profesor o miembro del **PAS** (Personal de Administración y Servicios) y cómo se genera automáticamente su cuenta de correo corporativo de Google Workspace.

**Rol requerido:** Administrador o Recursos Humanos

---

## Índice

1. [Acceso](#acceso)
2. [Paso 1 — Crear el registro del profesor](#paso-1--crear-el-registro-del-profesor)
3. [Paso 2 — Rellenar los datos básicos](#paso-2--rellenar-los-datos-básicos)
4. [Paso 3 — Rellenar el correo electrónico privado](#paso-3--rellenar-el-correo-electrónico-privado)
5. [Qué ocurre después](#qué-ocurre-después)
6. [Casos especiales](#casos-especiales)

---

## Acceso

**Comunidad Educativa → Profesores**

---

## Paso 1 — Crear el registro del profesor

En el menú superior, haz clic en **Profesores (1)** y, a continuación, en el botón **Nuevo (2)** para abrir el formulario de alta.

![Menú Profesores y botón Nuevo](../../assets/admin/alta-professor-01-menu-nou.png)

---

## Paso 2 — Rellenar los datos básicos

En el formulario de alta:

1. Escribe el **Nombre del profesor/a (1)**.
2. Rellena los datos laborales en **Departamento / Categoría profesional (2)**.
3. Opcionalmente, indica un **Nombre de usuario de Google sugerido (3)**: solo la parte anterior al dominio (p. ej. `jdoe`), que se muestra junto a `@elpuig.xeill.net`. Si se deja vacío, el sistema generará uno automáticamente a partir del nombre.

![Formulario de alta con nombre, departamento y usuario de Google sugerido](../../assets/admin/alta-professor-02-dades-formulari.png)

> El campo **Correo electrónico de trabajo** se muestra en gris (no editable): es el correo corporativo que se generará automáticamente (consulta [Qué ocurre después](#qué-ocurre-después)).

---

## Paso 3 — Rellenar el correo electrónico privado

Rellena el campo **Correo electrónico privado (1)**, en la columna derecha de la pantalla principal, debajo de **Gestor** (el mismo campo también está en la pestaña **Información privada**). Este correo electrónico personal será donde se enviará la contraseña del nuevo correo electrónico del centro. Debe ser una dirección realmente personal: EMS no acepta ninguna del dominio del centro.

![Formulario de alta con el campo de correo electrónico privado debajo de Gestor](../../assets/admin/alta-professor-03-correu-privat.png)

> **Importante:** este campo de **Correo electrónico privado** es **obligatorio** para que se cree la cuenta de Google — el formulario no permite guardar una ficha **nueva** de profesor/PAS sin él. En las fichas creadas antes de esta regla puede faltar todavía: en ese caso no se crea ninguna cuenta automáticamente y queda constancia del motivo en el historial de mensajes de la ficha.

> **Otros datos:** es importante **rellenar la mayor cantidad de datos posible**, como el contacto de emergencia, el teléfono personal, la matrícula del coche…

Una vez rellenados los datos, guarda la ficha (Odoo la guarda automáticamente al cambiar de página, o haz clic en la nube de guardar).

---

## Qué ocurre después

Al guardar la ficha, si están todos los datos requeridos (nombre y correo privado), el sistema crea automáticamente la cuenta de Google Workspace en segundo plano. Mientras tanto, la ficha muestra un aviso y, cuando la cuenta ya está creada, se refresca sola y muestra el correo corporativo (si tiene cambios sin guardar, no se refresca: guárdelos y vuelva a cargar la página).

![Ficha del profesor con el aviso de que la cuenta de Google se está creando](../../assets/admin/alta-professor-04-compte-en-creacio.png)

Al crear la cuenta:

- Asigna un correo corporativo `@elpuig.xeill.net` (el nombre de usuario sugerido, o uno generado a partir del nombre si no hay ninguno o ya está ocupado).
- Genera una contraseña temporal (que habrá que cambiar en el primer inicio de sesión).
- **Crea automáticamente el usuario EMS del profesor**, con el correo corporativo como nombre de usuario y el **inicio de sesión con Google ya conectado**: el profesor entra en el EMS con el botón de Google, no necesita ninguna contraseña separada y no se envía ningún correo de contraseña. Los profesores reciben los permisos de *Profesor*; el PAS recibe un usuario interno básico (sus permisos llegan con los roles/cargo).
- Envía las credenciales por correo a la dirección privada indicada en el paso 3 (el mensaje también explica cómo entrar en el EMS).
- Guarda un PDF con las credenciales en la ficha del profesor, en el bloque **Cuenta de Google** de la pestaña **Recursos humanos**. Solo lo ven los roles que gestionan la cuenta.

No hace falta pulsar nada más. Si faltaba algún dato obligatorio, complételo y guarde la ficha: la cuenta se crea de la misma manera. El botón **Crear cuenta de Google**, arriba de la ficha, solo aparece mientras el profesor no tiene cuenta corporativa y no se está creando ninguna (por ejemplo, si la creación automática ha fallado). Al pulsarla se inicia la creación, y en unos momentos el resultado aparece en el historial de mensajes de la ficha.

---

## Casos especiales

- **La cuenta existe en Google, pero la ficha no muestra el correo:** ocurre si la creación se interrumpió cuando Google ya había creado la cuenta. Elija **Crear cuenta de Google** en el menú **Acciones**: EMS reconoce que es la cuenta de esta persona (tiene su correo privado como correo de recuperación y está en la unidad organizativa del profesorado o del PAS) y la vincula a la ficha en lugar de crear otra. Si nadie había entrado todavía, le pone una contraseña temporal nueva y envía las credenciales; si ya se había usado, no le cambia la contraseña.
- **El profesor ya tenía un correo corporativo:** si el campo de correo de trabajo ya contenía una dirección `@elpuig.xeill.net`, el sistema la adopta tal cual y no crea una nueva. Si ese profesor todavía no tiene usuario EMS, aparece la opción **Crear usuario EMS** en el menú **Acciones** de la ficha en lugar de **Crear cuenta de Google** — solo crea/vincula el usuario EMS, sin tocar la cuenta de Google.
- **El profesor tiene un correo de trabajo de otro dominio:** el sistema no lo sobrescribe automáticamente; se publica un aviso en el historial de mensajes de la ficha para que se revise manualmente.
- **Asignación manual del correo:** la casilla **Asignar correo corporativo manualmente**, en la ficha del profesor, permite que Recursos Humanos introduzca el correo de trabajo a mano, para casos excepcionales. **Cuando está marcada, el sistema no genera ninguna cuenta automáticamente.** Una vez escrita una dirección corporativa, aparece el botón **Crear usuario EMS** para crear/vincular el usuario EMS correspondiente.
- **Corregir el nombre:** si el nombre del profesor se introdujo mal, corríjalo en la ficha y guarde. EMS actualiza por sí solo, en segundo plano, el nombre de su cuenta de Google (la primera palabra como nombre y el resto como apellidos), de modo que el nombre corregido es el que ven los compañeros en Gmail, Classroom y el resto de Google. Su usuario de EMS toma el nombre nuevo al instante. El historial de mensajes de la ficha confirma el cambio. La dirección de correo corporativa **no** cambia.
- **Baja (archivar la ficha):** archivar al empleado **desactiva inmediatamente su usuario EMS**, de modo que ya no puede iniciar sesión. También se archiva su horario, de modo que deja de aparecer en el tablero de guardias y en los pases de lista; si desarchiva al empleado, recupera el horario y los pases de lista tal como estaban. La cuenta de Google no se suspende al instante: EMS le envía un correo (a la dirección personal y a la corporativa) avisándole de que la cuenta se suspenderá dentro de 30 días, y muestra la fecha en la ficha. Si lo desarchiva antes de esa fecha, se restaura el usuario EMS y se anula la suspensión, y EMS le envía un correo para decirle que la cuenta no se desactivará. Si la cuenta ya se había suspendido, al desarchivarlo se reactiva y EMS le envía un correo para decirle que vuelve a estar activa. Para conservar la cuenta de Google aunque el empleado siga archivado, elija **Cancelar la desactivación programada** en el menú **Acciones** de la ficha. Para suspenderla de inmediato sin esperar, pulse **Suspender la cuenta de Google**.
- **Una plaza que todavía no cubre nadie:** en **Tipo de alta**, marque **Plaza pendiente de identificar** y rellene el **Código de plaza** (p. ej. `X1`) en lugar del correo personal. No tendrá cuenta de Google ni usuario de EMS hasta que se identifique (ver [Crear y editar profesorado](../head_of_studies/staff-management.md)).
- **La ficha ya existía como plaza "Pendiente de identificar":** si una importación de horarios o el jefe de estudios la crearon antes de conocer a la persona (ver "Docentes aún no contratados (pendientes de identificar)" en [Horarios de trabajo del profesorado y marcos de horario](working-schedules.md)), la ficha ya tiene el horario, las asignaturas y las listas de asistencia configurados — en **Tipo de alta** marque **Docente nominal**, haga los **Paso 2** y **Paso 3** anteriores (sustituir el nombre provisional, rellenar el correo personal) y guarde. La cuenta se crea automáticamente, y eso también hace desaparecer la etiqueta "Pendiente de identificar"; no hace falta rehacer nada del horario ya importado.

- **El profesor tiene usuario EMS, pero no puede entrar con Google:** si se pierde la conexión entre el usuario de EMS y su cuenta de Google, Google acepta el acceso, pero EMS responde *Acceso denegado*, y no se arregla restableciendo la contraseña. Entonces aparece la opción **Volver a vincular el acceso con Google** en el menú **Acciones** de la ficha, junto a **Suspender la cuenta de Google**. Al pulsarlo, se vuelve a pedir a Google el identificador de la cuenta y se restablece la conexión; el profesor ya puede entrar. No cambia nada más — ni la cuenta de Google, ni la contraseña, ni el correo corporativo — y no aparece mientras la conexión funciona.

- **El profesor ha olvidado la contraseña:** elija **Restablecer contraseña de Google** en el menú **Acciones** de la ficha y confirme. La cuenta recibe una contraseña temporal nueva, que hay que cambiar en el primer inicio de sesión; las credenciales nuevas se envían al correo personal del profesor y el PDF de la pestaña **Recursos humanos** se sustituye por el nuevo. Antes de restablecerla, compruebe que el correo personal es el actual del profesor: es donde llega la contraseña.

---

[← Volver al índice de Administrador](index.md)
