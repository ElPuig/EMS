[Català](absences.md) | [Castellano](../../es/head_of_studies/absences.md) | [English](../../en/head_of_studies/absences.md)

---

# Gestionar les absències del personal

**Rol necessari:** cap d'estudis, cap d'estudis adjunt/a o Direcció

---

## Índex

1. [Qui aprova cada àrea](#qui-aprova-cada-àrea)
2. [Aprovar o rebutjar](#aprovar-o-rebutjar)
3. [Ajustar el còmput d'una absència](#ajustar-el-còmput-duna-absència)
4. [Aprovació de Direcció](#aprovació-de-direcció)
5. [Desfer una decisió](#desfer-una-decisió)
6. [Informe per empleat](#informe-per-empleat)
7. [Informe mensual](#informe-mensual)
8. [Vagues del personal](#vagues-del-personal)
9. [Absències detectades](#absències-detectades)

---

## Qui aprova cada àrea

| Àrea | Aprova |
|---|---|
| VET | Cap d'estudis adjunt/a d'FP |
| ESO / BTX | Cap d'estudis |
| ASP | Secretari/ària |

L'aprovador de cada persona és el responsable del seu departament de nivell superior. Es defineix al formulari del departament, camp **Responsable d'àrea**, i s'actualitza sol si canvia el càrrec.

El responsable d'àrea també és qui aprova la seva pròpia absència: valides la teva sol·licitud (i el justificant, quan en cal) com qualsevol altra de la teva àrea, i després Direcció la revisa com sempre. No pots desfer una decisió sobre la teva pròpia absència; Direcció sí.

---

### Docents que gestiona una altra àrea

Alguns docents pertanyen a un departament d'una àrea, però són de la plantilla d'una altra, per exemple un professor d'idiomes d'ESO / BTX que només fa classe a FP. Obre la fitxa del docent (**Comunitat Educativa > Professors**) i tria aquesta àrea a **Gestió traspassada a**, sota **Gestor**.

![Fitxa del docent amb el camp Gestió traspassada a sota Gestor](../../assets/head_of_studies/hos-staff-management-transfer.png)

A partir d'aleshores, el responsable de l'àrea triada:

- aprova les seves absències i correccions de fitxatge, i revisa les seves absències detectades (les tasques pendents passen a ell),
- fa de cap d'estudis o cap d'estudis adjunt del docent a la resta de l'EMS,
- organitza les seves substitucions i guàrdies, i el compta en aquesta àrea als informes de vaga del professorat.

El cap d'estudis de la seva àrea ja no el gestiona: pot llegir les seves sol·licituds, però no decidir-hi, modificar-les ni retirar-les, ni organitzar-li l'horari. El cap de seminari i el cap de departament no canvien.

> **Gestió traspassada a** es va introduir a la versió 18.0.0.57.0. Substitueix l'antic camp **També gestionat pels departaments**.

---

## Aprovar o rebutjar

Quan algú de la teva àrea envia una sol·licitud reps un correu amb la persona, el tipus d'absència, les dates i les hores, per poder organitzar-ne la cobertura, i la sol·licitud queda a les teves activitats.

**Missatges a la sol·licitud.** Mentre una sol·licitud és a les teves mans, tu i la persona en sou els únics seguidors: el que qualsevol dels dos escrigui a l'historial de missatges (**Envia un missatge**) arriba a l'altre i a ningú més. El cap de departament i el cap de seminari no en són seguidors: reben l'avís de la sol·licitud i, després, només el que canvia la cobertura (rebutjada, cancel·lada, altres dates o un altre tipus). Un cop la valides i arriba a Direcció, la directora o el director en passa a ser seguidor en lloc teu. Si Direcció retorna el justificant, o desfà fins a un dels teus passos, la sol·licitud torna a ser a les teves mans i reps un correu que t'ho diu. Una absència ATRI que Direcció retorna perquè no consta a ATRI (o perquè la documentació d'ATRI no és suficient) es queda amb Direcció, ja que la persona ho resol al portal.

**Assistència del personal > Absències > Administració > Absències sol·licitades**.

Hi tens les sol·licituds de la teva àrea, i s'obre amb **Pendent de mi**: les que esperen que les donis per rebudes i les que tenen un justificant que has de validar. Cada absència passa primer per tu i després per Direcció, i el llistat té una columna per a cadascú:

| Columna | Mostra |
|---|---|
| **Estat** | En quin punt és la sol·licitud |
| **Estat Cap** | La teva part: Pendent, En espera de documentació, Pendent de validació, Aprovat o Rebutjat |
| **Estat Direcció** | La de Direcció: Pendent, Fet o Rebutjat |

**La teva part té dos passos quan el tipus d'absència exigeix justificant** (tots menys `Salut` i `ATRI`), perquè sovint el justificant només existeix després de l'absència:

1. **Rebuda: pendent de documentació** (icona de safata al llistat, o a dalt del formulari). Dones per rebuda la sol·licitud sense haver vist encara el justificant. Passa a **En espera de documentació** i es demana el justificant a la persona. Si ja l'havia adjuntat amb la sol·licitud, passa directament a **Pendent de validació**.
2. Quan la persona adjunta el justificant, la sol·licitud et torna sola com a **Pendent de validació**. Obre-la, revisa el justificant i fes servir **Validar documentació** (també una icona de validació al llistat). Llavors passa a Direcció.

Si el justificant no és vàlid, **Documentació insuficient** et demana el motiu (obligatori) i torna la sol·licitud a la persona (En espera de documentació) amb un missatge que l'inclou. La persona també el veu a dalt de la sol·licitud fins que adjunta un justificant nou. Si el nou tampoc no és vàlid, el diàleg s'obre amb el motiu anterior perquè el puguis modificar; quan valides un justificant, el motiu s'esborra.

**Si el justificant no arribarà i no cal**, mentre la sol·licitud és **En espera de documentació** fes servir **Eximir del justificant** (a dalt del formulari). Demana confirmació i la sol·licitud continua cap a Direcció com si s'hagués validat el justificant, però el seu estat queda com a **Eximit**, per distingir-lo d'un justificant revisat. La persona deixa de rebre recordatoris i rep un missatge que li diu que ja no cal. Direcció i l'administrador també ho poden fer, i es desfà com qualsevol altra decisió.

Per a `Salut` i `ATRI` hi ha un sol pas: **Validar** (el polze al llistat). Una absència de `Salut` passa llavors directament a Direcció. Una `ATRI` s'atura sempre abans a **Pendent de confirmar ATRI**: la persona ha de confirmar que l'ha sol·licitada al portal ATRI (**Confirmo que està sol·licitada a ATRI**, a dalt del formulari), i només llavors arriba a Direcció. Valides tu primer expressament, perquè sovint es tria ATRI per al que no ho és, i a l'inrevés: corregeix el tipus abans de validar. A la persona se li recorda igual que amb un justificant pendent, i a tu se t'avisa un cop si continua sense confirmar al cap d'uns dies de l'absència.

La creu rebutja, en qualsevol d'aquests passos. Quan decideixes des del formulari, tornes al llistat.

**Rebutjar demana abans el motiu.** S'obre un quadre de diàleg amb un quadre per al motiu del rebuig, que és opcional: el que hi escriguis s'envia només a la persona (no al cap de departament, ni al cap de seminari, ni a ningú més) i queda a dalt de la sol·licitud, en vermell, mentre estigui rebutjada. Confirma amb **Rebutja**, o cancel·la per deixar la sol·licitud com estava.

![Quadre de diàleg per rebutjar una sol·licitud d'absència, amb el quadre per al motiu](../../assets/head_of_studies/hos-absences-refuse.png)

L'absència té efecte (calendari d'absències, saldo d'hores, quadrant de guàrdies) tan bon punt la dones per rebuda, encara que falti el justificant o Direcció no l'hagi revisada.

Si uns dies després de l'absència (tres, si el centre no ho ha canviat) la persona encara no ha adjuntat el justificant, reps un missatge i una activitat per fer-ne el seguiment; a la persona se li recorda cada dia. Cada recordatori i cada missatge espera l'inici de la jornada de qui el rep: ningú no en rep fora del seu horari.

![Llistat d'absències, amb les accions sobre una sol·licitud pendent](../../assets/head_of_studies/hos-absences-list.png)

Tu hi veus el **motiu escrit** i el **justificant**; la resta del personal, no.

Si rebutges per error, [desfés-ho](#desfer-una-decisió): la sol·licitud torna on era i el motiu s'oblida.

Pots adjuntar un **justificant** a qualsevol sol·licitud, de qualsevol tipus i en qualsevol moment: un certificat lliurat després de l'absència s'adjunta a la mateixa sol·licitud.

---

## Ajustar el còmput d'una absència

Un camp del formulari, que pots canviar en qualsevol moment:

| Camp | Què fa | Ve marcat a |
|---|---|---|
| **Suma les hores a l'informe mensual** | Fa que les hores entrin al recompte mensual | Tots els tipus excepte `Baixa laboral` |

També pots corregir el **tipus d'absència** quan la persona n'hagi triat un que no correspon, mentre la sol·licitud està pendent (o rebutjada o cancel·lada). Una sol·licitud aprovada ja no es pot canviar: primer [desfés l'aprovació](#desfer-una-decisió), corregeix-la i torna-la a validar.

**La persona s'assabenta del que canvies.** Quan tu (o Direcció) canvies el tipus d'absència, les dates o les hores d'una sol·licitud que ha presentat una altra persona, la següent vegada que decideixes sobre ella (rebre-la, validar-la, retornar el justificant, rebutjar-la) un quadre de diàleg mostra els canvis i et permet escriure un missatge per a qui l'ha sol·licitat. Si el deixes en blanc, només se l'informa dels canvis realitzats. En tots dos casos l'avís arriba únicament a qui l'ha sol·licitat, no al cap de departament, ni al cap de seminari, ni a ningú més. En una sol·licitud ja rebutjada o cancel·lada, se l'avisa tan bon punt deses el canvi.

![Quadre de diàleg amb els canvis realitzats a la sol·licitud i el quadre per al missatge al sol·licitant](../../assets/head_of_studies/hos-absences-change-message.png)

Si l'absència és de dia sencer o d'unes hores concretes ho controla la casella **Dia sencer?**, que també pots corregir mentre la sol·licitud està pendent: marcada compta 7,5 hores per dia laborable, sense marcar compta les hores indicades. Quan les hores d'una sol·licitud cobreixen tot l'horari de la persona aquell dia, el formulari proposa tot sol el dia sencer (no venir en tot el dia compta les 7,5 hores); la persona el pot desmarcar, i tu el pots corregir en un sentit o l'altre mentre la sol·licitud està pendent.

---

## Aprovació de Direcció

**Només Direcció.** Direcció revisa cada absència en últim lloc: li arriba un cop el cap l'ha validada, amb el justificant quan el tipus n'exigeix. En les absències d'**ATRI**, comprova que la sol·licitud s'ha tramitat de debò al portal de la Generalitat.

**Assistència del personal > Absències > Administració > Absències sol·licitades** s'obre amb **Pendent de mi**: totes les absències **Pendent Direcció**, que et deixen també una activitat ("Revisió de direcció de l'absència"), i les d'ATRI que encara són a **Pendent de confirmar ATRI**, tret de les teves i de les que tu mateix has retornat, que esperen la persona.

Revisa-les des del llistat amb les icones del costat d'**Estat Direcció**, o obre'n una i fes servir les accions de dalt del formulari, que et torna al llistat en acabar:

| Icona | Botó | Resultat |
|---|---|---|
| Casella marcada | **Direcció: fet** | Aprovat |
| Cercle marcat | **Aprovar sense la confirmació d'ATRI** | Aprovat. Només absències Pendent de confirmar ATRI, vegeu més avall |
| Full | **Documentació insuficient** | Torna a la persona, En espera de documentació. Abans demana el motiu, que la persona rep. En una absència ATRI la documentació és al portal, no a EMS: torna a Pendent de confirmar ATRI i, quan la persona ho confirma, torna directament a Direcció sense passar pel cap |
| Fletxa de resposta | **No consta a ATRI** | Només absències ATRI, quan no apareix al portal. Torna a la persona, Pendent de confirmar ATRI. Abans demana el motiu, que la persona rep |
| Fletxa enrere | **Desfés l'última decisió** | Torna a l'estat anterior, vegeu [Desfer una decisió](#desfer-una-decisió) |
| Creu | **Rebutja** | Rebutjat. Rebutja tota la sol·licitud, i demana confirmació abans |

Quan una absència arriba a Direcció (Pendent Direcció) reps un correu amb el resum, i a partir d'aleshores en ets seguidor en lloc del cap d'estudis: els missatges que s'hi escriguin us arriben a tu i a la persona, i a ningú més.

**Aprovar sense la confirmació d'ATRI.** Una absència **Pendent de confirmar ATRI** espera que la persona confirmi que l'ha sol·licitada al portal. Si ja saps que hi és, no cal que esperis: **Aprovar sense la confirmació d'ATRI**, al llistat o a les accions del formulari, l'aprova directament. Abans demana confirmació.

![Llistat de Direcció amb una absència pendent de confirmar ATRI i una altra pendent de Direcció, cadascuna amb les seves icones](../../assets/head_of_studies/direction-absences-pending-atri.png)

- A la persona ja no se li demana res: la seva tasca es tanca, deixa de rebre recordatoris i se li explica al seu resum diari.
- A la sol·licitud hi queda que la confirmació s'ha omès i qui ho ha fet (**Confirmació d'ATRI omesa per**).
- Si la persona ho confirma abans que l'aprovis, l'absència passa a **Pendent Direcció** i l'aproves com qualsevol altra.
- També ho pot fer l'administrador. Ningú aprova la seva pròpia absència.

**Estat**:

| Estat | Significa |
|---|---|
| Pendent | El cap encara no l'ha donada per rebuda |
| En espera de documentació | Rebuda pel cap, espera el justificant de la persona |
| Pendent de validació | El justificant és adjuntat, el cap l'ha de validar |
| Pendent de confirmar ATRI | Només absències ATRI: validada pel cap, a l'espera que la persona confirmi que està sol·licitada a ATRI, o que Direcció l'aprovi sense aquesta confirmació |
| Pendent Direcció | Validada pel cap, espera Direcció |
| Aprovat | Tots dos |
| Rebutjat | El cap o Direcció l'han rebutjada |
| Cancel·lat | La persona l'ha retirada |

El panell de cerca de l'esquerra filtra per **Estat**.

---

## Desfer una decisió

Una decisió presa per error es desfà amb **Desfés l'última decisió**: la icona de fletxa enrere al final de la fila al llistat, o a dalt del formulari. Demana confirmació i retrocedeix un pas cada vegada:

| Estat | En desfer queda en |
|---|---|
| Aprovat | Pendent de Direcció, o Pendent de confirmar ATRI si Direcció l'havia aprovat sense la confirmació |
| Pendent de Direcció | Pendent de validació, En espera de documentació si s'havia eximit del justificant, o Pendent si el tipus no exigeix justificant |
| Pendent de validació, En espera de documentació | Pendent |
| Pendent de confirmar ATRI | Pendent, o Pendent de Direcció si Direcció l'havia retornat per no constar a ATRI |
| Rebutjat, Cancel·lat | L'estat que tenia just abans |
| En espera de documentació després d'un *Documentació insuficient* | L'estat que tenia just abans, mentre la persona no hagi adjuntat un justificant nou |

Qui pot desfer què:

| Qui | Desfà |
|---|---|
| El cap (cap d'estudis, cap d'estudis adjunt, Secretaria) | Les decisions de la part del cap, a les sol·licituds de la seva àrea |
| Direcció | Les del cap i les seves |
| Administrador | Qualsevol |

Ningú desfà una decisió sobre la seva pròpia absència, tret de Direcció i l'administrador.

Desfer el primer pas del cap (rebuda, o validada quan no hi ha justificant) torna la sol·licitud a **Pendent**, de manera que **l'absència deixa de comptar** al calendari d'absències, al saldo d'hores i al quadrant de guàrdies fins que es torni a donar per rebuda. A la persona se l'avisa sempre, i als caps del seu departament també quan l'absència entra o surt de vigor.

Després de desfer des del formulari et quedes a la sol·licitud, per corregir-la o tornar a decidir.

---

## Informe per empleat

**Absències > Informes > per empleat**.

Surt agrupat per persona i filtrat pel curs actual, de l'1 de setembre al 31 d'agost.

La columna **Hores per salut** suma les hores del tipus `Salut` de cada persona. El límit és de **15 hores per curs**. Superar-lo no bloqueja res: la persona rep un avís i la sol·licitud es tramita igual, però et queda visible aquí.

---

## Informe mensual

**Absències > Informes > Totals per mes**.

Agrupat per mes, amb la suma d'hores i el nombre d'absències de cada mes. Hi entren només les absències amb **Suma les hores a l'informe mensual** marcat, i queden fora les rebutjades i les cancel·lades.

Per canviar el període, treu el filtre **Curs actual** i tria el que necessitis.

---

## Vagues del personal

**Absències > Informes > Vagues**, per al cap d'estudis, el cap d'estudis adjunt i el director, com els altres informes d'aquest menú.

Un dia de vaga, les xifres del formulari del Departament que cal emplenar aproximadament cada hora: quantes persones del personal (docents i personal d'administració i serveis) estan en vaga fins al moment, separades per tipus de contracte.

1. Tria el dia (per defecte avui, o un dia que ja hagi passat) i fes clic a **Mostra**.
2. Cada fila és una franja del dia que ja ha començat. Per a cada col·lectiu i tipus de contracte hi ha quatre xifres:
   - **En vaga**: qui no ha fitxat en tot el dia, comptat des de la primera franja del seu horari que ha començat. Continua comptant en les franges següents: cada xifra acumula les anteriors.
   - **No vaga**: qui havia de treballar i ha fitxat o té una absència justificada.
   - **Havien de treballar**: qui tenia una franja del seu horari ja començada en aquell moment.
   - **% vaga**: el percentatge de qui havia de treballar que està en vaga.

   La fila **Total** suma totes les franges i, com que cada franja ja inclou les anteriors, no té sentit: no en facis cas. La xifra que cal informar és la de l'última franja.
3. Fes clic a una xifra per veure els noms, o canvia a la vista de llista. El botó de baixada exporta la taula a un full de càlcul. Per veure només una àrea (FP, ESO / BTX, ASP), fes servir el cercador: escriu-hi el nom de l'àrea i tria l'opció d'**Àrea**, o **Agrupa per > Àrea**; a la taula, fent clic a la capçalera d'una fila o d'una columna també pots triar **Àrea**.

![Informe de vagues: una fila per franja i, per a cada col·lectiu i tipus de contracte, En vaga, No vaga, Havien de treballar i % vaga](../../assets/head_of_studies/hos-staff-walkout-report.png)

No compten com a vaga:

- Qui té una sol·licitud d'absència que cobreix aquella franja, aprovada o pendent d'aprovar (baixes, permisos, formació...): compta com a no vaga.
- Qui ha fitxat en algun moment del dia, encara que sigui tard.

Les xifres d'avui són les del moment en què fas clic a **Mostra**, i el títol indica aquella hora. Si recarregues la pàgina, tornes a veure les mateixes xifres: per actualitzar-les, torna a obrir l'informe des del menú.

Només hi apareix el personal que té el seu horari a EMS. El tipus de contracte és el camp **Tipus de contracte** de la fitxa de l'empleat, al costat del tipus d'empleat; qui no en té apareix a **Cap**.

### Full de control per imprimir

Per apuntar a mà qui ve, abans que comenci el dia o durant el dia:

1. Al mateix diàleg, tria el dia (qualsevol, també un que encara ha de venir) i, si vols, una **Àrea** (FP o ESO / BTX). Si la deixes buida, agafa totes les àrees docents.
2. Fes clic a **Full de control (xlsx)**. Es baixa un full de càlcul amb dos fulls per àrea:
   - **Per franges**: cada docent una sola vegada, a la primera franja del seu horari aquell dia, agrupats per franja. Per a cadascun: departament, contracte, activitat, grup, codi i nom de l'aula, alumnes previstos **Alumnes presents**, **Assistència**, **Hora d'arribada** i **Observacions**. Al costat de cada franja, la taula **Dades acumulades** dona, per tipus de contracte, quants docents estan en vaga, presents o amb absència fins a aquella franja, comptant també les anteriors. Les xifres s'actualitzen soles quan canvies la columna **Assistència**.
   - **Graella**: cada docent per franges, com al tauler de guàrdies, amb el grup (entre parèntesis els alumnes presents dels previstos, un cop passada la llista, i el codi de l'aula) o la tasca, i una casella per marcar.

   Si no has triat cap àrea, el primer full, **Total**, és la visió global de la vaga: totes les franges de totes les àrees, cadascuna només amb la taula de dades acumulades de tot el professorat. Les xifres surten dels fulls **Per franges** de cada àrea, així que també s'actualitzen quan els emplenes.

![Diàleg de vagues: Data, Àrea (totes les àrees docents si és buida) i els botons Mostra i Full de control (xlsx)](../../assets/head_of_studies/hos-staff-walkout-dialog.png)

Les columnes d'assistència surten emplenades amb el que EMS sap en el moment de baixar el full (la tercera línia indica quan):

- **Assistència**: **Present** si el docent ha fitxat (a qualsevol hora), **En vaga** si la seva primera franja ha començat i no ha fitxat, **Absència** si una sol·licitud d'absència la cobreix. Buida, amb una casella, mentre la seva primera franja no ha començat. L'**Hora d'arribada** és el seu primer fitxatge.
- **Alumnes presents**: els marcats com a assistits (o amb retard lleu) al pas de llista d'aquella classe aquell dia. Buida si encara no s'ha passat llista.

Per actualitzar-les, torna a baixar el full.

Al costat de cada franja, a partir de la columna N, una petita taula dona les xifres fins al moment per a cada tipus de contracte: quants docents estan en vaga, presents o absents, comptant aquella franja i totes les anteriors. Són fórmules: quan canvies a mà l'**Assistència** d'un docent (tria **Present**, **En vaga** o **Absència** de la llista), les xifres s'actualitzen.

Els docents que tenen una sol·licitud d'absència que cobreix aquella franja, aprovada o pendent d'aprovar, surten en gris i a les observacions s'indica quina. Els **Alumnes previstos** són els de la llista d'assistència de la classe o, si no en té, l'alumnat del grup; la columna queda buida en un desdoblament, una optativa o un grup de reforç, perquè EMS no en té l'alumnat.

---

## Absències detectades

**Assistència del personal > Absències > Administració > Absències detectades**.

Aquesta llista recull les absències dels docents que encara no ha sol·licitat ningú. Tenen dos orígens, que es veuen a la columna **Origen**:

- **Informada**: l'has introduïda tu (o un cap de departament o de seminari) perquè ja sabies que el docent faltaria (ha trucat aquest matí, o s'ha acordat en una reunió).
- **Sense fitxatge**: l'ha afegida EMS sol en acabar el dia, perquè el docent no va fitxar, o va fitxar quan ja havia acabat la seva primera classe. Va de la seva primera classe a l'última, o fins a l'hora en què va fitxar. Només hi entren els docents de les àrees que ha triat l'administrador (de moment, FP), i només els dies que el seu horari té classes: a un docent sense horari carregat no se li detecta mai res.

### Introduir-ne una

1. Fes clic a **Nou**.
2. Tria el **Professor/a**. Només surten els docents de la teva àrea: el cap d'estudis o el cap d'estudis adjunt veu els seus docents, i Direcció els veu tots. Els caps de departament i de seminari també en poden introduir, per als docents del seu propi departament. Els membres de l'equip directiu (com el secretari) compten com a docents de l'àrea a què pertany el seu departament: el secretari, que fa classe en un departament d'FP, surt al cap d'estudis o cap d'estudis adjunt responsable d'FP. També hi surten els docents d'altres departaments que fan classe a un grup que gestiona el departament (camp **Gestionat pel departament** dels estudis del grup), i els que tenen la gestió traspassada a la teva àrea (**Gestió traspassada a**).
3. Indica **De** i **A**, amb data i hora. Per defecte, avui de 08:00 a 15:00. Una absència pot ocupar diversos dies.
4. Si vols, afegeix-hi **Notes** per a tu. El docent pot obrir l'entrada, però no veu mai les notes.
5. Desa.

A partir d'aquest moment, el docent surt a l'horari de guàrdies com a absent amb una sol·licitud pendent d'aprovar (vermell més clar i en cursiva), durant les hores que has indicat.

### Revisar una absència detectada

Tota absència detectada, sigui quin sigui el seu origen, comença **Per revisar**: el docent no en sap res i encara no la veu. En canvi, el cap d'estudis o el cap d'estudis adjunt del docent (qui li corregeix els fitxatges) rep una tasca **Revisar absència detectada**, que també surt al resum diari de tasques pendents. Si el docent no té cap d'estudis per sobre, la tasca va als administradors. Així les falses alarmes no arriben al personal: per exemple, un docent que no estava convocat a la franja de reunions dels dimecres i fitxa a les 16:00.

La llista s'obre amb les absències que encara no estan resoltes: **Per revisar**, **Actuació sol·licitada**, **Justificació preparada** i **Correcció sol·licitada**. Obre'n una: un avís blau a dalt resumeix les quatre decisions, que són al menú **Accions**:

- **Demana actuació**: el docent l'ha de regularitzar. A partir d'ara, a l'inici de la seva jornada se li recorda que sol·liciti l'absència (o la correcció del fitxatge, si era al centre), cada dia si el centre no ho ha canviat. Si uns dies després que la demanessis (tres, si el centre no ho ha canviat) encara no l'ha sol·licitada, reps un missatge i una activitat per fer-ne el seguiment.
- **Corregeix el fitxatge**: el docent era al centre. L'EMS registra la seva assistència durant les hores detectades, amb el teu nom com a qui l'ha registrada, i no s'avisa ningú. Si va arribar tard, es manté el fitxatge que va fer i s'afegeix la part que faltava abans. Només s'ofereix un cop acabada l'absència. El fitxatge en vermell d'aquell dia (el que el marca com a dia sense fitxar), si n'hi havia, desapareix. Des del formulari, primer demana les hores en què el docent era al centre (tota l'absència, per defecte): si les acotes, només es registren aquestes hores i la resta continua com a absència detectada **Per revisar**, partida en dues si les hores corregides queden al mig. Per exemple, un docent que va oblidar fitxar a les 14:00 i va marxar a les 15:00: corregeix de 14:00 a 15:00 i després **Demana actuació** de la resta.
- **Prepara justificació**: prepares la sol·licitud d'absència per al docent, amb el tipus d'absència que tries al diàleg. No s'envia: s'avisa el docent, que l'obre ja emplenada, la revisa, accepta la declaració responsable i l'envia, i a partir d'aquí segueix els passos habituals (aprovació, justificant, ATRI, Direcció). Mentre no l'enviï se li recorda, i al cap d'uns dies se t'avisa, igual que amb **Demana actuació**.
- **Descarta**: no era res. Un diàleg et demana per què (**Vaga**, **Error**, **Altres**...) i, si vols, uns detalls. L'absència detectada es tanca i s'arxiva amb aquest motiu, i no s'avisa ningú: el docent no veu mai el motiu. La pots trobar igualment amb el filtre **Arxivat**. Només els administradors poden esborrar del tot una absència detectada.

**Demana actuació**, **Prepara justificació** i **Corregeix el fitxatge** primer demanen, des del formulari, les hores a què s'apliquen (tota l'absència, per defecte). Si les acotes, la decisió només afecta aquestes hores i la resta continua com a absència detectada **Per revisar**, partida en dues si les hores triades queden al mig; el docent només s'assabenta de les hores que has triat.

![Una absència detectada per revisar, amb l'avís que explica les quatre decisions](../../assets/head_of_studies/hos-detected-absence-review.png)

![Diàleg de Prepara justificació, amb les hores de tota l'absència detectada ja emplenades i el tipus d'absència per triar](../../assets/head_of_studies/hos-detected-absence-prepare-justification.png)

![Diàleg de Corregeix el fitxatge, amb les hores de tota l'absència detectada ja emplenades](../../assets/head_of_studies/hos-detected-absence-correct-check-in.png)

![Diàleg de Descarta, amb el motiu per triar (el primer per defecte) i uns detalls opcionals](../../assets/head_of_studies/hos-detected-absence-discard.png)

Per resoldre'n diverses alhora, selecciona-les a la llista i tria l'acció al menú **Accions** (l'engranatge) de dalt (des de la llista, cada decisió s'aplica a absències senceres). Cada acció només s'aplica a les absències que encara esperen revisió i que pots revisar; l'EMS t'indica quantes n'ha deixat i per què.

Només el cap d'estudis o el cap d'estudis adjunt del docent, la Direcció i els administradors poden fer aquestes accions. Els caps de departament i de seminari poden introduir i veure les absències detectades del seu departament, però no revisar-les.

**Parlar amb el docent.** Un cop has demanat l'actuació o has preparat la justificació, el docent segueix l'absència detectada: escriu-li amb **Enviar missatge**, a l'historial de missatges de la part inferior del formulari, i la seva resposta hi torna i t'arriba per correu, a tu i a qui la va introduir. Mentre està **Per revisar** el docent no en sap res, així que un missatge tampoc no li arribaria.

![Llista d'absències detectades, una per etapa: una per revisar, una amb l'actuació sol·licitada, una amb el fitxatge corregit i una ja sol·licitada](../../assets/head_of_studies/hos-detected-absences-list.png)

### Què passa després

Quan el docent sol·licita l'absència, des de l'absència detectada o pel seu compte, s'hi vincula automàticament i el seu estat passa a **Sol·licitada** mentre es tramita, i a **Justificada** quan s'aprova. Si la sol·licitud es rebutja, es cancel·la, s'elimina o es mou a uns altres dies, l'absència detectada torna a **Per revisar**, amb una tasca nova per a tu (la part que cobria la sol·licitud, si només en cobria una part). El mateix passa amb una correcció del fitxatge: mentre espera una decisió, l'estat és **Correcció sol·licitada**; acceptada, **Fitxatge corregit**; rebutjada (ara o després d'haver-la acceptat), torna a **Per revisar**. Una entrada sol·licitada ja no es pot modificar.

**Si l'assistència del docent apareix després** (registrada des de l'horari de guàrdies, o una sol·licitud de correcció acceptada), una absència detectada per un fitxatge que faltava i que aquesta assistència trepitja es queda només amb la part que encara falta: s'escurça, es parteix en dues si l'assistència queda al mig o, si no en queda res, passa sola a **Descartada**. Ser al centre durant part d'una classe compta com a ser-hi. Una assistència fora de les hores de l'absència no la canvia mai, així que pots acotar una absència a les hores que realment ha faltat abans de demanar-ho al docent. El xat indica per què ha canviat, perquè la puguis distingir d'una descartada a mà.

### Organitzar la cobertura

Un cop una absència surt a l'horari de guàrdies, detectada o sol·licitada, organitza-la des de la **Taula d'absències** de l'horari: envia un docent de guàrdia a cada classe, proposa un comunicat a les famílies quan l'alumnat pot entrar més tard o sortir abans (si l'administrador ha activat aquests canvis), i corregeix el que una absència que ha canviat després ha deixat sense sentit. El que organitzis per a una absència detectada es manté quan el docent la sol·licita. Consulta [Organitzar una absència](../department_chiefs/absences.md#organitzar-una-absencia).

Una classe el docent de la qual no ha fitxat quan comença també surt a la Taula d'absències, per cobrir-la amb una guàrdia. Si resulta que el docent és a l'aula, en pots registrar l'entrada des de la taula: consulta [Docents que no han fitxat](../teachers/guard-duty-schedule.md#docents-que-no-han-fitxat).
