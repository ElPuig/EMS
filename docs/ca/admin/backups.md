[Català](backups.md) | [Castellano](../../es/admin/backups.md) | [English](../../en/admin/backups.md)

---

# Còpies de seguretat de la base de dades

Els administradors fan, consulten, descarreguen i esborren còpies de tota la base de dades des del mateix EMS, sense accés al servidor:

- la còpia **es xifra per defecte** amb la clau pública del centre: només la pot obrir qui tingui la clau privada corresponent, ni tan sols l'EMS ni un administrador. El xifratge es pot desactivar (vegeu més avall), però llavors qui pugui llegir la carpeta de còpies, a Drive o al servidor, o obtingui una còpia descarregada, llegeix totes les dades personals del centre;
- es guarda en **un sol lloc**, el que es tria a Configuració: **en aquest servidor** o **a Drive**;
- la còpia que l'EMS fa abans de cada desplegament surt a la mateixa llista.

**Rol necessari:** Administrador

---

## Configuració

Navegueu a: **Configuració → Gestió EMS → Configuració de les còpies de seguretat**

1. **Xifra les còpies** (marcat per defecte, recomanat). Mentre està marcat, la **Clau de xifratge de les còpies** és obligatòria: no es poden desar els ajustos sense la clau, o sense desmarcar l'opció. Si la desmarqueu, les còpies es guarden tal qual, sense l'extensió `.gpg`.
2. **Clau de xifratge de les còpies**: enganxeu-hi la clau **pública** (el text entre `-----BEGIN PGP PUBLIC KEY BLOCK-----` i `-----END PGP PUBLIC KEY BLOCK-----`) i deseu. Una clau privada es rebutja: el servidor no ha de poder llegir mai les còpies que fa. No s'inicia cap còpia fins que hi ha aquesta clau.
3. **On es guarden les còpies**: **En aquest servidor** (per defecte) o **A Drive**.
4. **Rotació de les còpies**: vegeu més avall.

![Configuració de les còpies](../../assets/admin/admin-backups-settings.png)

### Guardar-les a Drive

1. Trieu **A Drive**: apareix l'ajust **Carpeta de còpies de seguretat a Drive** (cal tenir activada la integració de Google Workspace). Ompliu-lo (una carpeta d'una unitat compartida amb accés restringit, amb el compte de servei de la integració de Google Workspace com a **Gestor de contingut**; vegeu [Carpeta de còpies de seguretat a Drive](backup-drive.md)).
2. Deseu. L'EMS **prova primer la carpeta**: puja un fitxer minúscul, el troba i l'envia a la paperera. Si Drive no l'accepta, es mostra el motiu i no canvia res. La prova es repeteix també cada dia mentre es fa servir Drive: si Drive deixa d'acceptar fitxers (una credencial caducada, una carpeta moguda), els administradors ho saben pel resum diari.

Canviar el lloc **mou totes les còpies existents** al lloc nou en segon pla: del servidor a Drive es pugen i després s'esborren del disc; de Drive al servidor es baixen (l'EMS comprova abans que hi ha espai) i després van a la paperera de Drive. El lloc només canvia quan totes s'han mogut; si una falla, el motiu es mostra a Configuració i tot queda on era. Si canvieu la carpeta de Drive, es prova de nou en desar.

Si Drive no respon quan es fa una còpia, la còpia **espera al servidor** (la llista mostra *Esperant Drive*) i es puja més tard, cada hora. No es perd res. Després de diversos intents fallits, o si les còpies que esperen ocupen massa espai, els administradors ho saben pel resum diari.

---

## Fer una còpia

Navegueu a: **Configuració → Còpies de seguretat**

1. Premeu **Nou**.
2. Trieu el **format**:
   - **Zip: base de dades i fitxers**: tot, per restaurar una còpia completa de l'EMS. És la més pesada.
   - **pg_dump: només la base de dades**: més lleugera i ràpida; no té documents ni fotos.
3. Premeu **Inicia la còpia** (desar el formulari fa el mateix): la còpia s'inicia a l'instant, no hi ha esborrany.

La còpia s'executa en segon pla i pot trigar uns quants minuts: podeu sortir de la pàgina i tornar-hi. L'estat passa d'**En procés** a **Fet**, o **Ha fallat** amb el motiu escrit al formulari. Feu-la fora de l'horari de classe si podeu: carrega el servidor.

---

## La llista

En obrir **Configuració → Còpies de seguretat** la llista s'actualitza amb Drive (quan és allà on es guarden). Cada línia mostra la data, l'origen (**Ajustos**, **Desplegament** o **Trobada a Drive**, per a un fitxer que algú ha posat a la carpeta), la versió de l'EMS, qui l'ha demanada, el format, la mida i on es guarda.

![Llista de còpies](../../assets/admin/admin-backups-list.png)

- **Descarregar**: obriu la còpia i premeu **Accions → Descarregar**. Si la còpia està xifrada, el fitxer acaba en `.gpg`: qui tingui la clau privada l'obre amb `gpg --decrypt <fitxer>.gpg > <fitxer>`. Es pot descarregar tantes vegades com calgui mentre existeixi.
- **Esborrar**: seleccioneu-la a la llista i esborreu-la. Se suprimeix del servidor, o va a la paperera de Drive (recuperable durant 30 dies).

---

## Rotació

Perquè les còpies no s'acumulin, a **Rotació de les còpies** trieu:

- **Conserva-ho tot**: no se suprimeix res.
- **Per antiguitat**: se suprimeixen les còpies més velles que els dies indicats.
- **Per espai ocupat**: quan les còpies juntes ocupen més dels megabytes indicats, se suprimeixen les més antigues.

En tots dos casos **les últimes N còpies no se suprimeixen mai** (3 per defecte), de manera que un límit massa baix no pot deixar el centre sense còpia. La rotació s'executa un cop al dia.

---

## Restaurar una còpia quan l'EMS no està disponible

Si es perd el servidor i no hi ha interfície web, una còpia es restaura des de la línia d'ordres amb `scripts/restore_backup.sh` (a la carpeta de l'EMS de qualsevol màquina instal·lada amb `install.sh`). Us calen:

- el **fitxer de la còpia**: descarregueu-lo de la carpeta de Drive amb el navegador (no cal l'EMS), o copieu-lo de `ems_backups` a la carpeta de dades d'Odoo si es guarda al servidor;
- la **clau privada** de les còpies, importada al clauer de gpg de l'usuari que executa l'script (`gpg --import private.asc`).

```
scripts/restore_backup.sh ems_v18.0.0.59.0_2026-12-22_09-00-00.zip.gpg --db ems_restored
```

Per defecte la còpia es restaura en una base de dades **nova** anomenada `ems_restored`, aïllada del servei d'Odoo: la podeu consultar amb `sudo -u postgres psql -d ems_restored` sense que s'executi cap tasca ni cap correu. Per posar-la en producció, atureu el servei i executeu l'script amb `--db ems --replace`; després executeu `./upgrade.sh` per deixar la base de dades al dia amb el codi instal·lat i engegueu el servei.

**Guardeu a part el fitxer `odoo.conf` del servidor, en un lloc segur** (almenys el valor de `secret`): una còpia no el conté, i sense ell no es poden desxifrar les contrasenyes d'integracions guardades a la base de dades.

---

## Bo de saber

- Si una còpia no s'inicia, el missatge diu què falta: la clau de xifratge (o triar no xifrar), massa poc espai de disc lliure (se'n demana el doble de la mida de la base de dades) o un trasllat de còpies en curs.
- Una còpia en curs no es pot esborrar.
- La pàgina web antiga per gestionar bases de dades està desactivada per a tothom: aquesta pantalla la substitueix.

---

[← Tornar a l'índex](index.md)
