[Català](records.md) | [Castellano](../../es/quality/records.md) | [English](../../en/quality/records.md)

---

# Registres: riscos, no conformitats i millores

**Qualitat → Registres** recull els registres del sistema de qualitat: **riscos**, **no conformitats**,
**oportunitats de millora**, **observacions** i **planificació de canvis**. Tots comparteixen el mateix
formulari: d'un tipus a un altre només canvia com es valora.

La coordinació de qualitat, la comissió de qualitat, la direcció i l'administrador els veuen i gestionen
tots.

---

## Tauler de control

És la primera pantalla que s'obre en fer clic a **Qualitat** (també a **Qualitat → Registres → Tauler de control**).
Mostra d'un cop d'ull com estan els registres:

- **A dalt**, els registres oberts, els que falten per analitzar, els que estan en revisió, els de valoració alta i
  els que estan fora de termini.
- **Una targeta per tipus** (risc, no conformitat, oportunitat de millora, observació i planificació de canvis), amb
  els registres oberts repartits per estat, els tancats i els de valoració alta que continuen oberts.
- **Registres oberts per procés**, amb quants n'hi ha de cada tipus.

Feu clic a qualsevol xifra per veure aquells registres en targetes; si n'hi ha de més d'un tipus, surten en una columna per tipus. Feu clic a una targeta
per obrir el registre, o a la icona de llista de dalt a la dreta per veure'ls en llista. En tornar enrere, el tauler conserva els filtres.

Els tres filtres de dalt a la dreta s'apliquen a tot el tauler:

- **Els meus processos**: activat en obrir-lo, mostra només els processos dels quals respon el vostre càrrec.
  Desactiveu-lo per veure'ls tots.
- **Origen**: on es van detectar els registres.
- **Valoració**: alta, mitjana, baixa o sense valorar.

![Tauler de control dels registres de qualitat](../../assets/quality/registres-04-panell.png)

Per ordenar les targetes, trieu un criteri a **Ordena per**, a dalt a la dreta: data d'entrada, tipus, valoració, estat o codi.
Si estan en columnes, s'ordenen dins de cada columna.

![Registres en targetes, amb una columna per tipus](../../assets/quality/registres-05-targetes.png)

## La llista de registres

**Qualitat → Registres → Tots els registres** s'obre amb els filtres **Els meus processos** i **Oberta** aplicats, i els registres agrupats per **tipus** i, dins de cada
tipus, per **procés**, amb el nombre de registres de cadascun. Feu clic a un procés per veure'n els registres:

- **Els meus processos**: els registres dels processos dels quals respon el vostre càrrec. A la coordinació de
  qualitat, a més, li surten els que encara no tenen procés, com ara les propostes noves del professorat.
- **Oberta**: els que no estan tancats.

Per veure els registres de tots els processos, traieu el filtre **Els meus processos** amb la creu. El càrrec
que respon de cada procés es posa a la [fitxa del procés](document-registry.md). Altres filtres útils:

- Per tipus: **Riscos**, **No conformitats**, **Oportunitats de millora**, **Observacions**,
  **Planificació de canvis**.
- **Per analitzar**: els registres encara en estat *Nou*, com ara les propostes que envia el professorat
  (vegeu [Les meves propostes](../teachers/quality-proposals.md)).
- **Fora de termini**: els registres oberts amb alguna acció que ha passat la seva data límit. A la llista porten
  l'etiqueta vermella *Fora de termini*. Només compten les dates: un termini escrit amb paraules no en té.
- Per estat (**Per analitzar**, **Analitzats**, **En procés**, **En revisió**, **Tancats**) i per valoració.
- **Curs actual**, i agrupar per tipus, procés, estat, valoració o curs.

![Llista de registres agrupada per tipus i procés](../../assets/quality/registres-01-llistat.png)

## Crear un registre

1. **Nou**.
2. Trieu el **tipus**. Un cop desat el registre ja no es pot canviar: si calia un altre tipus, obriu un
   registre nou i, si prové del primer, indiqueu-ho a **Deriva de**.
3. Ompliu la **data d'entrada**, el **procés** al qual fa referència, l'**origen** (on s'ha detectat: una
   auditoria, una queixa, una enquesta...) i **què s'ha detectat**.
4. Si ja el podeu valorar, trieu l'impacte i la resta de factors del seu tipus (vegeu *Valoració*, més avall).
5. Si deriva d'un altre registre (per exemple, una planificació de canvis que neix d'una observació),
   trieu-lo a **Deriva de**, al bloc **Registres relacionats**.
6. Deseu. El **codi** s'assigna automàticament: `NC-<curs>-<número>` per a les no conformitats,
   `RISC-<curs>-<número>` per als riscos i `OM-<curs>-<número>` per a les oportunitats de millora, les
   observacions i la planificació de canvis.

La fitxa ho mostra tot en una sola pàgina. A dalt, què s'ha detectat i, a sota, dues línies: les dades amb la
valoració, i d'on surt (l'origen i els documents). Després venen l'anàlisi, les accions, la valoració de
l'eficàcia, l'evolució i els registres relacionats.

![Fitxa d'un registre: què s'ha detectat, la valoració, l'anàlisi, les accions i l'evolució](../../assets/quality/registres-02-formulari.png)

## Valoració

| Tipus | Què ompliu | Total | Baixa / Mitjana / Alta |
|---|---|---|---|
| Risc | Impacte sobre el sistema i probabilitat, de l'1 al 5 | Impacte × probabilitat | fins a 8 / fins a 15 / més |
| Oportunitat de millora, observació, planificació de canvis | Impacte sobre el sistema i avaluació de l'oportunitat, de l'1 al 10 | Impacte × oportunitat | menys de 30 / menys de 70 / la resta |
| No conformitat | Impacte sobre el sistema, de l'1 al 10 | L'impacte | menys de 5 / menys de 8 / la resta |

Cada valor es tria d'un desplegable. Deixeu-lo en blanc mentre no estigui valorat.

## Què cal omplir a cada fase

L'EMS demana les dades a mesura que el registre avança. Si en falta alguna, no el desa i us diu quina:

| Per... | Cal |
|---|---|
| Obrir-lo | El tipus, la data d'entrada, el curs, què s'ha detectat, el procés i l'origen |
| Afegir-hi l'acció | A més, la valoració completa, la data de la proposta i qui respon de cada acció. En una no conformitat, també l'anàlisi de la causa arrel |
| Afegir-hi evolució | A més, l'acció (les dues, en una no conformitat), quan estarà finalitzada i com es mesurarà l'eficàcia |

Les propostes del professorat arriben sense procés ni origen: els posa qui les analitza.

Un registre importat sense alguna d'aquestes dades es pot corregir igualment. L'EMS demana el que hi falta quan s'hi
afegeix una acció o una entrada d'evolució.

**Per descartar una proposta**, afegiu-hi una entrada d'evolució amb l'estat *Tancada* que n'expliqui el motiu. És
l'únic cas en què un registre es tanca sense cap acció.

## Anàlisi i accions

1. En una no conformitat, escriviu l'**Anàlisi de la causa arrel**: per què ha passat.
2. Al bloc **Accions**, indiqueu la **data de la proposta**: quan es va proposar el pla.
3. Afegiu l'acció amb el seu botó: què s'ha de fer, qui en respon i la data límit. Cada registre té una sola acció, del
   tipus que li correspon; una no conformitat en té dues, la **reparadora** i la **correctiva**.
4. Si cal un altre pla d'actuació, obriu un registre nou i indiqueu aquest a **Deriva de**, al bloc **Registres relacionats**.

Poden respondre d'una acció un **càrrec responsable**, un o més **grups de treball responsables** (com ara
l'*Equip directiu*: tots els seus membres, també qui s'hi incorpori més endavant) i **persones
responsables**, en qualsevol combinació. Cadascun rep la tasca de dur-la a terme al seu
[resum diari](../teachers/daily-summary.md) mentre el registre està obert.

Al bloc **Valoració de l'eficàcia**, escriviu quan es considerarà acabat i com se'n mesurarà
l'eficàcia.

## L'estat surt de l'evolució

L'estat d'un registre no es tria d'un desplegable:

| Situació | Estat |
|---|---|
| Encara sense accions | Nou (pendent) |
| Amb accions, sense cap entrada d'evolució | Analitzat (planificació) |
| Amb evolució | L'estat de la darrera entrada |

Per fer-lo avançar, afegiu una entrada al final del bloc **Evolució**: la data, l'estat en què deixa el
registre (es tria d'un desplegable) i què ha passat. L'entrada queda signada amb el vostre nom, que no es pot canviar.
Les entrades es llegeixen de la més antiga, a dalt, a la més nova, a baix. Les seves accions prenen l'estat del registre: quan es tanca el registre, les
tasques de les persones responsables es marquen com a fetes.

La data no pot ser posterior a avui ni anterior a la de l'última entrada que ja hi ha; dues entrades poden
tenir la mateixa data. Si corregiu la data d'una entrada, ha de quedar entre l'anterior i la següent.

Les persones responsables de les seves accions també poden llegir el registre i afegir-hi entrades
d'evolució, des de la mateixa acció amb **Accions → Afegeix seguiment** (a **Qualitat → Accions i acords**, o
des de la seva tasca).

## Documents i enllaços

A la segona línia de dades, al costat de l'**origen**:

- **Documents i enllaços**: enganxeu-hi un enllaç, o un títol amb el seu enllaç.
- Els **documents controlats** i les **actes** de l'EMS amb què té relació.
- En una no conformitat, els **indicadors que la provoquen**.

## Importar registres

Per portar a l'EMS registres d'un altre lloc (per exemple, els registres portats fins ara en fulls de
càlcul), amb les seves accions i la seva evolució:

1. A **Qualitat → Registres → Tots els registres**, feu clic a **Importar registres**.
2. **Descarregueu la plantilla** i ompliu-la. Té una pestanya amb instruccions, una per als registres, una
   per a les seves accions i una per a la seva evolució, enllaçades per la referència del registre. El
   tipus, el procés, l'origen, el tipus d'acció, el càrrec responsable i l'estat es trien de llistes
   desplegables, que porten el que té l'EMS en aquell moment.
3. Pugeu la plantilla omplerta a **Plantilla omplerta** i feu clic a **Comprovar**. L'EMS mostra quants
   registres, accions i entrades d'evolució crearà i, si n'hi ha, tots els errors amb la seva pestanya i
   fila. Encara no s'escriu res.
4. Si hi ha errors, corregiu-los al full de càlcul, feu clic a **Pujar un altre fitxer** i torneu-lo a
   comprovar.
5. Si hi ha avisos, reviseu les dates que indiquen: una data d'entrada o de proposta massa antiga o posterior a
   avui, o un registre tancat amb una entrada d'evolució posterior que el deixa obert. Els avisos no
   impedeixen importar. En canvi, una data així a l'evolució és un error, perquè canviaria l'estat del
   registre.
6. Sense errors, feu clic a **Importa** i confirmeu.

![Importar registres: el resum després de comprovar la plantilla](../../assets/quality/registres-03-importacio.png)

En importar:

- Cada registre conserva els textos, les dates, les persones responsables i l'evolució tal com són a la
  plantilla. El curs surt de la data d'entrada.
- Les persones responsables de les accions encara obertes reben la seva tasca, però ningú no rep cap avís.
- Un registre la referència del qual ja s'havia importat es deixa com està, de manera que el mateix fitxer
  es pot tornar a pujar després d'afegir-hi files.

## Orígens

**Qualitat → Orígens** és la llista dels llocs on es pot detectar un registre. La coordinació de qualitat
en pot afegir de nous o arxivar els que ja no es fan servir.
