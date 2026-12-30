[Català](curriculum-subjects.md) | [Castellano](../../es/admin/curriculum-subjects.md) | [English](../../en/admin/curriculum-subjects.md)

---

# Assignatures

Les assignatures són les **unitats de curs** individuals que componen un estudi (p. ex., Programació, Bases de dades). Cada assignatura pot pertànyer a diversos estudis, té els seus propis resultats d'aprenentatge i continguts, i és facturable automàticament a través de les matrícules — el sistema crea i manté sincronitzat el producte subjacent utilitzat per a la facturació, sense cap pas manual.

**Rol necessari:** Administrador

---

## Accés

Navega a: **Comunitat Educativa → Configuració → Currículum → Assignatures**

---

## Consultar totes les assignatures

En obrir el menú es mostra una llista de totes les assignatures ordenada per codi. Cada fila mostra el codi, l'acrònim, el nom i els estudis als quals pertany.

---

## Crear una assignatura

1. Fes clic a **Nou**.
2. Omple els camps obligatoris:
   - **Codi** *(obligatori)*: Codi oficial. Només cal que sigui únic entre les assignatures que comparteixen almenys un estudi — el mateix codi es pot reutilitzar en una assignatura que pertanyi a un estudi totalment diferent (per exemple, un mateix codi oficial que significa coses diferents, amb resultats d'aprenentatge i hores diferents, en dos cicles no relacionats). Desar falla amb "codi duplicat!" si el codi ja l'utilitza una altra assignatura que comparteix un estudi amb aquesta (o que encara no té cap estudi assignat).
   - **Acrònim** *(obligatori)*: Codi curt que s'utilitza a tot el sistema.
   - **Nom** *(obligatori)*: Nom descriptiu complet.
3. Opcionalment, omple:
   - **Hores internes** / **Hores externes** (p. ex., hores de pràctiques) — les **Hores totals** es calculen automàticament.
   - **Crèdits ECTS**.
   - **Tutoria**: marca si aquesta assignatura és una hora de tutoria.
   - **L'analitza el departament**: el departament que [n'analitza els resultats](../department_chiefs/evaluation-results.md) a tots els estudis. Omple'l només a les assignatures transversals (idiomes, itinerari personal per a l'ocupabilitat); si és buit, ho fa el departament que gestiona cada estudi.
4. A la pestanya **Estudis**, vincula els estudis als quals pertany aquesta assignatura.
5. Usa les pestanyes **Resultat d'aprenentatge** i **Contingut** per construir el desglossament curricular de l'assignatura.
6. Opcionalment, afegeix notes lliures a la pestanya **Notes**.
7. Fes clic a **Desa** (o usa les engrunes de navegació per anar a una altra pàgina — Odoo desa automàticament).

![Fitxa d'una assignatura, amb els resultats d'aprenentatge a la pestanya Resultat d'aprenentatge](../../assets/admin/admin-subject-outcomes.png)

### Afegir resultats d'aprenentatge

Els resultats d'aprenentatge només existeixen dins d'una assignatura — no hi ha un menú separat de "Resultats".

1. Obre una assignatura i ves a la pestanya **Resultat d'aprenentatge**.
2. Fes clic a **Afegeix una línia** i omple el codi, l'acrònim i el nom directament a la fila.
   - **Codi**: ha de començar amb el codi de la mateixa assignatura (p. ex., assignatura `CFGS_ICB0`, resultat `CFGS_ICB0_RA1`) — Odoo rebutja el desament si no és així.
3. Fes clic a la icona de llapis (**Modificar**) d'una fila per obrir el formulari propi del resultat, on també pots gestionar els seus **Criteris d'avaluació** i afegir notes.
4. Desa el formulari de l'assignatura per persistir els canvis fets a la fila.

### Afegir criteris d'avaluació

Els criteris d'avaluació només existeixen dins d'un resultat d'aprenentatge — un nivell més profund que els resultats.

1. Obre una assignatura, ves a **Resultat d'aprenentatge** i obre el formulari propi d'un resultat (icona de llapis).
2. Al popup del resultat, ves a la pestanya **Criteris d'avaluació** i fes clic a **Afegeix una línia**.
   - **Codi**: ha de començar amb el codi del resultat, la mateixa regla que resultats-dins-d'assignatures.
3. Fes clic a la icona de llapis d'una fila de criteri per obrir el seu propi formulari i afegir notes.
4. Desa el popup del resultat i després el formulari de l'assignatura.

### Afegir continguts

Els continguts viuen a la pestanya **Contingut**, separada de Resultat d'aprenentatge, i es poden imbricar (un contingut pot tenir subelements "Composició").

1. Obre una assignatura i ves a la pestanya **Contingut**. Fes clic a **Afegeix una línia** per crear un contingut de nivell superior (codi, acrònim, nom).
2. Per afegir un subelement sota un contingut existent: fes clic a la seva icona de llapis (**Modificar**) per obrir el seu propi formulari, ves a la pestanya **Composició**, i fes clic a **Afegeix una línia** allà.
   - **Codi**: el codi d'un sub-element ha de començar amb el codi del seu pare directe — els continguts de nivell superior no estan obligats a començar amb el codi de l'assignatura.
3. Desa el formulari de l'assignatura (i qualsevol popup obert) per persistir els canvis.

> En desar es crea automàticament un producte de facturació en segon pla perquè l'assignatura es pugui incloure en matrícules. No cal que creïs ni gestionis aquest producte manualment — es manté sincronitzat cada vegada que reanomenes l'assignatura o en canvies el codi.

> **Assignatures i actualitzacions.** Les assignatures del currículum oficial venen amb l'aplicació, i cada actualització en restableix les dades i els estudis als quals pertanyen. Les assignatures pròpies del centre (per exemple, les optatives) es creen i s'editen aquí: les actualitzacions no les modifiquen, ni tampoc els estudis als quals les assigneu.

---

## Editar una assignatura

1. Obre l'assignatura des de la llista.
2. Fes clic sobre qualsevol camp per editar-lo en línia, o fes clic a **Modificar** si cal.
3. Fes els canvis necessaris.
4. Fes clic a **Desa**.

---

## Arxivar o eliminar una assignatura

Una assignatura que ja no s'imparteix s'arxiva, no s'elimina: eliminar-la també eliminaria les seves matrícules i assignacions docents.

1. Obre l'assignatura (o selecciona-la a la llista).
2. Fes clic al menú **Acció** (⚙) i selecciona **Arxiva**.

Una assignatura arxivada ja no apareix a les llistes ni als desplegables, però tot el que ja la fa servir la continua mostrant. Per tornar-la a veure, obre les opcions de cerca (▾ a la dreta del quadre de cerca) i tria el filtre **Arxivat**; obre-la i fes servir **Acció** (⚙) → **Desarxiva** per recuperar-la.

Només pots **Suprimir** una assignatura que encara no faci servir res (per exemple, una de creada per error). Si alguna cosa la fa servir, l'EMS no ho permet i t'indica què la fa servir.

Els resultats d'aprenentatge, els continguts i els criteris d'avaluació no s'arxiven per separat: només tenen sentit dins de la seva assignatura. Corregeix una errada directament al formulari de l'assignatura; quan canviï el currículum, arxiva l'estudi antic i les seves assignatures i crea'n de noves. Només es poden eliminar mentre no els faci servir res.

---

[← Tornar a l'índex d'Administrador](index.md)
