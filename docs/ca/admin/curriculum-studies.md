[Català](curriculum-studies.md) | [Castellano](../../es/admin/curriculum-studies.md) | [English](../../en/admin/curriculum-studies.md)

---

# Estudis

Els estudis representen els **programes d'estudi concrets** que ofereix el centre (p. ex., DAM, DAW, ASIX). Cada estudi pertany a un nivell i agrupa les assignatures que el componen, juntament amb els seus documents curriculars oficials.

**Rol necessari:** Administrador

---

## Accés

Navega a: **Comunitat Educativa → Configuració → Currículum → Estudis**

---

## Consultar tots els estudis

En obrir el menú es mostra una llista de tots els estudis ordenada per codi. Cada fila mostra el codi, l'acrònim i el nom.

---

## Crear un estudi

1. Fes clic a **Nou**.
2. Omple els camps obligatoris:
   - **Acrònim** *(obligatori)*: Codi curt que s'utilitza a tot el sistema (p. ex., `DAM`, `DAW`).
   - **Nom** *(obligatori)*: Nom descriptiu complet.
   - **Nivell** *(recomanat)*: El nivell educatiu al qual pertany aquest estudi.
   - **Codi** *(obligatori)*: Codi oficial, ha de ser únic (p. ex., `CFGS_ICB0`).
   - **Data de publicació** *(obligatori)*: Data de publicació del currículum.
   - **Obsolet**: Deixa'l sense marcar per a un estudi actiu; marca'l per retirar un estudi sense eliminar-lo.
   - **Gestionat pel departament**: el departament responsable dels alumnes d'aquests estudis. El seu cap de departament i el seu cap de seminari, i els qui tenen per sobre, poden organitzar les absències de les classes dels grups d'aquests estudis (guàrdies, arranjaments, entrades més tard i sortides abans d'hora), sigui quin sigui el departament del docent absent, a més de la cadena de comandament del docent; consulta [Horari de guàrdies](../department_chiefs/absences.md#organitzar-una-absencia). Si el deixes en blanc, només ho pot fer aquesta cadena: el cap de departament del docent i el seu cap d'estudis o adjunt. El cap de departament i el cap de seminari del mateix departament, i el cap d'estudis o adjunt de la seva àrea, veuen tot l'alumnat d'aquests estudis als informes d'assistència; uns estudis gestionats per tota una àrea (per exemple, ESO o Batxillerat) poden indicar el departament de la mateixa àrea. Si el deixes en blanc, l'assistència del seu alumnat només hi arriba pel tutor/a de cada alumne i els qui té per sobre. L'àrea d'aquest departament és també la dels grups d'aquests estudis a l'[Horari de guàrdies](../teachers/guard-duty-schedule.md#filtrar-per-area): els agrupa sota la seva àrea i el filtre d'àrea els mostra; un grup d'uns estudis sense departament surt a "Altres grups".
3. A la pestanya **Assignatures**, afegeix les assignatures que componen aquest estudi.
4. A la pestanya **Fitxers adjunts**, clica el botó **Fitxers adjunts** i tria els documents de referència curricular (publicacions oficials, documents d'orientació, etc.); cadascun es diu com el seu fitxer. Els pot obrir tothom qui pot veure l'estudi: el professorat, la secretaria i l'administració acadèmica. Amb la icona de l'ull previsualitzes un fitxer sense sortir de l'EMS (PDF, imatges i fitxers de text); amb la icona de descàrrega el descarregues; amb la paperera l'esborres quan desis l'estudi.
5. Opcionalment, afegeix notes lliures a la pestanya **Notes**.
6. Fes clic a **Desa** (o usa les engrunes de navegació per anar a una altra pàgina — Odoo desa automàticament).

![Fitxa d'un estudi, amb la pestanya Assignatures](../../assets/admin/admin-study-form.png)

---

## Editar un estudi

1. Obre l'estudi des de la llista.
2. Fes clic sobre qualsevol camp per editar-lo en línia, o fes clic a **Modificar** si és necessari.
3. Fes els canvis necessaris.
4. Fes clic a **Desa**.

---

## Enllaç públic als horaris de l'estudi

Cada estudi amb grups actius té un enllaç públic a un sol PDF amb l'horari setmanal de tots, un
darrere l'altre per curs i grup (p. ex. SMX1A, SMX1B... i després SMX2A, SMX2B...). Qualsevol
persona el pot obrir sense iniciar sessió a EMS, de manera que el web del centre pot enllaçar un
PDF per estudi.

1. Obre **Comunitat Educativa → Configuració → Currículum → Estudis → [un estudi]**.
2. Al camp **Enllaç públic de l'horari** (p. ex. `.../ems/schedule/study/smx.pdf`), fes clic a
   l'enllaç per obrir el PDF en una pestanya nova, o fes clic al botó de la dreta per copiar-lo.

El PDF inclou sempre els grups actius de l'estudi en cada moment, cadascun amb l'horari tal com
surt al seu propi enllaç públic (vegeu [L'horari setmanal d'un grup](group-schedule.md#enllaç-públic-al-pdf-de-lhorari)),
de manera que no cal substituir l'enllaç quan els grups canvien d'un curs a l'altre. L'enllaç es
construeix a partir de l'acrònim de l'estudi: si l'acrònim canvia, l'enllaç també canvia.

---

## Retirar un estudi

Hi ha dues maneres, per a dues situacions diferents:

- **Obsolet**: el currículum ja no és vigent, però encara hi ha alumnes que l'acaben. L'estudi continua visible i es pot fer servir. Obre l'estudi, marca **Obsolet** i fes clic a **Desa**.
- **Arxivar**: l'estudi ja no es fa servir gens (per exemple, un currículum nou l'ha substituït i ja ningú no cursa l'antic). Desapareix de les llistes i dels desplegables, i les seves matrícules, grups i qualificacions el conserven.

---

## Arxivar o eliminar un estudi

1. Obre l'estudi (o selecciona'l a la llista).
2. Fes clic al menú **Acció** (⚙) i selecciona **Arxiva**.

Un estudi arxivat ja no apareix a les llistes ni als desplegables, però tot el que ja el fa servir el continua mostrant. Per tornar-lo a veure, obre les opcions de cerca (▾ a la dreta del quadre de cerca) i tria el filtre **Arxivat**; obre'l i fes servir **Acció** (⚙) → **Desarxiva** per recuperar-lo.

Només pots **Suprimir** un estudi que encara no faci servir res (per exemple, un de creat per error). Si alguna cosa el fa servir, l'EMS no ho permet i t'indica què el fa servir.

---

[← Tornar a l'índex d'Administrador](index.md)
