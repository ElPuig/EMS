[Català](backup-drive.md) | [Castellano](../../es/admin/backup-drive.md) | [English](../../en/admin/backup-drive.md)

---

# Carpeta de còpies de seguretat a Drive

EMS pot guardar a Drive una còpia de la còpia de seguretat feta abans de cada desplegament:

- després d'un desplegament correcte, la còpia de seguretat (base de dades i fitxers, en un únic `.zip`) es desa en una carpeta d'una unitat compartida;
- les còpies de més de 30 dies s'envien a la paperera de la unitat compartida; els altres fitxers de la carpeta no es toquen;
- si la pujada falla, el desplegament no se'n ressent: la còpia es manté al servidor i el registre del desplegament ho avisa.

**Rol necessari:** Administrador

---

## Accés

Aneu a: **Configuració → Gestió de l'EMS → Configuració de Google Workspace → Carpeta de còpies de seguretat a Drive**

---

## Configuració

1. A Google Drive, creeu una carpeta en una unitat compartida i copieu-ne l'enllaç. **Les còpies de seguretat contenen totes les dades personals del centre**: doneu a la carpeta un accés restringit, no el de les actes.
2. Afegiu el compte de servei de la integració de Google Workspace (el `client_email` de la seva clau JSON) com a membre d'aquesta unitat compartida, amb el rol **Gestor de contingut**.
3. A EMS, enganxeu l'enllaç a **Carpeta de còpies de seguretat a Drive** i deseu.

La integració de Google Workspace ha d'estar activada (**Activar Google Workspace**). Amb el **Mode de prova (dry-run)** activat no es puja res: EMS només escriu al registre el que hauria pujat.

Per deixar de pujar còpies, buideu el camp. Els fitxers que ja són a la carpeta s'hi queden.

---

[← Tornar a l'índex](index.md)

## Xifratge

Si l'empresa té una clau de xifratge de les còpies (**Configuració → Clau de xifratge de les còpies**), la còpia pujada a Drive es xifra amb ella i el nom acaba en `.gpg`; només la pot obrir qui tingui la clau privada corresponent. Vegeu [Còpies de seguretat de la base de dades](backups.md).
