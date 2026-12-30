[Català](../../ca/admin/equipment-loans.md) | [Castellano](equipment-loans.md) | [English](../../en/admin/equipment-loans.md)

---

# Préstamo de portátiles

Prestar un portátil a un alumno o a una persona del personal, pedir que lo acepte, entregarlo y recuperarlo.

**Quién lo usa:** la coordinación TAC, Dirección y jefatura de estudios. Secretaría lo consulta todo sin cambiar nada.

| Paso | Quién lo hace |
|------|---------------|
| 1. Asignar el portátil | Quien gestiona el equipamiento |
| 2. Aceptar el préstamo | La familia, el alumno mayor de edad o la persona del personal |
| 3. Preparar el portátil | La coordinación TAC |
| 4. Entregarlo | Quien gestiona el equipamiento |
| 5. Registrar su devolución | Quien gestiona el equipamiento |

Los pasos 2 y 3 se pueden hacer en cualquier orden. Sin los dos, el portátil no se puede entregar.

---

## Antes de empezar: activar el texto del préstamo

**Gestión académica → Configuración → Formularios de autorización**

1. Aplica el filtro **Archivado** y abre **Préstec d'un portàtil del centre**.
2. Revisa el texto y cambia lo que haga falta.
3. Haz clic en la rueda dentada ⚙ → **Desarchivar**.
4. Haz lo mismo con el del personal.

Hasta que el formulario no está activo, no se puede pedir que se acepte ningún préstamo.

---

## Prestar un portátil

**Equipamiento → Préstamos → Préstamos → Nuevo**

1. Elige **Estudiante** o **Personal** y la persona.
2. Indica el portátil. Puedes leer su etiqueta arriba, con un lector de códigos, con **Cámara** o con **Foto**, o escribir su número de serie. También lo puedes elegir en el campo **Portátil**, que solo ofrece los **disponibles**.
3. Guarda.
4. Haz clic en **Acciones → Pide la aceptación del préstamo**. El alumnado y las familias reciben un correo y responden en el portal; el personal recibe una tarea y responde en EMS.

![Préstamo nuevo, con el lector de etiquetas](../../assets/admin/admin-equipment-loan-new.png)

![Préstamo de un portátil](../../assets/admin/admin-equipment-loan-form.png)

- Si el portátil que lees está prestado, dado de baja o sin registrar, EMS lo dice y no lo pone en el préstamo.
- Un alumno solo puede tener un portátil. Si una persona del personal ya tiene otro, EMS avisa, pero lo permite.
- Un portátil para el alumnado no se puede prestar al personal, ni al revés: cámbialo antes en su ficha, con la nueva dirección de VPN.
- Para insistir a quien no ha respondido, usa **Acciones → Vuelve a pedir la aceptación**.
- La respuesta te llega en el resumen diario.

---

## Prestar portátiles a todo un grupo

**Equipamiento → Préstamos → Presta a un grupo**

1. Elige el grupo. Salen los alumnos que aún no tienen portátil.
2. Asigna los portátiles de la forma que te vaya mejor:
   - Haz clic en **Asigna automáticamente**: EMS reparte uno de los disponibles a cada alumno que no tiene.
   - Lee las etiquetas una a una: cada portátil se asigna al siguiente alumno de la lista.
   - Elígelo a mano en la línea de cada alumno. Los que ya has elegido no salen en las demás líneas.
3. Deja marcado **Pedir la aceptación ahora** si quieres que les llegue el correo enseguida.
4. Haz clic en **Presta**.

Arriba se ve cuántos alumnos no tienen portátil y cuántos portátiles quedan disponibles.

![Prestar portátiles a un grupo](../../assets/admin/admin-equipment-loan-group.png)

---

## Preparar y entregar

1. Descarga el fichero para Ansible: **Equipamiento → Configuración → Fichero para Ansible** (todos los pendientes), o marca unos cuantos en **Equipos por configurar** y haz clic en **Acciones → Fichero para Ansible**.
   - Cada línea dice el usuario que hay que crear, el que hay que borrar y si el portátil se tiene que instalar o solo cambia de usuario.
   - Los que tienen algo en la columna **Qué le falta** no salen en el fichero: completa su ficha (VPN, IP de Wi-Fi) o el correo corporativo de la persona. Si la persona no tiene, marca **Usuario invitado** en la ficha del portátil.
   - El fichero no lleva claves ni la contraseña, solo su resumen cifrado. Los del usuario `convidat` salen sin él.
   - Los portátiles en uso con la contraseña cambiada también salen, con **Solo cambia la contraseña**.
2. Cuando el portátil ya tiene el usuario creado, haz clic en **Acciones → Ya está configurado** en el préstamo, o márcalo en **Equipos por configurar** y haz clic en el mismo botón. EMS te pide confirmación.
3. El filtro **Por entregar** muestra los que ya se pueden dar.
4. Abre el préstamo, haz clic en **Acciones → Entrega** y lee la etiqueta del portátil. Si no es el de este préstamo, EMS te lo dice.
5. Indica si va con cargador y, si hace falta, en qué estado se entrega.

![Fichero para Ansible](../../assets/admin/admin-equipment-ansible.png)

![Entrega de un portátil](../../assets/admin/admin-equipment-loan-deliver.png)

---

## La contraseña del portátil

EMS la genera cuando descargas el fichero para Ansible. Para verla, abre el préstamo y haz clic en **Acciones → Ver la contraseña**.

![Contraseña de un portátil](../../assets/admin/admin-equipment-password.png)

**Quién puede verla:** quien gestiona el equipamiento, el tutor del alumno y sus superiores, y la persona que tiene el portátil cuando ya se le ha entregado (el alumno, en el portal). La pestaña **Quién ha visto la contraseña** dice quién la ha consultado y cuándo.

Para cambiarla:

1. Haz clic en **Acciones → Cambiar la contraseña**. Mientras el portátil no la tiene, se muestran la anterior y la nueva.
2. Descarga el fichero para Ansible y ejecútalo. El filtro **Contraseña por cambiar** muestra los portátiles pendientes.
3. Haz clic en **Acciones → Ya está configurado**.

Los préstamos que has cargado como ya entregados no tienen contraseña en EMS hasta que la cambias.

---

## Registrar la devolución

1. Abre el préstamo y haz clic en **Acciones → Registra la devolución**.
2. Lee la etiqueta del portátil.
3. Indica dónde se guarda, si devuelve el cargador y si tiene desperfectos. EMS propone el lugar donde estaba antes del préstamo.

Con **Hay que volver a configurarlo** marcado, el portátil va a **Equipos por configurar** antes de volver a prestarse; si lo desmarcas, queda disponible enseguida. El préstamo queda en su historial.

---

## Si se va del centro sin devolverlo

La baja o la graduación no se detienen. Lo que aún no se había entregado se anula. Si tiene el portátil, el préstamo sigue abierto, sale en el filtro **Por recuperar** y se crea la tarea **Recuperad el portátil de...**, con el nombre y el número de serie. El préstamo conserva el grupo en el que estaba el alumno.

Para elegir quién recibe esa tarea, abre la [asignación de tareas](task-assignment.md) y busca **Recuperad el portátil**. Si no hay nadie elegido, la recibe la coordinación TAC.

---

## Si lo roban o se pierde

[Da de baja el portátil](equipment.md) con el motivo **Robado** o **Perdido**: el préstamo se cierra solo. Con cualquier otro motivo, registra antes su devolución.

---

## Cuando un alumno cumple 18 años

EMS le pide que acepte él mismo el préstamo. Mientras tanto, conserva el portátil. La respuesta de la familia se mantiene en el préstamo.

---

## Cargar los préstamos que ya tenéis

1. Importa antes los portátiles (ver [Inventario de portátiles](equipment.md)).
2. En la lista de préstamos, haz clic en la rueda dentada ⚙ → **Importar registros** y descarga la **Plantilla para los préstamos actuales**.
3. Rellena una fila por préstamo: el número de serie, el IDALU del alumno (o el correo corporativo, también para el personal), la fecha y `1` en `already_delivered`.
4. Sube el fichero, haz clic en **Prueba** y, si no hay errores, en **Importar**.
5. Márcalos en la lista y haz clic en **Pide la aceptación del préstamo**.

---

[← Volver al índice](index.md)
