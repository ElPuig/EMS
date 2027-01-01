[Català](../../ca/admin/database-jit.md) | [Castellano](database-jit.md) | [English](../../en/admin/database-jit.md)

---

# Velocidad de la base de datos: la opción JIT

PostgreSQL, la base de datos que usa EMS, tiene una función llamada **JIT** que prepara las consultas más pesadas antes de ejecutarlas. Con los datos de varios cursos hace que EMS vaya más lento en lugar de más rápido: el Historial de asistencia de un profesor puede tardar medio segundo en lugar de unas centésimas. Por eso EMS la desactiva **por sí solo**, y únicamente en su base de datos: los demás programas del mismo servidor no lo notan.

**Rol necesario:** acceso a la línea de comandos del servidor. En EMS no hay que hacer nada.

---

## Cuándo se hace

Cada vez que arranca, EMS comprueba la opción y desactiva JIT si nadie ha elegido nada. Esto incluye una instalación nueva, una actualización y una copia de seguridad restaurada.

---

## Cómo se comprueba

En el servidor (`ems` es el nombre de la base de datos):

```
sudo -u odoo psql -d ems -c "SHOW jit"
```

La respuesta debe ser `off`.

Si es `on`, busca "JIT could not be turned off" en el registro de Odoo: el usuario de la base de datos no tiene permiso para cambiarla. El mensaje incluye el comando exacto que hay que ejecutar como administrador de PostgreSQL (`sudo -u postgres psql`). Después, reinicia Odoo.

---

## Cómo se deshace

Para volver a activar JIT y que EMS **lo respete**:

```
sudo -u odoo psql -d ems -c "ALTER DATABASE ems SET jit = on"
```

Para volver a la opción de EMS:

```
sudo -u odoo psql -d ems -c "ALTER DATABASE ems RESET jit"
```

Reinicia Odoo después de cualquiera de los dos: la opción solo llega a las conexiones nuevas. Después de `RESET`, al arrancar EMS vuelve a desactivar JIT; por tanto, `RESET` no sirve para dejarla activada.

Esta opción no forma parte de las copias de seguridad: si habías vuelto a activar JIT, hazlo otra vez después de restaurar una.

---

[← Volver al índice de Administrador](index.md)
