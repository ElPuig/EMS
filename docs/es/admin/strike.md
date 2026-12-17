[Català](../../ca/admin/strike.md) | [Castellano](strike.md) | [English](../../en/admin/strike.md)

---

# Strikes: gestionar motivos y umbral de escalado

**Rol necesario:** Administrador/a

---

## Gestionar los motivos de strike

Los motivos entre los que eligen los profesores al poner un strike se configuran en **Convivencia → Configuración → Strikes → Motivos**.

![Listado de motivos de strike](../../assets/admin/admin-strike-reasons-list.png)

- Cada motivo tiene un **Nombre** (traducible) y una **Secuencia** (arrastra para reordenar — el primero activo de la lista es el motivo preseleccionado en los dos diálogos de strike: pasar lista y **Nuevo strike**).
- Usa la acción estándar **Archivar** (menú ⚙ del formulario, o selecciona filas en la lista y usa el mismo menú) para retirar un motivo sin borrarlo — los strikes existentes lo siguen referenciando correctamente. Los motivos archivados quedan ocultos por defecto; usa **Filtros → Archivado** en la lista para volver a verlos, o para desarchivar uno.
- El motivo inicial "Other / General" (`ems.strike_reason_other`) es el primero de la lista, así que es el que se preselecciona por defecto — mantenlo activo y arriba del todo si no quieres otro motivo por defecto.
- **Avisar a la familia al instante**: actívalo en un motivo cuyos strikes deban llegar siempre y de inmediato a la familia, diga lo que diga la opción de [Configurar la notificación a la familia](#configurar-la-notificación-a-la-familia). El motivo *Uso inadecuado de un dispositivo móvil o equipo electrónico* viene con la opción activada. La regla habitual sobre a quién se puede avisar sigue vigente (la familia de un menor, o de un alumno mayor de edad que haya autorizado compartir).

---

## Configurar el umbral de escalado

En **Ajustes → Gestión EMS → "Strikes Settings" (Configuración de strikes)**, define cuántos strikes acumulados disparan un correo de escalado al coordinador de convivencia — el coordinador vuelve a ser notificado cada vez que el recuento llega a un nuevo múltiplo de ese número (por ejemplo, con el valor por defecto de 3: en los strikes 3, 6, 9...).

---

## Configurar la notificación a la familia

En el mismo bloque "Strikes Settings" hay también una opción **Family notification**: **All strikes** notifica a la familia en cada strike (según la regla habitual de minoría de edad/autorización), **Kicked out only** solo la notifica cuando el strike también tiene marcado "Expulsado de clase". El alumno y el tutor de grupo siempre son notificados en cualquier caso. Las instalaciones nuevas empiezan con **Kicked out only**; una instalación que actualiza desde una versión anterior mantiene **All strikes**.

---

## Configurar el aviso de posible duplicado

El mismo bloque "Strikes Settings" también tiene la opción **Aviso de posible duplicado**: si un docente ya ha puesto un strike al mismo alumno durante estos minutos (1 por defecto), desde la misma sesión del pase de lista o desde el diálogo **Nuevo strike**, se le avisa y se le pide que lo confirme antes de enviar uno nuevo. Pon 0 para desactivar el aviso.

---

## Asignar el rol de Convivencia

Los coordinadores de convivencia se asignan como cualquier otro rol, en **Comunidad → Configuración → Profesorado → Roles**, añadiendo un empleado al rol "Coexistence coordinator". A diferencia de la mayoría de roles de coordinación, este no se limita a una sola persona — asigna uno por cada rama de Jefatura de Estudios / Jefatura de Estudios Adjunta según convenga, ya que los correos de escalado se envían al coordinador de la rama del alumno: el que depende de la Jefatura de Estudios del departamento que gestiona el grupo del alumno (indicado en cada estudio, en el campo **Gestionado por el departamento**), o de la del tutor cuando ningún departamento lo gestiona. Si ninguno de los dos caminos lleva a un coordinador, lo reciben todos los coordinadores. Consulta el manual [Roles de profesorado y niveles de permisos](teacher-roles.md) para el flujo general de asignación de roles.

---

[← Volver a los manuales de Administrador](index.md)
