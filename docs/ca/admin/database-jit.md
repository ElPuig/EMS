[Català](database-jit.md) | [Castellano](../../es/admin/database-jit.md) | [English](../../en/admin/database-jit.md)

---

# Velocitat de la base de dades: l'opció JIT

PostgreSQL, la base de dades que fa servir l'EMS, té una funció anomenada **JIT** que prepara les consultes més pesades abans d'executar-les. Amb les dades de diversos cursos fa que l'EMS vagi més lent en comptes de més ràpid: l'Historial d'assistència d'un professor pot trigar mig segon en comptes d'unes centèsimes. Per això l'EMS la desactiva **tot sol**, i només a la seva base de dades: els altres programes del mateix servidor no ho noten.

**Rol necessari:** accés a la línia d'ordres del servidor. A l'EMS no s'hi ha de fer res.

---

## Quan es fa

Cada vegada que s'engega, l'EMS comprova l'opció i desactiva JIT si ningú no ha triat res. Això inclou una instal·lació nova, una actualització i una còpia de seguretat restaurada.

---

## Com es comprova

Al servidor (`ems` és el nom de la base de dades):

```
sudo -u odoo psql -d ems -c "SHOW jit"
```

La resposta ha de ser `off`.

Si és `on`, busca "JIT could not be turned off" al registre d'Odoo: l'usuari de la base de dades no té permís per canviar-la. El missatge inclou l'ordre exacta que cal executar com a administrador de PostgreSQL (`sudo -u postgres psql`). Després, reinicia Odoo.

---

## Com es desfà

Per tornar a activar JIT i que l'EMS **ho respecti**:

```
sudo -u odoo psql -d ems -c "ALTER DATABASE ems SET jit = on"
```

Per tornar a l'opció de l'EMS:

```
sudo -u odoo psql -d ems -c "ALTER DATABASE ems RESET jit"
```

Reinicia Odoo després de qualsevol de les dues: l'opció només arriba a les connexions noves. Després de `RESET`, l'EMS torna a desactivar JIT quan s'engega; per tant, `RESET` no serveix per deixar-la activada.

Aquesta opció no forma part de les còpies de seguretat: si havies tornat a activar JIT, fes-ho una altra vegada després de restaurar-ne una.

---

[← Tornar a l'índex d'Administrador](index.md)
