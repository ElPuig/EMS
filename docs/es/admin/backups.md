[Català](../../ca/admin/backups.md) | [Castellano](backups.md) | [English](../../en/admin/backups.md)

---

# Copias de seguridad de la base de datos

Los administradores hacen, consultan, descargan y borran copias de toda la base de datos desde el propio EMS, sin acceso al servidor:

- la copia **se cifra por defecto** con la clave pública del centro: solo puede abrirla quien tenga la clave privada correspondiente, ni siquiera EMS ni un administrador. El cifrado se puede desactivar (ved más abajo), pero entonces quien pueda leer la carpeta de copias, en Drive o en el servidor, u obtenga una copia descargada, lee todos los datos personales del centro;
- se guarda en **un solo sitio**, el que se elige en Ajustes: **en este servidor** o **en Drive**;
- la copia que EMS hace antes de cada despliegue aparece en la misma lista.

**Rol necesario:** Administrador

---

## Configuración

Navegad a: **Ajustes → Gestión EMS → Configuración de las copias de seguridad**

1. **Cifrar las copias** (marcado por defecto, recomendado). Mientras está marcado, la **Clave de cifrado de las copias** es obligatoria: no se pueden guardar los ajustes sin la clave, o sin desmarcar la opción. Si la desmarcáis, las copias se guardan tal cual, sin la extensión `.gpg`.
2. **Clave de cifrado de las copias**: pegad la clave **pública** (el texto entre `-----BEGIN PGP PUBLIC KEY BLOCK-----` y `-----END PGP PUBLIC KEY BLOCK-----`) y guardad. Una clave privada se rechaza: el servidor no debe poder leer nunca las copias que hace. No se inicia ninguna copia hasta que existe esta clave.
3. **Dónde se guardan las copias**: **En este servidor** (por defecto) o **En Drive**.
4. **Rotación de las copias**: ved más abajo.

![Configuración de las copias](../../assets/admin/admin-backups-settings.png)

### Guardarlas en Drive

1. Elegid **En Drive**: aparece el ajuste **Carpeta de copias de seguridad en Drive** (hace falta tener activada la integración de Google Workspace). Rellenadlo (una carpeta de una unidad compartida con acceso restringido, con la cuenta de servicio de la integración de Google Workspace como **Gestor de contenido**; ved [Carpeta de copias de seguridad en Drive](backup-drive.md)).
2. Guardad. EMS **prueba primero la carpeta**: sube un fichero diminuto, lo encuentra y lo envía a la papelera. Si Drive no lo acepta, se muestra el motivo y no cambia nada. La prueba se repite también cada día mientras se usa Drive: si Drive deja de aceptar ficheros (una credencial caducada, una carpeta movida), los administradores lo saben por el resumen diario.

Cambiar el sitio **mueve todas las copias existentes** al nuevo en segundo plano: del servidor a Drive se suben y después se borran del disco; de Drive al servidor se bajan (EMS comprueba antes que hay espacio) y después van a la papelera de Drive. El sitio solo cambia cuando todas se han movido; si una falla, el motivo se muestra en Ajustes y todo queda donde estaba. Si cambiáis la carpeta de Drive, se prueba de nuevo al guardar.

Si Drive no responde cuando se hace una copia, la copia **espera en el servidor** (la lista muestra *Esperando Drive*) y se sube más tarde, cada hora. No se pierde nada. Tras varios intentos fallidos, o si las copias que esperan ocupan demasiado espacio, los administradores lo saben por el resumen diario.

---

## Hacer una copia

Navegad a: **Ajustes → Copias de seguridad**

1. Pulsad **Nuevo**.
2. Elegid el **formato**:
   - **Zip: base de datos y ficheros**: todo, para restaurar una copia completa de EMS. Es la más pesada.
   - **pg_dump: solo la base de datos**: más ligera y rápida; no tiene documentos ni fotos.
3. Pulsad **Iniciar copia** (guardar el formulario hace lo mismo): la copia se inicia al instante, no hay borrador.

La copia se ejecuta en segundo plano y puede tardar varios minutos: podéis salir de la página y volver. El estado pasa de **En proceso** a **Hecho**, o **Fallido** con el motivo escrito en el formulario. Hacedla fuera del horario de clase si podéis: carga el servidor.

---

## La lista

Al abrir **Ajustes → Copias de seguridad** la lista se actualiza con Drive (cuando es allí donde se guardan). Cada línea muestra la fecha, el origen (**Ajustes**, **Despliegue** o **Encontrada en Drive**, para un fichero que alguien ha puesto en la carpeta), la versión de EMS, quién la pidió, el formato, el tamaño y dónde se guarda.

![Lista de copias](../../assets/admin/admin-backups-list.png)

- **Descargar**: abrid la copia y pulsad **Acciones → Descargar**. Si la copia está cifrada, el fichero termina en `.gpg`: quien tenga la clave privada lo abre con `gpg --decrypt <fichero>.gpg > <fichero>`. Se puede descargar tantas veces como haga falta mientras exista.
- **Borrar**: seleccionadla en la lista y borradla. Se elimina del servidor, o va a la papelera de Drive (recuperable durante 30 días).

---

## Rotación

Para que las copias no se acumulen, en **Rotación de las copias** elegid:

- **Conservarlo todo**: no se elimina nada.
- **Por antigüedad**: se eliminan las copias más viejas que los días indicados.
- **Por espacio ocupado**: cuando las copias juntas ocupan más de los megabytes indicados, se eliminan las más antiguas.

En ambos casos **las últimas N copias no se eliminan nunca** (3 por defecto), de modo que un límite demasiado bajo no puede dejar el centro sin copia. La rotación se ejecuta una vez al día.

---

## Restaurar una copia cuando EMS no está disponible

Si se pierde el servidor y no hay interfaz web, una copia se restaura desde la línea de comandos con `scripts/restore_backup.sh` (en la carpeta de EMS de cualquier máquina instalada con `install.sh`). Os hacen falta:

- el **fichero de la copia**: descargadlo de la carpeta de Drive con el navegador (no hace falta EMS), o copiadlo de `ems_backups` en la carpeta de datos de Odoo si se guarda en el servidor;
- la **clave privada** de las copias, importada en el llavero de gpg del usuario que ejecuta el script (`gpg --import private.asc`).

```
scripts/restore_backup.sh ems_v18.0.0.59.0_2026-12-22_09-00-00.zip.gpg --db ems_restored
```

Por defecto la copia se restaura en una base de datos **nueva** llamada `ems_restored`, aislada del servicio de Odoo: podéis consultarla con `sudo -u postgres psql -d ems_restored` sin que se ejecute ninguna tarea ni ningún correo. Para ponerla en producción, parad el servicio y ejecutad el script con `--db ems --replace`; después ejecutad `./upgrade.sh` para dejar la base de datos al día con el código instalado y arrancad el servicio.

**Guardad aparte el `odoo.conf` del servidor, en un sitio seguro** (al menos el valor de `secret`): una copia no lo contiene, y sin él no se pueden descifrar las contraseñas de integraciones guardadas en la base de datos.

---

## Bueno saber

- Si una copia no se inicia, el mensaje dice qué falta: la clave de cifrado (o elegir no cifrar), poco espacio libre en disco (se pide el doble del tamaño de la base de datos) o un traslado de copias en curso.
- Una copia en curso no se puede borrar.
- La antigua página web para gestionar bases de datos está desactivada para todos: esta pantalla la sustituye.

---

[← Volver al índice](index.md)
