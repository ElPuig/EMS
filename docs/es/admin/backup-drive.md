[Català](../../ca/admin/backup-drive.md) | [Castellano](backup-drive.md) | [English](../../en/admin/backup-drive.md)

---

# Carpeta de copias de seguridad en Drive

EMS puede guardar las copias de seguridad de la base de datos en una carpeta de Drive en lugar de en el servidor (ved [Copias de seguridad de la base de datos](backups.md), donde se elige el sitio):

- cada copia, cifrada, se sube a una carpeta de una unidad compartida y se elimina del disco del servidor;
- la copia que EMS hace antes de cada despliegue también va allí, y aparece en la lista de copias;
- la rotación elegida en Ajustes (por antigüedad o por espacio) envía las más antiguas a la papelera de la unidad compartida; los demás ficheros de la carpeta no se tocan;
- si Drive no responde, la copia espera en el servidor y se sube más tarde: no se pierde nada.

**Rol necesario:** Administrador

---

## Acceso

Navegad a: **Ajustes → Gestión EMS → Configuración de las copias de seguridad → Carpeta de copias de seguridad en Drive**

---

## Configuración

1. En Google Drive, cread una carpeta en una unidad compartida y copiad su enlace. **Las copias de seguridad contienen todos los datos personales del centro**: dad a la carpeta un acceso restringido, no el de las actas.
2. Añadid la cuenta de servicio de la integración de Google Workspace (el `client_email` de su clave JSON) como miembro de esa unidad compartida, con el rol **Gestor de contenido**.
3. En EMS, pegad el enlace en **Carpeta de copias de seguridad en Drive**, guardad y pulsad **Probar Drive**. Solo cuando la prueba funciona se puede elegir **En Drive** como sitio de las copias.

La integración de Google Workspace debe estar activada (**Activar Google Workspace**) y el **Modo de prueba (dry-run)** desactivado: con él activado no se envía nada a Drive y la prueba falla.

Para dejar de usar Drive, elegid **En este servidor** en **Dónde se guardan las copias**: las copias vuelven primero al servidor.

## Cifrado

Cada copia se cifra antes de salir del servidor, con la clave de **Ajustes → Clave de cifrado de las copias**; solo puede abrirla quien tenga la clave privada correspondiente. Ved [Copias de seguridad de la base de datos](backups.md).

---

[← Volver al índice](index.md)
