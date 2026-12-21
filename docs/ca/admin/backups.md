[Català](backups.md) | [Castellano](../../es/admin/backups.md) | [English](../../en/admin/backups.md)

---

# Còpies de seguretat de la base de dades

Els administradors fan una còpia de seguretat de tota la base de dades des del mateix EMS, sense accés al servidor:

- trieu el **format**: un `.zip` amb la base de dades i els fitxers (documents, fotos, adjunts), o un arxiu `pg_dump` només amb la base de dades;
- trieu **on va**: la carpeta de còpies de Drive, una descàrrega al vostre ordinador, o totes dues coses;
- la còpia sempre va **xifrada** amb la clau pública del centre: només la pot obrir qui tingui la clau privada corresponent, ni tan sols l'EMS ni un administrador.

**Rol necessari:** Administrador

![Una còpia feta](../../assets/admin/db_backup_form.png)

---

## Abans de la primera còpia: la clau de xifratge

Navegueu a: **Configuració → Gestió EMS → Configuració de Google Workspace → Clau de xifratge de les còpies**

Enganxeu-hi la clau **pública** (el text entre `-----BEGIN PGP PUBLIC KEY BLOCK-----` i `-----END PGP PUBLIC KEY BLOCK-----`) i deseu. Una clau privada es rebutja: el servidor no ha de poder llegir mai les còpies que fa. L'EMS no inicia cap còpia mentre no hi hagi aquesta clau.

La mateixa clau xifra la còpia de cada desplegament que es carrega a Drive (vegeu [Carpeta de còpies de seguretat a Drive](backup-drive.md)).

---

## Fer una còpia

Navegueu a: **Configuració → Còpies de seguretat**

1. Premeu **Nou**.
2. Trieu el **format**:
   - **Zip: base de dades i fitxers**: tot, per restaurar una còpia completa de l'EMS. És la més pesada.
   - **pg_dump: només la base de dades**: més lleugera i ràpida; no té documents ni fotos.
3. Trieu **on**: **Puja a Drive** (cal la integració de Google Workspace i la carpeta de còpies), **Descarrega-la aquí**, o totes dues.
4. Al menú **Accions**, premeu **Inicia la còpia** i confirmeu.

La còpia es fa en segon pla i pot trigar uns quants minuts: podeu sortir de la pàgina i tornar a la llista. L'estat passa d'**En curs** a **Feta**, o a **Fallida** amb el motiu escrit al formulari. Feu-la fora de l'horari de classe sempre que pugueu: carrega el servidor.

---

## Descarregar-la

Quan la còpia és **Feta** i heu triat descarregar-la, obriu-la i premeu **Accions → Descarrega**.

- L'enllaç funciona **una sola vegada** i durant **24 hores**: després de la primera descàrrega, o passat aquest temps, el fitxer s'elimina del servidor.
- El fitxer acaba en `.gpg`: està xifrat. Qui tingui la clau privada l'obre amb `gpg --decrypt <fitxer>.gpg > <fitxer>`.
- Només els administradors la poden descarregar.

Si va a Drive, el fitxer es puja a la carpeta de còpies amb el mateix nom i es conserva 30 dies.

---

## Convé saber

- La llista desa qui ha fet cada còpia i quan; eliminar una entrada elimina també el seu fitxer del servidor.
- Si una còpia no s'inicia, el missatge diu què falta: la clau de xifratge, una destinació o la configuració de Drive.
- La pàgina web antiga per gestionar bases de dades està desactivada per a tothom: aquesta pantalla la substitueix.

---

[← Tornar a l'índex](index.md)
