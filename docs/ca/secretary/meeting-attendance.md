[Català](meeting-attendance.md) | [Castellano](../../es/secretary/meeting-attendance.md) | [English](../../en/secretary/meeting-attendance.md)

---

# Assistència a reunions amb la targeta NFC

Confirma qui assisteix a una reunió (claustre, reunió de departament, formació) amb un lector NFC a l'entrada: cada persona passa la mateixa targeta que fa servir per fitxar.

**Rol necessari:** Secretaria, cap d'estudis, Direcció o administració acadèmica.

---

## Preparar la reunió

Navega a **Reunions → Assistència** i fes clic a **Nou**.

![Formulari d'una reunió en esborrany](../../assets/secretary/meeting-presence-new.png)

1. Escriu el nom de la reunió (1).
2. A **Comença** i **Durada** (2) indica quan comença la reunió i quant dura (per defecte, 2 hores). El camp **Acaba** es calcula sol; també el pots escriure tu i la durada s'ajusta.
3. A **Convocant** (3) apareixes tu. Si crees la reunió en nom d'una altra persona, tria-la. A **Gestors** afegeix, si cal, altres persones que també hagin de poder obrir el quiosc (vegeu «Pàgina de reunions»).
4. A **Qui es convoca** (4) tria **Tot el professorat**, **Tot el personal**, **Un departament** (inclou els departaments que en depenen), **Un grup de treball**, **L'equip docent d'un grup** (el professorat del grup i el seu tutor) o **Triat a mà**. Si tries un departament, un grup de treball o un grup, selecciona'l.
5. A **Idioma del quiosc** (5) tria l'idioma de la pantalla de l'entrada.
6. Si cal, omple la sala i el curs.
7. Desa. La pestanya **Persones** (6) es carrega amb les persones convocades.

Per afegir algú a la llista, fes clic a **Afegir una línia** i tria'l. Per treure'n, fes clic a la paperera de la seva fila. Si canvies **Qui es convoca** després de desar, fes clic a **Carrega les persones convocades**: només s'hi afegeixen les que falten.

---

## El dia de la reunió

1. Connecta el lector NFC (USB) a l'ordinador de l'entrada.
2. Obre la reunió i fes clic a **Comença l'assistència**.
3. Fes clic a **Obre el quiosc**. S'obre una pestanya nova amb la pantalla de l'entrada.
4. Prem **F11** per posar-la a pantalla completa i deixa-la oberta.
5. Cada persona passa la targeta pel lector.

![Reunió oberta](../../assets/secretary/meeting-presence-form.png)

Per obrir el quiosc en un altre ordinador, copia l'**Enllaç del quiosc** (1) i enganxa'l al navegador: no cal iniciar sessió.

El quiosc accepta targetes des de l'hora **Comença** fins a l'hora **Acaba** de la reunió. Per obrir-lo abans, omple **Minuts d'antelació del quiosc** (fins a 60), o deixa que ho triï qui porta la reunió a la pàgina de reunions (vegeu «Pàgina de reunions»). Fins que s'obre mostra l'hora a què s'obrirà, per exemple «L'assistència s'obre a les 16:45», i quan la reunió ha acabat, «L'assistència està tancada», sense que calgui recarregar la pantalla: s'activa i es tanca sola. Per allargar la reunió, augmenta la **Durada** o l'hora d'**Acaba**.

Cada lectura mostra el nom de la persona amb un color:

| Color | Missatge | Vol dir |
|-------|----------|---------|
| Verd | Assistència registrada | Convocada i registrada. |
| Blau | Ja registrat | Ja havia passat la targeta. |
| Taronja | Registrat, però no és a la llista de convocats | Registrada, però no estava convocada. |
| Vermell | Targeta desconeguda | La targeta no correspon a cap empleat. |
| Gris | L'assistència s'obre a les… / L'assistència està tancada | Fora de l'horari, no s'accepten targetes. |

![Pantalla del quiosc](../../assets/secretary/meeting-presence-kiosk-ok.png)

La pantalla té tres zones:

- **Esquerra, Persones convocades**: les que encara no s'han registrat.
- **Centre**: el resultat de l'última lectura.
- **Dreta, Assistents**: les que ja s'han registrat, amb l'hora; la darrera persona, al capdamunt.

Els noms s'ajusten sols a l'espai: amb poca gent es veuen grans i amb molta es veuen més petits i en diverses columnes, de manera que no cal desplaçar-se mai. A les llistes els noms surten sense l'últim cognom (per exemple, «Ada Alsina» per a «Ada Alsina Pla»); la targeta del centre en mostra el nom complet. Quan algú passa la targeta, passa de l'esquerra a la dreta. Qui hagi passat la targeta sense estar convocat surt als Assistents amb l'avís «(no convocat)». Les persones marcades com a **Justificat** no surten a cap llista.

Qui tingui l'enllaç del quiosc veu aquests noms: no el comparteixis fora de la reunió.

Si una targeta no es llegeix o algú no la porta, marca'l a mà (vegeu «Marcar una persona a mà»).

Mentre la reunió és oberta, el **Resum** del formulari i la llista **Persones** mostren qui ha passat la targeta (recarrega la pàgina per actualitzar-los).

---

## Pàgina de reunions

Els ordinadors amb lector NFC que serveixen per a diverses reunions poden tenir sempre oberta la pàgina de reunions, que no demana iniciar sessió: `https://ems.elpuig.xeill.net/ems/meetings` (a la vostra instal·lació, l'adreça d'EMS seguida de `/ems/meetings`). Deixa-la com a pàgina d'inici del navegador, a pantalla completa (**F11**).

1. Passa la targeta pel lector. Apareixen les reunions que pots obrir avui. Si només en tens una, es tria directament.
2. Fes clic a la reunió. Si l'assistència ja ha començat, s'obre el seu quiosc.
3. Si encara no ha començat, la pàgina et pregunta quan ha de començar:
   - **Ara mateix** (1): el quiosc accepta targetes des d'aquest moment.
   - O quants **minuts abans de l'inici** (2) s'obre, d'1 a 60 (se n'ofereixen 15). La pàgina mostra l'hora a què s'obrirà (3); fes clic a **D'acord**.

   S'obre el quiosc i, fins que arriba l'hora, diu quan començarà a acceptar targetes.
4. Si ets a la llista de convocats, quedes marcat com a present en el moment de respondre, encara que el quiosc s'obri més tard.
5. Quan acabi, fes clic a **Reunions**, a dalt a la dreta del quiosc, per tornar a la pàgina de reunions.

![Pàgina de reunions després de passar la targeta](../../assets/secretary/meeting-presence-hub.png)

![La pàgina de reunions pregunta quan s'obre el quiosc](../../assets/secretary/meeting-presence-hub-ask.png)

![Quiosc esperant l'hora d'obrir-se](../../assets/secretary/meeting-presence-kiosk-waiting.png)

Per canviar l'hora d'obertura, torna a passar la targeta abans que arribi: torna a sortir la pregunta amb els minuts que havies triat. Si ningú no tria res, el quiosc s'obre a l'hora **Comença** de la reunió.

Surten les reunions amb l'assistència començada (**Comença l'assistència** a la reunió, o l'inici de la reunió a la seva acta) i que encara no han acabat, amb l'horari, la sala i si estan **En procés** o **Encara no ha començat**. Si ningú no tria cap reunió, la llista s'esborra al cap de 30 segons; la pregunta, al cap d'un minut sense resposta.

Cada persona veu les reunions:

- que ha convocat (camp **Convocant**) o de les quals és **Gestor**;
- que han convocat les persones que té per sota: un cap de departament o de seminari, les de la seva gent; el cap d'estudis o l'adjunt, les de tota la seva àrea;
- la directora, totes.

---

## Persones amb una absència

Qui té una absència o una sol·licitud d'absència (aprovada o pendent d'aprovar) el dia i a l'hora de la reunió apareix com a **Justificat**, amb la nota «Té una absència». El motiu no es mostra mai. L'EMS ho comprova quan es carreguen les persones, quan canvia la data o l'hora de la reunió i de nou quan s'obre i es tanca l'assistència:

- Si l'absència es cancel·la o es rebutja abans de tancar, la persona torna a **Pendent**.
- Si ve igualment i passa la targeta, queda com a **Present**.
- Un estat que canviïs a mà es queda tal com el deixes.

---

## Marcar una persona a mà

A la pestanya **Persones**, canvia la columna **Estat** de la fila:

- **Present**: per a qui assisteix, però no porta la targeta.
- **Justificat**: per a qui ha avisat que no assistirà. Escriu el motiu a **Notes**.
- **Pendent**: per desfer una marca errònia.

---

## Tancar la reunió

1. Fes clic a **Tanca l'assistència** i confirma. Qui no ha passat la targeta queda com a **Absent**; les persones **Justificades** es mantenen.
2. Fes clic a **Imprimeix** per obtenir el PDF amb les persones presents (amb l'hora), les justificades i les absents.

Per corregir alguna cosa un cop tancada, fes clic a **Reobrir**.

---

## Llista de reunions

**Reunions → Assistència** mostra les reunions del curs actual, amb el nombre de persones convocades i presents.

![Llista de reunions](../../assets/secretary/meeting-presence-list.png)

---

[← Tornar a l'índex de Secretaria](index.md)
