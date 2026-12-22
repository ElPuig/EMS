[Català](backup-drive.md) | [Castellano](../../es/admin/backup-drive.md) | [English](../../en/admin/backup-drive.md)

---

# Carpeta de còpies de seguretat a Drive

L'EMS pot guardar les còpies de seguretat de la base de dades en una carpeta de Drive en lloc del servidor (vegeu [Còpies de seguretat de la base de dades](backups.md), on es tria el lloc):

- cada còpia, xifrada, es desa en una carpeta d'una unitat compartida i s'elimina del disc del servidor;
- la còpia que l'EMS fa abans de cada desplegament també hi va, i surt a la llista de còpies;
- la rotació triada a Configuració (per antiguitat o per espai) envia les més antigues a la paperera de la unitat compartida; els altres fitxers de la carpeta no es toquen;
- si Drive no respon, la còpia espera al servidor i es puja més tard: no es perd res.

**Rol necessari:** Administrador

---

## Accés

Aneu a: **Configuració → Gestió de l'EMS → Configuració de les còpies de seguretat → Carpeta de còpies de seguretat a Drive**

---

## Configuració

1. A Google Drive, creeu una carpeta en una unitat compartida i copieu-ne l'enllaç. **Les còpies de seguretat contenen totes les dades personals del centre**: doneu a la carpeta un accés restringit, no el de les actes.
2. Afegiu el compte de servei de la integració de Google Workspace (el `client_email` de la seva clau JSON) com a membre d'aquesta unitat compartida, amb el rol **Gestor de contingut**.
3. A l'EMS, enganxeu l'enllaç a **Carpeta de còpies de seguretat a Drive**, deseu i premeu **Prova Drive**. Només quan la prova funciona es pot triar **A Drive** com a lloc de les còpies.

La integració de Google Workspace ha d'estar activada (**Activar Google Workspace**) i el **Mode de prova (dry-run)** desactivat: amb ell activat no s'envia res a Drive i la prova falla.

Per deixar d'usar Drive, trieu **En aquest servidor** a **On es guarden les còpies**: les còpies tornen primer al servidor.

## Xifratge

Cada còpia es xifra abans de sortir del servidor, amb la clau de **Configuració → Clau de xifratge de les còpies**; només la pot obrir qui tingui la clau privada corresponent. Vegeu [Còpies de seguretat de la base de dades](backups.md).

---

[← Tornar a l'índex](index.md)
