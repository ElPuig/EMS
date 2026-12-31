[Català](student-contacts.md) | [Castellano](../../es/secretary/student-contacts.md) | [English](../../en/secretary/student-contacts.md)

---

# Gestió de contactes d'alumnat i família

Aquesta guia explica com gestionar els contactes de tipus **alumne, família, aspirant i proveïdor**: com canvia el tipus de contacte a mesura que avança pel centre, com vincular un familiar a un alumne i com registrar bonificacions i exempcions.

---

## Contingut

1. [Tipus de contacte](#tipus-de-contacte)
2. [La fitxa de l'alumne](#la-fitxa-de-lalumne)
3. [Afegir un contacte familiar a un alumne](#afegir-un-contacte-familiar-a-un-alumne)
4. [Contactes familiars sense nom](#contactes-familiars-sense-nom)
5. [Matricular un alumne en assignatures](#matricular-un-alumne-en-assignatures)
6. [Bonificacions i exempcions](#bonificacions-i-exempcions)
7. [Filtres aplicats en obrir la llista d'alumnat](#filtres-aplicats-en-obrir-la-llista-dalumnat)
8. [Columnes que es mostren a la vista de llista d'alumnat](#columnes-que-es-mostren-a-la-vista-de-llista-dalumnat)
9. [Camps que només veuen admin/secretaria/cap d'estudis/tutors](#camps-que-només-veuen-adminsecretariacap-destudistutors)

---

## Tipus de contacte

Cada persona o entitat a EMS és un contacte amb un **tipus**: Alumne, Família, Aspirant, Extitulat, Baixa o Proveïdor. El tipus d'un contacte canvia automàticament a mesura que avança pel seu recorregut habitual — un aspirant esdevé alumne un cop admès, un alumne esdevé extitulat (si ha graduat) o baixa (si no ho ha fet) en marxar, i tots dos poden tornar a ser alumne en una nova matrícula. Afegir un contacte nou sota un alumne o proveïdor existent (des de la pestanya "Contactes i adreces") li assigna automàticament el tipus Família o Proveïdor — no cal triar-lo mai manualment allà.

**Identificador d'estudiant (IDALU).** Ompliu el camp **Identificador d'estudiant** (a la part superior de la fitxa, columna **Identificació**) quan creeu un alumne: EMS no desa un alumne nou sense aquest camp. Cada IDALU pertany a un sol contacte de tot el centre, arxivats inclosos — si n'escriviu un que ja està en ús, EMS us indica quin contacte el té (per exemple, un antic alumne que torna): obriu aquesta fitxa en lloc de crear-ne una de nova. Un cop un alumne té Identificador d'estudiant, es pot corregir, però ja no es pot tornar a deixar buit.

Una fitxa d'alumne que ja existia sense Identificador d'estudiant continua funcionant amb normalitat — edició, canvi de curs, baixa, graduació — no cal que l'ompliu a mà només perquè hi falta; EMS el desarà la propera vegada que en tingueu un de disponible per a aquest alumne.

> **Des de la versió 18.0.0.25.0:** l'Identificador d'estudiant és obligatori per als alumnes nous i únic per a tots els contactes.

**Número d'expedient.** El camp **Número d'expedient** (columna **Identificació**, sota l'Identificador d'estudiant) recull el número correlatiu que el centre assigna a cada alumne nou. És un nombre enter i cada número pertany a un sol contacte de tot el centre, arxivats inclosos: si n'escriviu un que ja està en ús, EMS us indica quin contacte el té. Només el poden canviar la secretaria, la prefectura d'estudis i l'administració. Per omplir-lo de molts alumnes alhora, feu servir [Actualitzar dades de l'alumnat des d'un CSV](student-update-csv.md). A la llista d'alumnat, el filtre **Sense número d'expedient** mostra els alumnes que encara no en tenen; per trobar un alumne pel seu número, escriviu-lo a la barra de cerca.

**DNI/NIE anterior.** El camp **DNI/NIE anterior** (columna **Identificació**, sota el DNI/NIE) conserva el document d'identitat que tenia l'alumne abans de l'actual, normalment el NIE d'un alumne que després ha obtingut el DNI. EMS l'omple sol la primera vegada que substituïu un NIE per un DNI al camp **Document d'identitat (DNI/NIE)**, arribi com arribi el canvi (a la fitxa, en aprovar un document DNI/NIE, des de les dades de contacte de la família o amb una importació d'Esfera). Un cop té un valor, no hi ha res automàtic: podeu canviar tots dos camps lliurement i, si els canvieu alhora, EMS desa exactament el que hi heu escrit. Només el poden canviar la secretaria, la prefectura d'estudis i l'administració; el tutor de l'alumne el veu només de lectura. L'alumne també es troba per aquest número a la barra de cerca, i un certificat fet amb el document anterior s'accepta com a seu.

> Com marcar una graduació o tramitar una baixa, i tot el que passa amb les dades d'un alumne quan ho feu, es documenta a [Marcar una graduació i tramitar una baixa](graduation-withdrawal.md).

## La fitxa de l'alumne

La part superior de la fitxa recull les dades de l'alumne sense haver de canviar de pestanya:

- **Nom** i **Cognoms**, amb el **Correu personal** i el **Correu corporatiu** a sota. Un nom escrit tot en majúscules o tot en minúscules es desa amb les inicials en majúscula ("ASHLEY BUENO" passa a "Ashley Bueno"); si barreja majúscules i minúscules, es desa tal com s'ha escrit.
- Tres columnes: **Contacte** (adreça, telèfons i idioma), **Identificació** (DNI/NIE, DNI/NIE anterior, passaport, identificador d'estudiant, número d'expedient, identificació mèdica, NUSS i matrícula del vehicle) i **Dades personals** (data de naixement, si és major d'edat, país de naixement, ciutadania, beneficis i necessitats específiques de suport educatiu).
- **Autoritzacions**: el resum Sí/No dels drets d'imatge, les excursions escolars, les dades de salut, compartir amb la família i sortir del centre.

![Part superior de la fitxa d'un alumne: noms, correus, les columnes Contacte, Identificació i Dades personals, i el resum d'autoritzacions](../../assets/secretary/fitxa-alumne-01-capcalera.png)

La **data de naixement** és obligatòria per donar d'alta un alumne/a nou: sense aquesta data, EMS el tracta com a menor d'edat. Un alumne/a que no la té mostra un avís a la part superior de la fitxa fins que s'omple, i el filtre **Sense data de naixement** de la llista d'alumnes els mostra tots.

A sota hi ha les pestanyes: **Horari** (la que s'obre per defecte), **Estudis** (grup, matrícula per assignatures i històric acadèmic), **Contactes i adreces** (familiars), **Secretaria** (llista d'autoritzacions, bonificacions i exempcions, documentació i comptes bancaris) i les notes: vegeu [Notes públiques i notes privades de l'alumne](../teachers/student-notes.md).

## Afegir un contacte familiar a un alumne

Obre la fitxa de l'alumne i, a la pestanya **Contactes i adreces**, fes clic a **Afegir contacte**:

![Pestanya Contactes i adreces amb el botó Afegir contacte i els familiars, cadascun amb la seva paperera](../../assets/tutors/contactes-familia-01-pestanya.png)

- Tria la **relació** (Pare, Mare, Tutor legal, Germà/na…).
- Pots triar un contacte **ja existent** a EMS, o omplir les dades d'un de **nou** — un contacte nou necessita com a mínim un nom o cognom, un document d'identificació (DNI/NIE o passaport) i una via de contacte (telèfon, mòbil o correu).
- Desa. La nova relació apareix immediatament a la llista de contactes de l'alumne, amb l'adreça de l'alumne preomplerta (editable si el familiar viu en un altre lloc).

![Finestra Nou contacte d'alumne/a, triant la relació](../../assets/tutors/contactes-familia-02-afegir.png)

La mateixa relació també apareix a la fitxa del familiar, indicant amb quin(s) alumne(s) està relacionat.

> **Des de la 18.0.0.26.0:** qualsevol adreça de correu que s'introdueixi en un contacte (personal o de l'alumne/corporativa) ha de tenir un format vàlid (`nom@domini`) — EMS no deixa desar un valor que no ho sigui, com ara un número de telèfon escrit per error al camp equivocat.

El **correu personal** d'un alumne, aspirant o familiar no pot ser una adreça del domini del centre (per exemple, `@elpuig.xeill.net`): aquest és el compte corporatiu, que EMS crea i gestiona tot sol (es mostra com a **Correu corporatiu**). EMS no el deixa desar i demana una adreça personal.

Si el correu principal d'un alumne és el mateix que el d'un familiar (freqüent quan el centre rep una sola adreça per a tota la família), la fitxa de l'alumne mostra un avís groc a la part superior. No bloqueja res: l'usuari del portal amb aquest correu és de la família, i l'alumne hi entra amb el compte del centre. Vegeu [Quan l'alumne i la família comparteixen el correu](../tutors/acces-portal.md#quan-lalumne-i-la-família-comparteixen-el-correu).

**Per treure un familiar**, clica la icona de la paperera de la seva fila i confirma amb **Ok**. El familiar deixa d'estar vinculat a l'alumne. Si no queda relacionat amb cap altre alumne i no té usuari (accés al portal), també s'esborra el seu contacte; si no, es conserva.

## Contactes familiars sense nom

Quan d'un familiar només s'ha escrit una paraula, EMS la desa com a **Cognoms** i deixa el **Nom** buit. Sovint aquesta paraula és el nom, però EMS no ho pot saber: cal revisar-ho a mà.

1. Aneu a **Comunitat Educativa > Famílies**, obriu el desplegable de la barra de cerca i trieu el filtre **Només cognoms**. La llista mostra tots els familiars actius amb el camp **Nom** buit. La columna **Nom** de la llista mostra el nom complet, que en aquests contactes són només els cognoms.
2. Obriu un contacte. **Nom** i **Cognoms** són a la part superior de la fitxa.
3. Escriviu cada part al seu camp i deseu. Si la paraula era el nom, passeu-la a **Nom** i escriviu els cognoms a **Cognoms** (o deixeu-lo buit si encara no els sabeu). EMS desa cada part al camp on l'heu escrita.

Quan un contacte ja té nom, deixa de sortir en aquesta llista.

![Llista de famílies amb el filtre Només cognoms aplicat: tres contactes amb una sola paraula com a nom complet](../../assets/secretary/families-01-nomes-cognoms.png)

El filtre només el veuen la secretaria, la prefectura d'estudis, la direcció i l'administració, que són qui pot corregir qualsevol contacte familiar.

## Matricular un alumne en assignatures

El grup principal d'un alumne (pestanya **Estudis**) no el matricula per si sol en cap assignatura — és un pas independent, just a sota, a la mateixa pestanya: afegeix una línia per assignatura, triant l'assignatura i el grup en què es fa (normalment el grup principal de l'alumne, però un altre de diferent si cursa l'assignatura en un altre grup, per exemple un grup de reforç). Un cop afegida una assignatura aquí, l'alumne comença a aparèixer als fulls d'assistència i a les sessions d'avaluació d'aquesta assignatura. Una assignatura ja afegida no es pot tornar a triar — desapareix automàticament de la llista de selecció.

La llista de selecció només ofereix assignatures de l'estudi de l'alumne (a un alumne de DAM mai no se li ofereix una assignatura de GA). En triar una assignatura, el grup s'emplena sol amb el curs en què l'ofereix la plantilla de matrícula de l'estudi: una assignatura de 1r afegida a un alumne de 2n va al grup equivalent de 1r (la mateixa lletra, o el primer grup d'aquell curs), i qualsevol altra assignatura es queda al grup principal de l'alumne. Després pots canviar el grup a mà; si abans de triar l'assignatura havies escollit un grup de reforç, es manté.

Eliminar una línia d'assignatura queda bloquejat un cop l'alumne ja té notes registrades per a aquesta assignatura, per evitar perdre feina avaluada sense voler — desmatricula abans que s'introdueixi cap nota si cal corregir un error.

**Només Secretaria i Administració poden afegir, treure o canviar les matrícules** (l'assignatura o el grup). Per indicar a quines sessions assisteix l'alumne (repartir una assignatura entre grups, o marcar-la com a no presencial), feu servir l'horari personalitzat, que també poden fer el tutor/a i els càrrecs per sobre: vegeu [Horari personalitzat d'un alumne](../tutors/custom-schedule.md).

> **Nota:** des de la versió 18.0.0.33.0, el cap d'estudis i el tutorat ja no poden afegir ni treure matrícules.

**Canviar el grup principal d'un alumne també mou les seves matrícules per assignatura.** Si canvies el camp **Grup principal** (pestanya Estudis), qualsevol matrícula que estigués al grup antic passa automàticament al grup nou — una assignatura ja matriculada a través d'un grup diferent (per exemple, un grup de reforç) es manté igual. Això es rebutja, pel mateix motiu que a dalt, si alguna assignatura del grup antic ja té notes registrades. El tutor/a del grup (i els càrrecs per sobre) també ho pot fer per als seus alumnes, però només a un grup equivalent: mateix estudi, curs i torn — vegeu [Canviar el grup d'un alumne](../tutors/change-student-group.md).

**Canviar l'estudi d'un alumne actualitza les seves matrícules per assignatura a partir de la plantilla de matrícula del nou estudi.** Canvia el camp **Estudis** en si (no només el Grup principal) i, en desar, EMS tria automàticament el primer grup del nou estudi (per ordre alfabètic) com a nou Grup principal i regenera les línies de matrícula per assignatura a partir de la plantilla de matrícula configurada per a aquest estudi i curs — les mateixes assignatures que oferiria una proposta de matrícula per a aquest estudi/curs. Si el nou estudi encara no té cap grup, no es matricula res automàticament fins que no se'n creï un; afegeix llavors les línies d'assignatura a mà. Les matrícules antigues que no formin part de la nova plantilla s'eliminen, excepte les que ja tinguin notes registrades — aquestes es mantenen tal com estan i queden anotades al registre de missatges (chatter) de l'alumne perquè les revisis a mà. Si l'alumne ja tenia Grup principal i canvies **Estudis** i **Grup principal** alhora en el mateix desament, les seves matrícules antigues es mouen al grup nou en comptes de regenerar-se a partir de la plantilla — vegeu "Canviar el grup principal d'un alumne" just a sobre.

**La mateixa col·locació automàtica també passa en col·locar un alumne per primer cop** — tant si és en crear la fitxa d'un alumne nou, com en omplir el camp **Estudis** d'un alumne o sol·licitant existent que mai havia tingut Grup principal. Posa **Estudis** (deixant el Grup principal buit) i, en desar, EMS tria automàticament el Grup principal i genera les matrícules per assignatura a partir de la plantilla d'aquell estudi — sense cap pas addicional. **També pots omplir tu mateix el Grup principal en el mateix desament** (la manera habitual d'emplenar la pestanya Estudis en ordre) — com que no hi ha cap grup anterior del qual moure matrícules, EMS igualment genera les matrícules per assignatura a partir de la plantilla, fent servir el Grup principal que has triat.

## Bonificacions i exempcions

Els **beneficis** de quota d'un alumne (bonificacions, que descompten part de la quota de matrícula, i exempcions, que l'eximeixen totalment) es registren a la pestanya **Secretaria** de la fitxa de l'alumne:

- Afegeix una línia per benefici, triant-ne el **tipus** (família nombrosa, família monoparental, beca del ministeri, discapacitat, altres) i adjuntant-hi el **document justificatiu**.
- La **data de renovació/revisió** es preomple automàticament (9 mesos per a una beca, 2 anys per a la resta) però es pot ajustar.
- El distintiu de **Beneficis** de l'alumne (visible a la fitxa) reflecteix el benefici de prioritat més alta registrat: una exempció sempre té preferència sobre una bonificació.

Les bonificacions i exempcions són dades econòmiques de la família: només les veuen administració, secretaria, la prefectura d'estudis, orientació, convivència i el tutor/a de l'alumne (amb els càrrecs per sobre seu). La resta del professorat no veu aquesta secció, només el distintiu **Beneficis** de la part superior de la fitxa.

![Pestanya Secretaria amb dos beneficis registrats, la seva categoria, document i data de renovació](../../assets/secretary/contactes-01-bonificacions.png)

Que un benefici canviï realment la quota de matrícula depèn de l'estat de la matrícula corresponent: un benefici registrat **abans** que la matrícula es confirmi s'hi aplica immediatament; un de registrat **després de confirmar-la** no en modifica retroactivament l'import — cal tornar a aplicar-lo explícitament (des de la matrícula). Consulta el manual de la matrícula per a aquesta acció.

## Filtres aplicats en obrir la llista d'alumnat

La barra de cerca s'obre amb dos filtres ja aplicats: **Alumnat**, que amaga l'alumnat antic, i **El meu alumnat**, que limita la llista als grups de qui hi ha connectat. Com que secretaria i administració no estan assignades a cap grup, **El meu alumnat** no t'amaga res — amb el filtre posat la llista mostra tot l'alumnat igualment. Treu qualsevol dels dos filtres fent clic a la seva **×**.

Per trobar un alumne, escriu a la barra de cerca el seu nom, l'identificador d'estudiant (IDALU), el DNI/NIE (l'actual o l'anterior) o el número d'expedient i prem Retorn.

## Columnes que es mostren a la vista de llista d'alumnat

Canviar la pantalla d'Alumnat de vista Kanban a vista de Llista mostra, per defecte, la majoria de camps ja utilitzats a l'exportació oficial de dades d'alumnat del centre (document d'identitat/DNI-NIE, número d'expedient, data de naixement, si l'alumne és major d'edat, número de la seguretat social, nacionalitat, adreça i codi postal), més els cinc distintius d'autorització (drets d'imatge, sortides escolars, dades de salut, compartir amb la família, sortir del centre). Qualsevol columna es pot amagar — fes clic a la icona de la dreta de les capçaleres de columna i desmarca les que no necessitis; l'elecció es recorda per a la pròxima vegada.

## Camps que només veuen admin/secretaria/cap d'estudis/tutors

Les dades personals (adreça i telèfons de l'alumne, documents, data de naixement, informació mèdica, necessitats específiques de suport educatiu) queden ocultes per a qualsevol persona que no sigui admin, secretaria, cap d'estudis/cap d'estudis adjunt/a/Direcció, ni el tutor propi de l'alumne. La resta del professorat veu, només de lectura, els dos correus, l'identificador d'estudiant, el número d'expedient, si és major d'edat, el distintiu de beneficis i el resum d'autoritzacions; per trucar a casa té els telèfons dels familiars a la pestanya **Contactes i adreces**. Cap d'estudis/cap d'estudis adjunt/a/Direcció tenen el mateix accés complet que secretaria aquí, per a **qualsevol** alumne de tot el centre, no només els seus propis tutoritzats. Un tutor també pot editar la fitxa d'un alumne que tutoritza i la dels seus familiars, però veu un conjunt de camps editables més reduït que secretaria/admin/cap d'estudis. També pot afegir i treure els contactes familiars dels alumnes que tutoritza. Orientació veu i edita les necessitats específiques de suport educatiu de qualsevol alumne.

---

[← Tornar a l'índex de Secretaria](index.md)
