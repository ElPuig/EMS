[Català](../../ca/admin/backups.md) | [Castellano](backups.md) | [English](../../en/admin/backups.md)

---

# Copias de seguridad de la base de datos

Los administradores hacen una copia de seguridad de toda la base de datos desde el propio EMS, sin acceso al servidor:

- elegís el **formato**: un `.zip` con la base de datos y los ficheros (documentos, fotos, adjuntos), o un archivo `pg_dump` solo con la base de datos;
- elegís **adónde va**: se sube a la carpeta de copias de Drive, se descarga en vuestro ordenador, o ambas cosas;
- la copia siempre va **cifrada** con la clave pública del centro: solo puede abrirla quien tenga la clave privada correspondiente, ni siquiera EMS ni un administrador.

**Rol necesario:** Administrador

![Una copia hecha](../../assets/admin/db_backup_form.png)

---

## Antes de la primera copia: la clave de cifrado

Navegad a: **Ajustes → Gestión EMS → Configuración de Google Workspace → Clave de cifrado de las copias**

Pegad la clave **pública** (el texto entre `-----BEGIN PGP PUBLIC KEY BLOCK-----` y `-----END PGP PUBLIC KEY BLOCK-----`) y guardad. Una clave privada se rechaza: el servidor no debe poder leer nunca las copias que hace. EMS no inicia ninguna copia mientras no esté esta clave.

La misma clave cifra la copia de cada despliegue que se sube a Drive (ved [Carpeta de copias de seguridad en Drive](backup-drive.md)).

---

## Hacer una copia

Navegad a: **Ajustes → Copias de seguridad**

1. Pulsad **Nuevo**.
2. Elegid el **formato**:
   - **Zip: base de datos y ficheros**: todo, para restaurar una copia completa de EMS. Es la más pesada.
   - **pg_dump: solo la base de datos**: más ligera y rápida; no tiene documentos ni fotos.
3. Elegid **dónde**: **Subir a Drive** (hace falta la integración de Google Workspace y la carpeta de copias), **Descargarla aquí**, o ambas.
4. En el menú **Acciones**, pulsad **Iniciar copia** y confirmad.

La copia se hace en segundo plano y puede tardar varios minutos: podéis salir de la página y volver a la lista. El estado pasa de **En curso** a **Hecha**, o a **Fallida** con el motivo escrito en el formulario. Hacedla fuera del horario de clase siempre que podáis: carga el servidor.

---

## Descargarla

Cuando la copia está **Hecha** y habéis elegido descargarla, abridla y pulsad **Acciones → Descargar**.

- El enlace funciona **una sola vez** y durante **24 horas**: tras la primera descarga, o pasado ese tiempo, el fichero se elimina del servidor.
- El fichero acaba en `.gpg`: está cifrado. Quien tenga la clave privada lo abre con `gpg --decrypt <fichero>.gpg > <fichero>`.
- Solo los administradores pueden descargarla.

Si va a Drive, el fichero se sube a la carpeta de copias con el mismo nombre y se conserva 30 días.

---

## Conviene saber

- La lista guarda quién ha hecho cada copia y cuándo; eliminar una entrada elimina también su fichero del servidor.
- Si una copia no se inicia, el mensaje dice qué falta: la clave de cifrado, un destino o la configuración de Drive.
- La antigua página web para gestionar bases de datos está desactivada para todo el mundo: esta pantalla la sustituye.

---

[← Volver al índice](index.md)
