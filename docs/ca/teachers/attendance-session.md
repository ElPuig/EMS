[Català](attendance-session.md) | [Castellano](../../es/teachers/attendance-session.md) | [English](../../en/teachers/attendance-session.md)

---

# Passar llista: la sessió d'assistència diària i el mode guàrdia

**Assistència de l'alumnat → Actual** és on passes llista a les teves sessions: marques l'estat de
cada alumne, hi afegeixes notes, poses un strike si cal i, quan cobreixes la classe d'un altre
docent, passes llista d'una sessió que no és teva.

**Rol necessari:** Docent

---

## Els tres modes de vista

Un selector a la part superior de la pantalla canvia entre tres modes:

- **Sessió actual** (per defecte): mostra només la sessió o el/els horari(s) previst(os) l'interval
  horari del qual cobreix *ara mateix*. És on aterres en obrir l'aplicació.
- **Manual**: et deixa triar qualsevol data (fins avui, no pots passar llista d'un dia futur) i
  consultar totes les sessions o franges previstes d'aquell dia, no només la de l'hora actual.
  Fes-lo servir per acabar una llista que et vas deixar a mitges o per revisar una sessió d'una
  hora anterior.
- **Guàrdia**: mostra les sessions i franges encara no iniciades *d'altres docents*, només per al
  dia d'avui — vegeu "Mode guàrdia" més avall.

En els modes **Manual** i **Guàrdia** apareix un **filtre de grup** al costat del selector de mode
per acotar la llista a un sol grup.

---

> El dia i l'hora que fa servir aquesta pantalla (quina franja és l'"actual", quin dia és "avui")
> són sempre els del centre, hora d'Espanya, presos del servidor: un ordinador amb el rellotge o la
> zona horària mal configurats no els canvia.

## Sessions vs. franges previstes

El selector de la dreta llista el que hi ha disponible per a la data triada, separat en dos blocs:

- **Sessions**: una llista que ja s'ha iniciat — selecciona-la per veure i editar l'estat de cada
  alumne.
- **Previstes (sense sessió)**: una franja del teu horari setmanal per a la qual encara no s'ha
  creat cap sessió. En seleccionar-ne una apareix el botó **Iniciar sessió** — fes-hi clic per
  crear la sessió i carregar-ne l'alumnat. Una classe de la qual ja s'ha passat llista aquell dia
  només apareix a **Sessions**, encara que després n'hagi canviat l'horari (per exemple, l'aula).

> Si més d'una sessió o franja prevista coincideix amb l'hora actual, veuràs un avís que et demana
> triar-ne una manualment o canviar al mode **Manual** — pot passar si el teu horari té entrades
> superposades.

### Una classe que ha canviat d'hora

Quan una reorganització de l'[horari de guàrdies](guard-duty-schedule.md#el-correu-sobre-una-reorganització)
mou una classe teva a una altra hora (un intercanvi o una classe avançada, per exemple), aquell dia
l'has de buscar a l'hora nova: **Sessió actual** te la mostra quan toca fer-la, i no a l'hora habitual.
El nom de la classe porta l'hora nova i, entre parèntesis, la de sempre: «(moguda de 12:00 - 13:00)».

![Una classe avançada, oferta a l'hora nova amb l'habitual entre parèntesis](../../assets/teachers/passlist-03-classe-moguda.png)

- La sessió queda desada amb l'hora en què s'ha fet la classe, i és la que veuran el tutor i la família
  si hi ha una falta.
- La classe del docent absent que la teva ha substituït no es fa aquell dia, i per això no apareix.
- Si la reorganització es desfà abans de la classe, torna a sortir a l'hora habitual. Una classe que ja
  s'ha fet conserva l'hora en què es va fer.
- L'horari setmanal no canvia: la setmana següent la classe torna a ser a la seva hora.

### Continuar un doble període

Si una assignatura ocupa dos períodes seguits el mateix dia (per exemple, dues classes seguides),
en iniciar la sessió del segon període es copia automàticament l'estat de cada alumne de la
primera — un avís t'informa que això ha passat. Un alumne marcat com a **Retard lleu** o
**Retard greu** en el primer període es dona per arribat al segon (es mostra com a
**Assistència**); una **Falta justificada** es manté com a **Falta** no confirmada tret que la
data de la justificació cobreixi també el segon període. Pots canviar lliurement qualsevol dels
estats copiats.

La còpia també es fa quan el professorat canvia d'un període a l'altre, sempre que sigui la mateixa
assignatura i tu imparteixis tots dos: per exemple, un primer període que comparteixes amb un
company i un segon que fas sol.

---

## Marcar l'assistència

Un cop carregada una sessió, tens una fila per alumne amb un botó per a cada estat d'assistència
(per exemple, **Assistència**, **Retard lleu**, **Retard greu**, **Falta**, **Falta justificada** —
el conjunt exacte i els seus colors els configura l'administració, vegeu el
[manual de l'administrador](../admin/attendance-status.md)). Fes clic al botó que correspongui a
l'estat de l'alumne en aquesta sessió — es desa a l'instant, sense necessitat de prémer cap botó de
Desar.

- El **Retard lleu** mai compta com a falta i no notifica la família. El **Retard greu** compta
  com a falta i notifica la família, exactament igual que una Falta — fes-lo servir per a un
  retard prou greu com per merèixer el mateix tractament que una sessió no assistida.

- Una icona d'escut al costat del nom de l'alumne indica que la seva absència ja està
  **justificada** (una justificació aprovada o una previsió cobreix aquesta sessió) — el seu estat
  i les notes queden bloquejats, ja que és la justificació la que ho decideix. L'única excepció: si l'alumne ha vingut a classe, pots canviar la línia entre **Assistència**, **Retard lleu**, **Retard greu** i **Falta justificada**; només la **Falta** normal continua bloquejada. En deixar la falta justificada, un avís et demana confirmar-ho, el tutor de l'alumne ho veu al seu resum diari i la línia mostra una marca de verificació. Per tornar enrere, clica de nou **Falta justificada**: la justificació i les seves notes no s'havien perdut.
- El botó **Falta justificada** no es pot clicar si el centre no ho permet: només el tutor de
  l'alumne justifica una falta, registrant-ne una justificació. Passa-hi el ratolí per sobre per
  veure'n el motiu. Marca l'alumne com a **Falta** i la justificació del tutor la convertirà en
  Falta justificada.
- Fes servir el desplegable d'**ordenació** (a dalt a la dreta) per reordenar la llista per cognom
  o nom, ascendent o descendent.
- El número davant de cada alumne és la seva posició a la llista, segons l'ordre que hagis triat. Els
  alumnes trets de la llista no en tenen, de manera que l'últim número et diu quants n'hi ha d'haver
  a classe. També et serveix per triar algú a l'atzar: pensa un número i busca'l a la llista.
- Fes clic al nom d'un alumne per obrir-ne la fitxa en una pestanya nova; la llista continua oberta a
  la seva.
- Passa el ratolí per sobre de la foto d'un alumne per veure-la ampliada, amb el nom a sota; es
  tanca quan apartes el ratolí. En una tauleta o pantalla tàctil, toca la foto per ampliar-la i
  torna-la a tocar per tancar-la.

![Sessió actual amb els botons d'estat, una nota i un alumne amb absència justificada (escut), un de justificat que ha vingut a classe (marca de verificació) i un de tret de la llista (última fila)](../../assets/teachers/passlist-01-assistencia-actual.png)

---

## Afegir notes

Fes clic a la icona del llapis a la fila d'un alumne per obrir un petit diàleg de notes, escriu el
que calgui per a aquesta sessió i fes clic a **Desar**. Una previsualització breu de la nota
apareix directament a la fila. Aquesta opció està desactivada quan l'absència és justificada, igual
que els botons d'estat.

---

## Posar un strike

Si el comportament d'un alumne durant la sessió cal deixar-lo constatat, fes clic a la icona
d'strike (⚠) a la seva fila — consulta el [manual de strikes](strike.md) per al flux complet
(motiu, casella de "expulsat de classe", què passa després d'enviar-lo).

---

## Treure un alumne de la llista

De vegades un alumne no ha d'assistir a una sessió concreta, per exemple un examen que només fa
una part del grup. En lloc de marcar-lo com a present o absent, fes clic a la icona de treure (una
persona amb una creu) al final de la seva fila i confirma (mira l'última fila de la captura de "Marcar l'assistència"). La fila es queda a la llista, en gris i
amb els botons bloquejats, i l'alumne **no compta ni com a assistència ni com a absència**: queda
fora dels informes i dels percentatges d'assistència, i no s'avisa la família.

- Si ja l'havies marcat absent i la família encara **no** havia rebut l'avís, l'avís s'anul·la. Si
  ja s'havia enviat, la família rep el correu de rectificació habitual indicant que l'alumne no
  havia d'assistir.
- Si la matèria continua a la franja següent (doble període), l'alumne també queda tret de la
  llista en aquella sessió.
- T'has equivocat? Fes clic a la icona de restaurar (una fletxa corbada) a la fila en gris i
  l'alumne torna a la llista amb l'estat que tenia.
- No es pot treure un alumne que ha rebut un strike en aquella sessió: era a classe.

### Alumnes que l'EMS treu sol

Un alumne també pot sortir ja tret de la llista quan comences la sessió, amb el motiu sota el nom
(a la captura de "Marcar l'assistència", la fila de *Laia Exemple*):

- **No ha d'assistir: baixa prevista**: el seu tutor/a ha marcat que deixarà el centre mentre es
  tramita la baixa (vegeu [Baixa prevista d'un alumne](../tutors/withdrawal-expected.md)).
- **No ha d'assistir: convalidació en tràmit**: ha demanat convalidar aquest mòdul i ha triat no
  assistir-hi mentre es resol.
- **No ha d'assistir: inassistència col·lectiva**: s'ha sumat a la inassistència col·lectiva del seu grup d'aquell dia. Si és menor
  d'edat i la seva família no ha dit que hi està d'acord, l'etiqueta ho diu: la família rep l'avís d'aquesta classe,
  a títol informatiu.

Tampoc no compten ni com a assistència ni com a falta. Si l'alumne es presenta igualment, fes clic a
la icona de restaurar i marca'l com a qualsevol altre. Si l'has restaurat per error, torna'l a treure:
recupera el seu motiu. Si la baixa prevista es reverteix, o el mòdul
no es convalida, aquestes sessions passen a ser faltes. Rebràs un avís de tots dos casos al teu
[resum diari](daily-summary.md).

---

## Mode guàrdia

Canvia el selector de mode a **Guàrdia** quan cobreixis una classe que no és la teva (una
substitució). Mostra, només per al dia d'avui:

- Sessions que altres docents ja han iniciat (sense incloure les teves, ja que aquestes ja surten a
  **Actual**/**Manual**).
- Franges de l'horari d'altres docents que encara no s'han convertit en sessió — tria'n una i fes
  clic a **Iniciar sessió**, igual que en mode normal.

![Mode Guàrdia, mostrant una franja d'una companya encara no iniciada](../../assets/teachers/passlist-02-mode-guarida.png)

**Si l'horari de guàrdies t'envia a una classe** (n'ets el docent de guàrdia, o el suport, aquella
hora), no cal que canviïs de mode: la classe apareix a **Actual** a la seva hora, com les teves, i
d'allà l'inicies i passes llista. Només s'ofereixen les hores a les quals t'han enviat, no la resta
de classes del grup.

Marcar estats, afegir notes i posar strikes funciona exactament igual que a les teves pròpies
sessions. El botó **Eliminar sessió** no està disponible en mode Guàrdia — només el docent titular
de la franja (o un administrador) pot eliminar una sessió coberta en guàrdia.

En una classe que no és teva només pots passar llista i fer canvis **el mateix dia**. Si després consultes des de
**Manual** una classe que vas cobrir i que va començar una altra persona, la veuràs, però no la
podràs modificar: demana-ho al seu professor o al tutor de l'alumne.

---

## Fitxatge d'entrada automàtic

Si el centre ho té activat, iniciar una sessió també et fitxa l'entrada automàticament, sempre que
avui encara no hagis fitxat i estiguis passant llista **dins del teu horari laboral**. Si passes
llista fora d'horari (des de casa, abans que comenci la teva jornada), l'assistència es registra
igualment, però no se't fitxa l'entrada. Quan marxis, fitxa la sortida al quiosc com sempre.

---

## Eliminar una sessió

Si has iniciat una sessió per error, selecciona-la i fes clic a **Eliminar sessió** a la capçalera,
i confirma. No està disponible en mode Guàrdia, i elimina definitivament la sessió i tots els
estats/notes que s'hi han registrat — no es pot desfer.

---

## Consultar sessions anteriors

**Assistència de l'alumnat → Historial** llista totes les sessions passades, de més recent a més
antiga — per defecte mostra les de tothom, no només les teves; fes servir el filtre **Mostra només
les meves** per acotar-lo, o el filtre **Arxivades** per veure sessions que ja no compten (per
exemple, perquè l'horari subjacent es va arxivar en una transició de curs). Obrir una sessió aquí
és de només lectura: pots revisar qui va quedar marcat amb quin estat, les notes i, per alumne,
quants strikes es van posar durant aquella sessió, amb un botó per veure'n el detall complet. Des d'aquí no es pot eliminar cap sessió (només
l'administrador): elimina les teves amb **Eliminar sessió** a la pantalla de passar llista.

> Si necessites canviar alguna cosa d'una sessió passada, en lloc de només consultar-la, torna a
> **Actual** en mode **Manual** i selecciona aquella sessió des del selector — la llista de
> l'Historial no permet editar.

Els alumnes que s'han tret de la llista d'una sessió també hi apareixen, al final, en gris i ratllats, amb
**No ha d'assistir** en lloc d'un estat: no compten ni com a assistència ni com a falta.

---

## Per a Administradors

Un administrador que no és docent veu totes les sessions i franges del dia, no només les seves, i
pot iniciar el pas de llista de qualsevol franja en nom del seu docent: la sessió queda a nom
d'aquest docent i no es fa cap fitxatge automàtic.

Per la resta, és la mateixa pantalla que fa servir un docent — el que
en determina el contingut és pura configuració, coberta als manuals de l'Administrador:

- [Horaris dels docents i marcs horaris](../admin/working-schedules.md) configura els horaris que
  generen les franges previstes i les sessions que es mostren aquí.
- [Estats d'assistència: gestionar les opcions de passar llista](../admin/attendance-status.md)
  configura els mateixos botons d'estat (quins existeixen, el seu ordre i colors).

---

[← Tornar als manuals de Docents](index.md)
