[Català](custom-schedule.md) | [Castellano](../../es/tutors/custom-schedule.md) | [English](../../en/tutors/custom-schedule.md)

---

# Horari personalitzat d'un alumne

De vegades un alumne no fa totes les sessions d'una assignatura amb el seu grup: repeteix part del mòdul, treballa i se li encavalca alguna hora, o el recupera amb un altre grup (fins i tot d'un altre estudi del mateix nivell). L'**horari personalitzat** permet indicar exactament a quines sessions assisteix, assignatura per assignatura. Les llistes de passar llista, l'horari de l'alumne i els informes d'assistència en fan cas automàticament.

**Rol necessari:** Tutor (també els caps per sobre del tutor, Secretaria i Administració)

La matrícula en si (quines assignatures cursa i en quin grup se l'avalua) només la poden canviar Secretaria i Administració. Personalitzar l'horari no la toca: l'alumne continua matriculat i avaluat al seu grup.

---

## Activar l'horari personalitzat

1. Obre la fitxa de l'alumne i ves a la pestanya **Estudis**.
2. Marca **Horari personalitzat**. Al costat de cada assignatura apareixen uns botons i, a sota, la secció **Horari personalitzat**.

![Pestanya Estudis amb l'horari personalitzat: Programació repartida entre DAM1A i DAM1B, Bases de dades no presencial i Entorns de desenvolupament seguint el grup](../../assets/tutors/horari-personalitzat-01-franges.png)

## Els botons de cada assignatura

Passa el ratolí per sobre d'un botó per llegir què fa. Els botons que surten indiquen com està l'assignatura: amb ⚙ segueix el grup, amb ↺ i 👤✕ té les sessions personalitzades, i només amb ↺ és no presencial.

| Botó | Què fa |
|------|--------|
| ↺ **Torna a seguir el grup** | L'alumne torna a anar a totes les sessions del seu grup; s'esborren les franges de l'assignatura. Demana confirmació. |
| ⚙ **Personalitza les sessions d'aquesta assignatura** | Copia les sessions que l'alumne fa ara amb el seu grup com a franges editables. No canvia res fins que les modifiques. |
| 👤✕ **No presencial** | L'alumne continua matriculat i avaluat, però no assisteix a cap sessió d'aquesta assignatura; si tenia franges, s'esborren. Demana confirmació. |

## Repartir una assignatura entre dos grups

1. Prem ⚙ a l'assignatura. A la secció **Horari personalitzat** apareixen les seves sessions.
2. Esborra (paperera) les sessions a què l'alumne no anirà amb el seu grup.
3. Prem **Afegir una línia**, tria l'**Assignatura**, el **Grup** on farà aquella hora i la **Sessió**. Només s'ofereixen grups del mateix nivell (o de reforç) que imparteixen l'assignatura, i només sessions reals d'aquell grup. Perquè l'assignatura surti a la llista, primer s'ha d'haver personalitzat (pas 1).
4. Desa.

L'alumne apareix a partir d'ara a la llista de passar llista de les sessions triades, i només d'aquestes, i la seva [pestanya Horari](../admin/student-schedule.md) mostra el mateix.

> **Atenció:** una assignatura que es queda sense cap franja torna a seguir el grup. Si l'alumne no ha d'anar a cap sessió, fes servir 👤✕ **No presencial**.

## Quan una sessió deixa d'existir

Si un docent canvia el seu horari i una sessió triada passa a una altra hora, la franja deixa de valer: l'alumne no entra a la sessió nova i a dalt de la fitxa apareix un avís.

![Avís a la fitxa de l'alumne: una sessió de l'horari personalitzat ja no consta a l'horari](../../assets/tutors/horari-personalitzat-02-avis.png)

A la secció **Horari personalitzat**, la franja té l'estat **No s'imparteix**, sense sessió ni espai. Esborra-la i afegeix la sessió correcta. Un canvi només d'aula no afecta la franja.

![Franja amb l'estat No s'imparteix: la sessió de DAM1B del dimecres ja no s'imparteix a aquella hora](../../assets/tutors/horari-personalitzat-03-franja-no-impartida.png)

## Tornar-ho tot com estava

El botó **Totes les assignatures segueixen el seu grup** treu totes les personalitzacions de l'alumne (franges i no presencial) i desmarca **Horari personalitzat**, una casella que no es pot desmarcar a mà mentre hi hagi alguna assignatura personalitzada o no presencial. Demana confirmació.

## Llistes de passar llista

Les llistes d'alumnes de cada sessió setmanal ja no es poden editar a mà: surten sempre de les matrícules i d'aquest horari personalitzat. Per a un canvi puntual d'un sol dia (un alumne que aquell dia no fa l'examen), segueix fent-ho en passar llista.

---

[← Tornar als manuals de Tutors](index.md)
