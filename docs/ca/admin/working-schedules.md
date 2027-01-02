[Català](working-schedules.md) | [Castellano](../../es/admin/working-schedules.md) | [English](../../en/admin/working-schedules.md)

---

# Horaris dels docents i marcs horaris

Gestiona l'horari setmanal de cada docent des de la seva pròpia fitxa d'empleat, i configura les plantilles d'horari ("marcs horaris") amb què comencen els docents nous.

**Rol necessari:** Cap de departament o superior (cap de departament, cap d'estudis, director, administrador) pot editar horaris i utilitzar l'assistent d'importació; la resta de rols només poden veure el seu propi horari, en mode lectura, però tothom pot exportar un horari a PDF. Qui només té els rols de Qualitat, Configuració o Erasmus+, o no té cap rol d'EMS, no té la pestanya **Horari**. Un administrador de Configuració sense cap altre rol veu els docents sense els seus rols, tutories ni matèries.

---

## Conceptes

- **Marc horari**: una plantilla setmanal reutilitzable (franges, patis, reunions de coordinació) per a un nivell d'estudis — per exemple, un marc per a l'ESO, un altre per a BTX, un altre compartit pels cicles formatius. Els marcs mai porten assignatures reals assignades.
- **Horari d'un docent**: el seu propi calendari personal, creat a partir d'un marc i després emplenat amb les seves assignatures/grups reals. Mai el comparteix amb un altre docent.
- **Marc horari predeterminat**: el marc que s'utilitza automàticament per començar l'horari de qualsevol docent nou.
- **Grup de reforç**: un grup d'alumnes que barreja estudiants de diferents grups habituals (i fins i tot de diferents estudis) per a una classe de reforç concreta — no té ni tutor, ni delegat, ni sotsdelegat, però apareix a l'horari d'un docent com qualsevol altre grup. Vegeu "Grups de reforç" més avall.

---

## Accés

- Marcs horaris: **Configuració → Horaris → Marcs horaris**
- Ajust del marc predeterminat: **Configuració → Empleats → "Marc horari predeterminat"**
- L'horari d'un docent: **Empleats → [obrir el docent] → pestanya Horari**
- Importació d'horaris des d'un fitxer: **Configuració → Professorat → Horaris de treball** → menú ⚙️ (engranatge) → **Importar dades del planificador (XML)**
- Tipus de reducció lectiva: **Configuració → Horaris → Tipus de reducció lectiva**
- Assignar una reducció a un docent: **Empleats → [obrir el docent] → pestanya Recursos Humans**

---

## Configurar un marc horari

1. Ves a **Configuració → Horaris → Marcs horaris** i crea'n un de nou (o obre'n un existent).
2. Estableix el seu **Nom** i, si és específic d'un nivell d'estudis, el seu **Nivell**.
3. Afegeix les seves franges setmanals a les línies d'assistència de sota: dia, hora d'inici/fi i, opcionalment, un nom. Fes servir hores exactes — les franges no cal que estiguin alineades a l'hora en punt (p. ex. `10:25–11:25`).
4. Per als patis i les reunions de coordinació, fes servir el camp **no lectiva** d'aquesta línia (p. ex. "Pati", "Reunió de coordinació") en lloc de deixar-la en blanc — són compromisos reals que heretarà qualsevol docent que segueixi aquest marc.

> Un marc és només una plantilla: mai té assignatures ni grups assignats a les seves pròpies franges.

---

## codocència

Si dos docents imparteixen realment la mateixa classe junts (mateixa assignatura, mateix grup, mateixa aula, mateixa hora), EMS ho tracta com una **única** classe compartida en lloc de dues d'independents: tots dos docents apareixen com a titulars d'aquesta franja, i només hi ha **una** sessió d'assistència per a ella — qualsevol dels dos la pot marcar, i tots dos veuen el mateix resultat.

Això es detecta automàticament, tant si l'horari s'ha construït a mà com si s'ha importat:
- **Edició manual d'un horari**: si assignes un docent a una franja que coincideix exactament (mateixa assignatura, grup, aula, dia i hora) amb una franja ja assignada a un altre docent, EMS les fusiona en una franja compartida en lloc de mostrar un error de conflicte d'aula. Si més endavant es retira un docent d'aquesta franja mentre el seu co-docent la manté, la franja compartida simplement torna a ser només d'aquell co-docent.
- **Importació d'horaris**: si un fitxer del planificador assigna exactament la mateixa classe a dos docents, importar-lo produeix una única franja compartida, igual que si l'haguéssiu configurat a mà.

Una franja compartida no es veu diferent per la resta: simplement apareix, de manera idèntica, a la pestanya **Horari** de cadascun dels seus titulars.

---

## Establir el marc horari predeterminat

1. Ves a **Configuració → Empleats**.
2. A **Marc horari predeterminat**, tria el marc amb què hauria de començar qualsevol docent *nou*.
3. Desa.

Aquest camp és obligatori — el mòdul ja porta un marc predeterminat genèric perquè mai quedi buit, però és recomanable apuntar-lo al marc que correspongui al nivell més habitual del teu centre.

---

## Gestionar els tipus d'hora no lectiva

La llista de motius no lectius (Pati, Guàrdia, Reunió de coordinació...) que es mostra allà on una franja no és una assignatura és configurable, així que pots afegir-ne un de nou tu mateix si el planificador extern del teu centre comença a enviar un codi que l'EMS encara no coneix — sense necessitat de cap desenvolupador.

1. Ves a **Configuració → Horaris → Tipus d'hora no lectiva**.
2. Fes clic a **Nou**, estableix un **Codi** curt (ha de coincidir exactament amb el que utilitza el planificador extern per a aquesta activitat) i un **Nom** (el que veuran els docents i els informes).
3. Opcionalment, marca'l com **És un pati** (es descarta completament del resum d'hores setmanals, igual que el pati) o **Sempre és un compromís d'horari fix** (sempre es compta a la columna "Altres hores en horari fix", com una guàrdia).
   Si és una guàrdia, marca **És una guàrdia** (apareix al quadrant de guàrdies) i, si qui la fa pot anar a cobrir classes i altres guàrdies, també **Guàrdia ordinària**. Deixa-la desmarcada en una guàrdia que és un lloc fix, com la de WC o la de pati: qui la fa no s'envia a cobrir res, i quan falta, la seva guàrdia és la que s'ha de cobrir.
   Marca **Suma les seves franges** per a franges curtes que no han de comptar una hora sencera cadascuna, com la guàrdia de pati: les franges de la setmana se sumen i després s'arrodoneix a hores senceres (tres guàrdies de pati de 25 minuts compten 2 hores, no 3).
   Tria'n el **Codi a la declaració horària**: la fila del quadre resum de la [declaració horària oficial](#imprimir-la-declaració-horària-oficial) on se sumen les seves hores (deixa-ho buit per a una cosa que no es declara, com el pati).
4. Desa. El nou tipus queda disponible immediatament al desplegable "no lectiva" en editar un horari, i es reconeix la propera vegada que importis un fitxer del planificador que faci servir el seu codi.

---

## Gestionar els tipus de reducció lectiva

Una reducció d'hores lectives és un dret (p. ex. una reducció per edat) que afegeix hores extra al total d'hores lectives setmanals d'un docent — a diferència d'un tipus no lectiu, mai es programa com un bloc real a la graella de l'horari.

1. Ves a **Configuració → Horaris → Tipus de reducció lectiva**.
2. Fes clic a **Nou**, estableix un **Codi**, un **Nom** i el nombre d'**Hores de reducció** que atorga.
3. Desa.

Per concedir una reducció a un docent:

1. Obre la fitxa d'empleat del docent i ves a la pestanya **Recursos Humans**.
2. A **Reduccions d'hores lectives**, afegeix un o diversos tipus — un docent pot tenir-ne diversos alhora.
3. Desa. La reducció apareix com una fila extra (amb les seves pròpies hores) a la columna "Hores lectives setmanals" de la pestanya **Horari** d'aquest docent, sumada a les seves hores lectives reals (vegeu "Veure l'horari d'un docent" més avall).

---

## L'horari d'un docent nou

En crear un empleat nou de tipus **Professor**, l'EMS automàticament:
- li crea un calendari de treball personal (mai compartit amb ningú més),
- l'apunta al marc horari predeterminat del centre.

Encara no cal assignar res — obre la seva pestanya **Horari** i fes servir **Modificar** per començar a omplir assignatures, seguint la secció "Editar l'horari d'un docent" més avall. Si més endavant li canvies el nom, el calendari canvia de nom automàticament; si l'elimines, el seu calendari personal s'elimina automàticament també.

> **Sortida automàtica un dia sense hores previstes.** Si un docent fitxa l'entrada un dia en què el seu horari no li preveu cap hora (l'horari encara no té cap franja, per exemple un docent nou o l'horari d'un curs nou que encara no s'ha omplert; un dia que no li toca venir; o una absència de dia sencer), la sortida automàtica tanca el fitxatge al final d'aquell dia segons el marc horari de l'horari, i hi deixa una nota amb el nom del marc. Així una sortida oblidada no fa que la següent entrada es registri com a sortida. Assegura't que l'horari de cada docent apunti al marc que correspon a la seva jornada real (per exemple, el marc d'ESO per a un docent només de matins): amb un marc que arriba fins al vespre, la sortida es posaria a aquella hora.

---

## Veure l'horari d'un docent

1. Obre la fitxa de l'empleat del docent.
2. Ves a la pestanya **Horari**.

Cada bloc mostra la seva hora exacta d'inici i fi, l'assignatura/grup o el motiu no lectiu, i l'aula (segons l'aula per defecte del grup). Les franges encara sense assignar simplement no mostren cap bloc — l'estructura del marc (patis, reunions) ja indica que s'hi espera alguna cosa.

Si una assignatura té un **tema** establert (vegeu "Editar l'horari d'un docent" més avall), l'etiqueta del bloc el mostra just després de l'assignatura (p. ex. "MP 3161 - Castellà") — així es distingeixen els diferents docents d'una assignatura que en realitat es reparteix en diversos temes diferents, cadascun impartit per separat (p. ex. un mòdul repartit per idioma).

Sota la graella, una petita taula resum mostra el total d'hores setmanals del docent en dues columnes:
- **Hores lectives setmanals**: una fila per nivell d'estudis (p. ex. CFGS, CFGM, ESO), una fila per cada grup de reforç impartit (aquests no pertanyen a un únic nivell), més qualsevol activitat no lectiva que no aparegui a l'altra columna, més una fila per cada tipus de reducció lectiva assignat al docent (vegeu "Gestionar els tipus de reducció lectiva" més amunt) — se suma a les hores lectives reals.
- **Altres hores en horari fix**: guàrdies (qualsevol dia) i reunions de coordinació específicament els dimecres.

El pati mai es compta a cap de les dues columnes. Una franja que només s'encavalca parcialment amb una hora igualment compta com una hora completa. Cada columna mostra el seu propi total, seguit del total general (24 hores per a un docent a temps complet sense cap reducció assignada). Aquest resum sempre reflecteix l'horari desat, per la qual cosa desapareix mentre l'estàs editant i torna a aparèixer (actualitzat) un cop el desis.

Un bloc de pati que el docent encara no ha configurat explícitament pot igualment aparèixer, omplert automàticament a partir dels marcs horaris del(s) nivell(s) que aquest docent realment imparteix — és només una ajuda visual, no es desa res de debò fins que s'afegeix com a targeta real en mode Edició (vegeu més avall).

Dos blocs que comparteixen exactament la mateixa hora (vegeu "Canvi d'assignatura a mig curs" més avall) es mostren un al costat de l'altre en lloc que un amagui l'altre.

---

## Consultar l'assignació d'assignatures

**Comunitat Educativa → Configuració → Professorat → Assignació d'assignatures** mostra, en una sola llista, quina assignatura imparteix cada docent a cada grup. EMS la calcula a partir dels horaris: en desar o importar un horari, hi afegeix les assignacions noves i en treu les que ja no hi són.

![Llista d'assignació d'assignatures, sense cap botó per crear ni editar](../../assets/admin/working-schedules-subject-assignation.png)

Per això la llista és només de consulta, també per al cap d'estudis, el cap d'estudis adjunt i la direcció. Per canviar una assignació, edita l'horari del docent (vegeu l'apartat següent). Només l'administrador la pot modificar a mà, per a una emergència: el canvi es perd la pròxima vegada que es desa l'horari d'aquell docent.

---

## Editar l'horari d'un docent

La graella setmanal es divideix en 5 columnes de dia (dilluns–divendres); dins de cada dia, **targetes** independents — una per franja real o encara sense assignar — contenen tot el que fa referència a aquell bloc: un interval de dates opcional, la seva pròpia hora d'inici/fi, una assignatura/grup o un motiu no lectiu, i una aula.

1. Obre la pestanya **Horari** del docent i fes clic a **Modificar**.
2. Cada columna de dia comença preomplerta amb les franges pròpies del marc (incloent-hi els seus patis/reunions) com a targetes en blanc — tria una **assignatura** per a una, o un motiu **no lectiu**, al seu propi desplegable. Per afegir un o diversos **grups**, comença a escriure el nom d'un grup al camp de grup i tria'l dels suggeriments — cada grup triat es mostra com una etiqueta pròpia i eliminable, de manera que en pots afegir diversos a la mateixa targeta (fes clic a la **×** d'una etiqueta per eliminar-la). Així es configura una sessió on el mateix docent imparteix una classe idèntica a dos (o més) grups alhora, a la mateixa aula (p. ex. una assignatura optativa que combina dos grups oficials), en lloc que un grup sobreescrigui silenciosament l'altre.
3. Si l'assignatura en realitat es reparteix en diversos temes diferents, cadascun impartit per separat (p. ex. un mòdul repartit per idioma) — vegeu "Veure l'horari d'un docent" més amunt — escriu el **tema** al camp de text propi de la targeta, just sota les etiquetes de grup. És opcional i de text lliure: escriu-lo exactament igual cada vegada que es repeteixi el mateix tema (p. ex. sempre "Castellà"), perquè es reconegui correctament com el mateix tema allà on aparegui. Per a l'assistència, cada tema és una assignatura pròpia: té el seu propi pas de llista, i els informes d'assistència el mostren a part com «Assignatura - Tema» (per exemple, l'Educació física d'un mòdul de CFGB). Si canvies el tema d'una franja, comença un pas de llista nou; l'assistència ja passada conserva el tema anterior.
4. Per canviar l'hora d'una targeta: edita directament el seu camp d'inici o de fi (moure l'inici manté la durada de la targeta).
5. Per establir una aula diferent de la per defecte del grup: tria'n una al desplegable propi d'**Aula** de la targeta — deixa-ho en blanc per continuar fent servir la del grup.
6. Per eliminar una targeta: fes servir la seva pròpia icona de paperera.
7. Per afegir una targeta que el marc no tenia (p. ex. un docent que combina l'horari de dos nivells, o el mateix dia/hora amb dues assignatures diferents en punts diferents de l'any — vegeu "Canvi d'assignatura a mig curs" més avall): fes clic a **+ Afegeix** al final d'aquella columna de dia, estableix la seva hora, i omple-la.
8. Fes clic a **Desa** per aplicar els canvis, o a **Cancel·la** per descartar-ho tot i deixar l'horari intacte.

   ![Dues targetes el mateix dia de la setmana, cadascuna amb el seu propi interval de dates, hora, assignatura, grup i aula](../../assets/admin/working-schedules-edit-cards.png)

Les targetes d'un mateix dia sempre es mostren ordenades per hora d'inici i després per hora de fi — dues targetes exactament a la mateixa hora s'ordenen per la seva pròpia data d'inici.

**Nivell i tipus d'atenció d'una targeta de tutoria:** una targeta el tipus no lectiu de la qual té el codi de declaració *Tutoria* o *Nivell o tutoria* (per defecte, *Tutoria* i *Atenció a l'alumnat*) mostra també un desplegable **Nivell**: tria el nivell de l'alumnat a qui es dediquen aquelles hores (ESO, Batxillerat...). Una targeta d'un tipus *Nivell o tutoria* mostra, a més, un desplegable de **tipus d'atenció**: **Suport** (l'opció per defecte) compta les hores a la fila pròpia d'aquest nivell de la [declaració horària](#imprimir-la-declaracio-horaria-oficial) (ESO, BAT, CFGM...), i **Tutoria** les compta a la fila de tutoria d'aquest nivell (T-ESO, T-BAT, T-FP...). Un docent que fa atenció a l'alumnat a dos nivells indica un nivell a cada targeta. Si deixes el nivell en blanc, ho decideix la declaració, tal com s'hi explica. Si tornes a importar l'horari, un bloc amb el mateix dia, hores i tipus conserva tots dos valors.

**Canviar l'aula d'una targeta (pas 5) quan la classe és de codocència:** si l'aula nova està lliure en aquell dia i hora, el canvi s'aplica immediatament per a tots els docents que comparteixen aquella classe — no cal fer res més. Si l'aula nova ja l'ocupa algú altre exactament a la mateixa hora, el canvi es queda pendent en comptes de fallar del tot: apareix un avís groc a la part superior de la fitxa del docent, sigui quina sigui la pestanya oberta ("S'ha demanat un canvi d'aula des de l'horari d'aquest docent, però N bloc(s) de classe no s'han pogut traslladar automàticament per una col·lisió d'aula"), amb un botó **Resoldre aules pendents**. Vegeu "Resoldre un Conflicte d'Aula Pendent" a [Grups](groups.md) per saber com resoldre-ho des d'allà — la mateixa pantalla també s'obre des de la fitxa d'un grup quan un canvi d'aula de tot el grup topa amb el mateix tipus de col·lisió.

> Si deixes sense assignar una targeta afegida a mà i desa, simplement es descarta — només es conserven les assignacions reals. Si tornes a obrir **Modificar** més endavant, les targetes pròpies del marc reapareixen com a forats per omplir, però una targeta manual descartada no.

No hi ha arrossegar i deixar anar entre targetes ni entre dies — per moure una targeta a un altre dia, elimina-la i afegeix-ne una de nova allà.

---

## Canvi d'assignatura a mig curs

La mateixa franja de dia/hora/aula pot contenir dues assignatures diferents al llarg de l'any — p. ex. un mòdul habitual s'imparteix fins al febrer, i després el projecte de final de curs ocupa exactament la mateixa franja durant la resta de l'any. Configura totes dues meitats al calendari des del principi, al setembre, en lloc d'haver de recordar editar l'horari el dia real del canvi.

1. Obre la pestanya **Horari** del docent i fes clic a **Modificar**.
2. Omple la primera targeta com de costum (assignatura, grup, hora).
3. Estableix els seus dos camps de data (inici, després fi) a la primera meitat de l'any (p. ex. setembre a febrer).
4. Fes clic a **+ Afegeix** al mateix dia per afegir una segona targeta, i dona-li exactament la mateixa hora d'inici/fi que la primera.
5. Omple la segona targeta amb l'altra assignatura/grup, i estableix els seus propis dos camps de data a la resta de l'any (p. ex. març a juliol).
6. Fes clic a **Desa**.

   ![Totes dues assignatures es mostren una al costat de l'altra a la graella setmanal (només lectura) de dilluns](../../assets/admin/working-schedules-midcourse-handoff.png)

Totes dues targetes apareixen llavors una al costat de l'altra a la graella setmanal (només lectura), en lloc que una amagui l'altra. Deixar en blanc els camps de data d'una targeta vol dir "vàlida tot el curs" — el comportament per defecte normal, sense canvis, per a una targeta que mai necessita cedir el pas a una altra.

**A quin curs pertany una classe.** Una classe sense dates pròpies s'imparteix del primer a l'últim dia de classe (el paràmetre **Dates del curs**) del curs actual, també quan l'afegeixes a mig curs: el docent en pot passar llista des d'aquell mateix dia. Al juliol i a l'agost, quan ja s'han acabat les classes, els horaris que introdueixes són per al curs que comença al setembre i, per tant, no es pot passar llista de les seves classes fins llavors.

---

## Importar horaris de treball des d'un fitxer

Si el teu centre ja exporta horaris des d'una eina externa de planificació (XML), fes servir l'importador general en lloc de construir els horaris a mà — cada fitxer ja pot descriure diversos docents a la vegada (aparellats per correu electrònic), i pots adjuntar més d'un fitxer en una mateixa execució. Ja no hi ha un importador per docent individual: un docent que s'incorpora a mig curs rep el seu horari mitjançant **Nou** a la seva pròpia pestanya **Horari** (vegeu "Començar l'horari d'un docent a partir d'un marc o d'un altre docent" més avall) o a mà, mai amb una pujada de fitxer per a un sol docent.

L'assistent et guia per diverses pantalles, cadascuna amb la seva pròpia explicació breu del que comprova i què fer-hi — els passos numerats de sota són una referència detallada, no l'únic lloc on trobar què està passant.

1. Ves a **Configuració → Professorat → Horaris de treball**.
2. Obre el menú ⚙️ (engranatge) de sobre la llista i tria **Importar dades del planificador (XML)**.
3. A la pantalla de **Benvinguda**, adjunta un o més fitxers XML i tria com aquesta importació ha de tractar l'horari existent de cada docent:
   - **Combinar amb l'horari existent de cada docent** (per defecte) — no es perd res del que ja tenia un docent, tret que aquests fitxers també ho descriguin. Fes-ho servir per a un docent compartit entre departaments els fitxers dels quals s'importen en moments diferents (per exemple, un docent de reforç, un fitxer per departament).
   - **Reemplaçar completament l'horari existent de cada docent** — aquests fitxers passen a ser l'horari complet d'aquell docent; qualsevol cosa que tingués i que no aparegui en aquests fitxers es descarta. Fes-ho servir quan un fitxer ha de ser la descripció completa i autoritativa de la setmana d'un docent.

   En qualsevol cas, si aquests fitxers descriuen exactament el mateix dia i hora que un docent ja tenia ocupats amb una altra cosa, sempre guanya el contingut nou. Pujar diversos fitxers junts en una mateixa execució (per exemple, un per departament) sempre els combina entre ells primer, sigui quina sigui l'opció triada — la tria només afecta el que passa amb l'horari d'una importació **anterior i separada**.

   Després fes clic a **Continua** — encara no s'escriu res en aquest punt, ni tampoc es comprova res del contingut dels fitxers.

   ![Pantalla de Benvinguda de l'assistent amb un fitxer del planificador adjuntat](../../assets/admin/working-schedules-import-01-welcome.png)
4. Si els fitxers esmenten algun nom de grup que EMS no ha pogut aparellar automàticament, una pantalla de **Resoldre grups** en llista cadascun: tria el grup real al desplegable de cada fila (o crea'n un al moment, igual que en qualsevol altre camp de grup) i fes clic a **Continua**. Si tots els grups s'han reconegut automàticament, veuràs un missatge de confirmació en lloc d'una llista. El botó **Continua** apareix atenuat fins que totes les files tenen un grup triat.

   ![Pantalla de Resoldre grups amb un nom de grup del fitxer sense resoldre](../../assets/admin/working-schedules-import-02-resolve-groups.png)

   Aquesta mateixa pantalla també comprova que tots els grups referenciats ja tinguin una aula assignada - un grup el nom del qual s'ha resolt correctament, però que no té aula pròpia apareix en una segona llista, just a sota de la primera. Tria una aula per a cadascun i fes clic a **Continua**; l'aula que triïs es desa al mateix grup, no només per a aquesta importació, així que no se't tornarà a demanar per a aquell grup. Si no en falta cap, no veuràs aquesta segona llista.

   ![Pantalla de Resoldre grups amb un grup ja resolt però encara sense aula assignada](../../assets/admin/working-schedules-import-02b-resolve-groups-classroom.png)
5. Si un fitxer indica una assignatura que en realitat no s'imparteix als estudis del grup (un codi d'assignatura equivocat, o un grup assignat a l'assignatura incorrecta), una pantalla de **Resoldre assignatures** en llista cada discrepància, deixant-te corregir **qualsevol dels dos costats** — el que realment estigués malament: el camp **Grup(s)** comença amb el grup (o grups) del fitxer, però es pot canviar (treu l'incorrecte, afegeix el correcte, igual que en qualsevol altre camp de grups amb etiquetes); el desplegable d'**Assignatura** comença amb l'assignatura del fitxer i només et deixa triar-ne una que realment s'imparteixi als estudis del grup (ja corregit, si l'has canviat). Sovint n'hi ha prou amb corregir el grup, si l'assignatura del fitxer ja era correcta des del principi. Si totes les assignatures coincidien correctament, veuràs un missatge de confirmació. El botó **Continua** apareix atenuat fins que totes les files tenen una combinació vàlida.

   ![Pantalla de Resoldre assignatures amb un desajust entre assignatura i grup](../../assets/admin/working-schedules-import-03-resolve-subjects.png)
6. Si els fitxers esmenten un correu de docent o un codi de lloc encara no cobert (`X1`, `X2`...) que EMS no ha pogut aparellar amb cap docent existent, una pantalla de **Resoldre professors** en llista cadascun, amb **Nou** marcat per defecte (assumint un docent genuïnament mai contractat) - deixa-ho marcat per crear un nou docent pendent d'identificació per a aquest cas al pas final d'Importar (vegeu "Docents encara no contractats" més avall); per a una fila amb correu, a més es conserva el correu del fitxer, precarregat com a **Correu de treball** editable a mà (**Assignar correu corporatiu manualment** marcat) en lloc de generar-se automàticament, ja que encara no s'ha confirmat. Si en realitat és un error/desajust d'un docent ja existent — o un codi/correu que reconeixes com la MATEIXA persona real ja llistada en una altra fila d'aquesta mateixa pantalla — desmarca **Nou** i tria el docent real al desplegable (desmarcar-lo és el que el desbloqueja); triar el mateix docent per a dues files diferents les aparella totes dues amb aquella mateixa persona, sense crear-ne cap duplicat. Si tots els correus/codis s'han reconegut, veuràs un missatge de confirmació. El botó **Continua** també apareix atenuat aquí fins que totes les files tenen un docent triat o **Nou** marcat.

   ![Pantalla de Resoldre professors amb la casella Nou abans del desplegable Professor/a](../../assets/admin/working-schedules-import-04-resolve-teachers.png)
7. Si dos docents diferents del mateix lot acaben programats a la mateixa aula i la mateixa hora — o si el mateix docent real (per exemple, dos identificadors que has resolt cap a la mateixa persona a la pantalla anterior) acaba amb una doble reserva a la mateixa hora en dues aules diferents — una pantalla de **Conflictes del fitxer** en llista cada parella, agrupada en una targeta per tipus de conflicte ("codocència", "Sessió conjunta" - el mateix docent i assignatura amb dos grups diferents alhora, per exemple dos grups petits units en una sola classe -, "Conflicte d'aula", "Mateix docent, aula diferent"), i dins de cada targeta, un bloc per cada combinació de docent+assignatura (independentment de quin grup/dia/hora concrets caigui cada parella), que agrupa totes les parelles que la comparteixen. Cada bloc té el seu propi desplegable a dalt ("— aplicar a tots —") — tria una resolució allà i s'aplica a totes les files de sota alhora (pots canviar qualsevol fila individual a mà després). Cada fila descriu totes dues entrades en conflicte, unides per **"vs."** — llegir d'esquerra a dreta és el que volen dir "Esquerra"/"Dreta" a les opcions de resolució de sota. Les opcions de resolució en si: **"Confirmar"** si realment comparteixen aquella classe (només s'ofereix per a files de "codocència" i "Sessió conjunta"); **"Reassignar aules"** per a un xoc real d'aula - tria l'aula real per a cada costat, ja que totes dues comencen amb la mateixa aula que provoca el conflicte; o **"Preval l'esquerra"/"Preval la dreta"** per mantenir simplement un costat (el d'abans/després del "vs." d'aquella fila) i descartar l'altre. Una fila de "Mateix docent, aula diferent" només ofereix "Preval l'esquerra"/"Preval la dreta" - reassignar una aula no soluciona res quan el problema real és que un docent hagi d'estar en dos llocs alhora. Si no hi ha res a resoldre, veuràs un missatge de confirmació. El botó **Continua** apareix atenuat fins que totes les files tenen una resolució real (per a "Reassignar aules", això vol dir que les dues aules han de ser realment diferents).

   ![Pantalla de Conflictes del fitxer agrupada en targetes, una per tipus de conflicte](../../assets/admin/working-schedules-import-05-file-conflicts.png)
8. Si alguna entrada del fitxer coincideix amb una aula+hora ja utilitzada activament per l'horari existent d'algú altre, una pantalla de **Conflictes amb horaris existents** en llista cadascuna del mateix mode agrupat en targetes - aquí cada fila indica els seus dos costats amb **"Nou: ..."** (l'entrada del fitxer) i **"Antic: ..."** (la sessió ja existent), units per una fletxa en lloc de "vs.", i les columnes d'aula són **Aula nova**/**Aula antiga**. Les opcions de resolució segueixen els mateixos noms: triar **"Preval el nou"** arxiva la sessió existent (alliberant l'espai per a la nova); triar **"Preval l'antic"** descarta la nova entrada en lloc d'això, deixant la sessió existent intacta; **"Reassignar aules"** funciona com a "Conflictes del fitxer" més amunt. La sessió existent només s'arxiva o canvia d'aula en fer clic a **Importa**: fins llavors, **Cancel·la** ho desfà tot. Si no hi ha res a resoldre, veuràs un missatge de confirmació.

   ![Pantalla de Conflictes amb horaris existents, amb una entrada del Fitxer en conflicte amb una sessió de la Base de dades](../../assets/admin/working-schedules-import-06-existing-schedule-conflicts.png)
9. Una pantalla de **Resum general** recapitula tota l'operació abans de confirmar-la: un recompte de cada nom de grup, correu/codi de docent, docent pendent i conflicte resolts durant el procés, més una llista de cada docent que aquesta importació ja ha aparellat amb un empleat real i existent (reconegut automàticament, o corregit a la pantalla "Resoldre professors") — un avís de que aquesta importació està a punt d'actualitzar (sobreescriure) el seu horari/assignacions d'assignatures. Si cap dels docents del fitxer existeix ja, veuràs un missatge de confirmació en lloc d'aquesta llista. Com que cap dels passos anteriors permet tornar enrere, aquesta és la darrera oportunitat de comprovar que tot és correcte abans de fer clic a Importa.

   ![Pantalla de Resum general recapitulant totes les resolucions fetes durant la importació](../../assets/admin/working-schedules-import-07-overall-summary.png)

   Just quan apareix aquesta pantalla, es descarrega automàticament a l'ordinador un fitxer CSV amb aquest mateix resum - una fila per cada resolució feta - a punt per guardar com a registre propi de l'operació. Desplaça't fins al final de la pantalla per veure l'enllaç de descàrrega si el vols tornar a agafar.

   ![L'enllaç de descàrrega del CSV de resum al final de la pantalla de Resum general](../../assets/admin/working-schedules-import-07b-overall-summary-download.png)
10. Fes clic a **Importa**. Aquest és el moment en què tot s'escriu de debò.

> Fes-ho durant la preparació del proper curs, un cop els horaris del curs anterior ja hagin estat arxivats per l'assistent de "Configurar el proper curs" — executar-ho contra un curs ja en marxa pot generar conflictes que després caldrà resoldre a mà.

Si algun dels docents trobats en els fitxers ja té un horari, s'actualitza en fer clic a **Importa** segons l'opció triada a la pantalla de Benvinguda (combinar o reemplaçar) — les assignacions d'assignatures i les plantilles d'assistència existents es mantenen sincronitzades amb el resultat en tots dos casos.

---

## Docents encara no contractats (pendents d'identificar)

De vegades arriben horaris nous abans que tots els llocs estiguin coberts — la teva eina de planificació anomena aquestes files amb un codi provisional (`X1`, `X2`...) en lloc del correu real d'un docent. Importar un fitxer així ja no falla en aquestes files:

> Aquest mateix mecanisme de pendent d'identificació també cobreix un correu real que no coincideix amb cap docent existent — marca **Nou** per aquesta fila a la pantalla de **Resoldre professors** en lloc de triar-ne un (vegeu el pas 5 de "Importar horaris de treball des d'un fitxer" més amunt). L'única diferència respecte a un codi provisional és que es conserva el correu del fitxer, precarregat com a **Correu de treball** editable (**Assignar correu corporatiu manualment** marcat), en lloc de generar-lo automàticament quan s'identifiqui el docent.

1. Adjunta el fitxer i fes clic a través de l'assistent com de costum (vegeu "Importar horaris de treball des d'un fitxer" més amunt) — un codi provisional no es tracta com un problema en cap pas.
2. Fes clic a **Importa** al pas final. Es crea un nou registre d'empleat per a cada codi encara no identificat, amb el codi com a nom (p. ex. "X1"), amb **el seu horari, assignatures i llistes d'assistència ja configurats** exactament com si fos un docent conegut.
3. Aquests registres mostren una etiqueta **"Pendent d'identificar"** a la llista/kanban de docents i una cinta al seu propi formulari, perquè siguin fàcils de trobar (fes servir el filtre/agrupació **Pendent d'identificar** a la llista de docents) i fàcils de distingir d'un docent real ja identificat.

Aquests registres són places pendents d'identificar, les mateixes que el cap d'estudis també pot crear a mà des de la fitxa de professorat (vegeu [Crear i editar professorat](../head_of_studies/staff-management.md)): mentre continuen pendents no tenen compte de Google ni usuari d'EMS.

Quan es cobreix el lloc:

1. Obre la fitxa de l'empleat pendent.
2. A **Tipus d'alta**, marca **Docent nominal**.
3. Substitueix el **Nom** provisional pel nom real del docent, i omple el seu **Correu personal**.
4. Fes clic a **Desa**.

En pocs moments es creen automàticament el compte Google Workspace i l'accés a EMS del docent, l'etiqueta "Pendent d'identificar" desapareix, i no cal refer res de l'horari, les assignatures o les llistes d'assistència ja importats.

Si la persona ja té un compte corporatiu (per exemple, en un altre registre no fusionat), marca **Docent nominal**, activa **Assignar correu corporatiu manualment** i escriu aquesta adreça: no es crea cap compte nou, i **Crear usuari EMS** al menú **Accions** li vincula l'accés a EMS.

Reimportar un fitxer actualitzat per a un lloc encara no cobert (el mateix codi provisional) actualitza l'horari d'aquest mateix docent pendent en el mateix registre, igual que reimportar el fitxer d'un docent ja identificat — mai crea un segon registre duplicat per al mateix codi.

---

## Començar l'horari d'un docent a partir d'un marc o d'un altre docent

Fes servir això per reiniciar un docent amb un marc diferent (p. ex. ara imparteix un altre nivell), o per partir de l'horari d'un company:

1. Obre la pestanya **Horari** del docent i fes clic a **Nou**.
2. Tria un **marc horari** (comença en blanc, seguint les franges d'aquest marc) o **un altre docent** (copia les seves assignatures/grups reals).
3. Fes clic a **Carrega** — veuràs l'horari carregat en mode edició.
4. Ajusta el que calgui i fes clic a **Desa** per aplicar-ho, o a **Cancel·la** per descartar-ho i mantenir l'horari anterior del docent intacte.

> **Nou** substitueix tot l'horari — res de l'anterior es conserva llevat que també aparegui en el que acabes de carregar. Cancel·lar abans de desar deixa tot exactament com estava.

> Les **substitucions** es registren a la fitxa del substitut (**Ensenyament → Substitut de**): l'EMS copia l'horari tot sol, treu el docent substituït del tauler de guàrdies i dona al substitut accés a les seves dades. Vegeu [Registrar una substitució](../head_of_studies/staff-management.md#registrar-una-substitució).

---

## Grups de reforç

Un grup de reforç és un **grup** d'alumnes (el mateix registre de "Grups" que un grup habitual) utilitzat per a una classe de reforç/suport que barreja alumnes de diferents grups habituals, i fins i tot de diferents estudis — p. ex. un petit grup de reforç de matemàtiques amb alumnes de tres grups de primer curs diferents.

1. Ves a **Configuració → Alumnat → Grups** i crea'n un de nou.
2. Estableix el seu **Tipus de grup** com a **Reforç**. Això amaga els camps Nivell/Estudi/Curs/Acrònim/Tutor/Delegat/Sotsdelegat (un grup de reforç no en té cap) i et permet escriure directament el **Nom** del grup — fes que coincideixi exactament amb el que exporta el teu planificador extern per a aquest grup, ja que l'importador d'horaris el localitza per nom exacte.
3. Estableix la seva **Aula**, igual que qualsevol altre grup — encara és necessària perquè l'horari s'importi correctament.
4. A la pestanya **Alumnes**, afegeix els alumnes que assisteixen a aquesta classe de reforç, independentment del grup habitual o l'estudi al qual pertanyin. Això **no** canvia el grup principal de cap alumne.
5. Desa.

Un cop creat, un grup de reforç s'utilitza a l'horari d'un docent exactament igual que qualsevol altre grup — assigna'l manualment a la pestanya Horari, o deixa que l'importador de fitxers el localitzi pel nom.

---

## Horaris del personal d'administració i serveis

El personal d'administració i serveis (PAS) té el seu propi tipus d'horari: només hores de treball, amb una setmana d'hivern i una d'estiu, que s'aplica els dies dels **períodes d'estiu** del centre (**Configuració → Horaris → Períodes d'estiu**). El secretari o la secretària, el director o la directora i l'administrador els configuren des de la pestanya **Horari** de la fitxa de cada persona del PAS; el procediment complet és a [Horaris del personal d'administració i serveis](../secretary/staff-schedules.md).

- Les plantilles d'horari del PAS són marcs horaris amb **Destinatari** a **Personal d'administració i serveis**, a la mateixa llista **Marcs horaris**; en lloc de la pestanya **Horari Laboral**, el seu formulari té una pestanya **Hivern** i una altra **Estiu**, cadascuna només amb el dia i les hores. Una de nova comença amb la setmana tipus del PAS (37,5 hores, de 8:00 a 15:30 de dilluns a divendres, igual a l'hivern i a l'estiu), també quan es canvia el **Destinatari** d'un marc que s'està creant. Els filtres **Professors** i **Personal d'administració i serveis** de la llista les separen, i la llista s'obre filtrada segons amb què treballa cadascú: les plantilles del PAS per a la secretaria, els marcs del professorat per a la resta, i tots dos per a la direcció i l'administrador. Només el director o la directora i l'administrador poden canviar el **Destinatari**. El formulari només mostra el que fa servir l'EMS: les hores flexibles, la zona horària (sempre la del centre) i el calendari de dues setmanes queden amagats.
- Cada bloc d'un horari del PAS té el tipus d'hora no lectiva **Jornada laboral** (codi `WD`), que s'omple automàticament. Mai no s'ofereix a l'horari d'un docent.
- El cap de departament, el cap d'estudis i l'equip TAC poden consultar els horaris del PAS, però no canviar-los; la secretaria pot consultar els horaris i els marcs horaris del professorat, però no canviar-los. Els formularis s'obren només de lectura per a qui no els pot desar.

---

## Imprimir la declaració horària oficial

L'EMS imprimeix la declaració horària del Departament d'Educació i FP ("Horari professor/a", dels *Annexos Dades anuals*) a punt per signar, sempre en català, una pàgina per docent. La poden imprimir els caps d'estudis i els caps d'estudis adjunts, la direcció i els administradors:

- Per a diversos docents: a **Comunitat Educativa → Professors**, passa a la vista de llista, selecciona'ls i tria **Imprimeix → Declaració horària**.
- Per a un docent: obre la seva fitxa i tria **Accions → Imprimeix la declaració horària**.

![Una declaració horària impresa per l'EMS: les dades del centre i del docent, l'horari setmanal i el quadre resum, amb les cel·les que no s'apliquen en gris](../../assets/teachers/declaracio-horaria-mostra.png)

Cada pàgina té el codi, el nom i el municipi del centre (de la configuració de l'empresa), el nom, el NIF i els càrrecs del docent, el seu horari setmanal (sense aules, per estalviar espai) i el quadre resum d'hores. El que l'EMS no desa (lloc de treball/especialitat, situació administrativa, anys a l'ensenyament, acreditació de català, lloc, data i signatures) queda en blanc per omplir a mà.

Les pàgines dels grups del mateix formulari ("Horari grup d'alumnes" per a ESO, Batxillerat, PFI..., i "Distribució horària dels Cicles Formatius" per als cicles formatius) s'imprimeixen igual, sempre en català, una pàgina per grup i per les mateixes persones:

- Per a diversos grups: a **Comunitat Educativa → Grups**, passeu a la vista de llista, seleccioneu-los i trieu **Imprimeix → Declaració horària**.
- Per a un grup: obriu-lo i trieu **Accions → Imprimeix la declaració horària**.

Només els grups principals en tenen (els desdoblaments i les optatives ja surten dins del seu horari). La pàgina es tria pel nivell del grup (el seu **Codi de declaració horària**: CFGB, CFGM, CFGS i EFPS fan servir la pàgina dels cicles, qualsevol altre nivell la general). Hi surten les dades del centre; el nivell (ESO, Batxillerat...), l'acrònim (com ESO1A), el curs, la lletra i el tutor del grup; el seu horari setmanal sense aules i els docents de cada matèria; la pàgina dels cicles també té el grau, el nom i el codi de l'estudi, el nombre d'alumnes i la durada del curs (la **Durada (hores)** oficial de l'estudi, 2000 per als cicles formatius i 600 per al curs d'especialització, segons el currículum del Departament; només es pot consultar a la fitxa de l'estudi), i mostra les hores setmanals de cada docent quan en són diversos en un mòdul. El lloc, la data i la signatura de la direcció queden en blanc per omplir a mà. Un grup amb moltes classes en paral·lel (com les optatives de 4t d'ESO) pot ocupar més d'una pàgina.

**La fila on va cada hora** és configuració, que la instal·lació deixa preparada i que pots canviar després:

- Una classe compta a la fila del **nivell** del seu grup: el **Codi a la declaració horària** del nivell (**Comunitat Educativa → Configuració → Currículum → Nivells**). EMS el fixa per als nivells oficials (ESO, BTX, CFGB, CFGM, CFGS, EFPS, PFI), tal com el defineix el Departament, i per això no es pot canviar al formulari. Un desdoblament o una optativa sense nivell propi pren el nivell dels seus grups principals. Un nivell sense codi (per exemple, un de creat pel centre) va a *Altres*.
- Una tutoria (una assignatura de tutoria, o un tipus no lectiu amb el codi de tutoria: per defecte *Tutoria*) compta a T-ESO, T-BAT o T-FP (o PFI) segons el nivell del grup tutoritzat. Si el docent no és tutor de cap grup, segons el nivell on fa més hores de classe. Un bloc de tutoria també pot indicar el seu propi **Nivell** a la targeta de la pestanya Horari i aleshores compta a la fila d'aquest nivell, sigui quina sigui la tutoria o la docència del docent.
- Un tipus no lectiu amb el codi **Nivell o tutoria** (per defecte *Atenció a l'alumnat*) troba el seu nivell de la mateixa manera, i el **tipus d'atenció** de cada bloc indica on compta: com a **Suport** (l'opció per defecte), a la fila pròpia d'aquest nivell (ESO, BAT, CFGM...) o a *Altres* si no es pot deduir cap nivell; com a **Tutoria**, a la fila de tutoria d'aquest nivell. No afegeix cap fila al quadre resum.
- Qualsevol altra hora no lectiva compta a la fila triada al **Codi a la declaració horària** del seu tipus (**Configuració → Horaris → Tipus d'hora no lectiva**); buit vol dir que no es declara.
- Les reduccions lectives només hi surten com a hores, a "Si disposeu de reducció de jornada", i se sumen al TOTAL de lectives.

![El codi a la declaració horària al formulari d'un nivell](../../assets/admin/admin-declaracio-horaria-nivell.png)

![El formulari de la guàrdia de pati: Suma les seves franges marcat i el seu codi a la declaració horària, G](../../assets/admin/admin-declaracio-horaria-tipus-no-lectiu.png)

Com al formulari, les cel·les del quadre resum que no s'hi apliquen són grises (p. ex. hores d'horari fix d'ESO, hores lectives de guàrdies). Si surt un número en una cel·la grisa, cal revisar el codi d'aquell nivell o tipus no lectiu.

Si una hora és lectiva o d'horari fix segueix la mateixa regla que el resum de la pestanya Horari (les guàrdies, i la reunió de coordinació dels dimecres, són d'horari fix).

---

## Exportar l'horari d'un docent a PDF

1. Obre la pestanya **Horari** del docent i fes clic a **PDF**.
2. Es genera i es descarrega un horari setmanal imprimible — una fila per franja, una columna per dia, i cada cel·la mostra l'assignatura/grup (amb el seu tema, si n'hi ha) o el motiu no lectiu i l'aula.

El document comença amb el nom del docent i el curs actual, seguit del seu departament (si en té assignat) i el seu/s rol/s — la línia d'un tutor també mostra quin grup tutoritza, i la d'un cap de departament mostra de quin departament.

Aquesta opció també està disponible des del menú **Imprimeix** de la fitxa de l'empleat, per si necessites exportar l'horari de diversos docents des d'una vista de llista.

---

[← Tornar a l'índex principal](index.md)
