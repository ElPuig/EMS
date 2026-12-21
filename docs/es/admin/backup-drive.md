[Català](../../ca/admin/backup-drive.md) | [Castellano](backup-drive.md) | [English](../../en/admin/backup-drive.md)

---

# Carpeta de copias de seguridad en Drive

EMS puede guardar en Drive una copia de la copia de seguridad hecha antes de cada despliegue:

- tras un despliegue correcto, la copia de seguridad (base de datos y ficheros, en un único `.zip`) se guarda en una carpeta de una unidad compartida;
- las copias de más de 30 días se envían a la papelera de la unidad compartida; los demás ficheros de la carpeta no se tocan;
- si la subida falla, el despliegue no se ve afectado: la copia se mantiene en el servidor y el registro del despliegue lo avisa.

**Rol necesario:** Administrador

---

## Acceso

Id a: **Ajustes → Gestión del EMS → Configuración de Google Workspace → Carpeta de copias de seguridad en Drive**

---

## Configuración

1. En Google Drive, cread una carpeta en una unidad compartida y copiad su enlace. **Las copias de seguridad contienen todos los datos personales del centro**: dad a la carpeta un acceso restringido, no el de las actas.
2. Añadid la cuenta de servicio de la integración de Google Workspace (el `client_email` de su clave JSON) como miembro de esa unidad compartida, con el rol **Gestor de contenido**.
3. En EMS, pegad el enlace en **Carpeta de copias de seguridad en Drive** y guardad.

La integración de Google Workspace debe estar activada (**Activar Google Workspace**). Con el **Modo de prueba (dry-run)** activado no se sube nada: EMS solo escribe en el registro qué habría subido.

Para dejar de subir copias, vaciad el campo. Los ficheros que ya están en la carpeta se quedan.

---

[← Volver al índice](index.md)

## Cifrado

Si la empresa tiene una clave de cifrado de las copias (**Ajustes → Clave de cifrado de las copias**), la copia que se sube a Drive se cifra con ella y el nombre termina en `.gpg`; solo puede abrirla quien tenga la clave privada correspondiente. Véase [Copias de seguridad de la base de datos](backups.md).
