[Català](survey.md) | [Castellano](../../es/admin/survey.md) | [English](../../en/admin/survey.md)

---

# Enquestes: integració amb LimeSurvey

**Rol necessari:** Administrador, coordinador de qualitat o membre de la comissió de qualitat (vegeu [Visibilitat](#visibilitat-qui-veu-quines-enquestes) més avall per a la diferència)

---

## Què és una enquesta

La funcionalitat d'**Enquestes** de l'EMS (**Comunicacions → Enquestes**) genera i gestiona
qüestionaris de LimeSurvey per a alumnes, docents o personal PAS — enquestes d'avaluació/
satisfacció enviades i seguides sense sortir de l'EMS. No s'ha de confondre amb l'app nativa
de Surveys d'Odoo, que en aquesta instal·lació està amagada.

---

## El cicle de vida d'una enquesta

Una enquesta passa per una seqüència fixa d'estats a mesura que hi treballeu:

1. **Esborrany** — definiu el **Títol**, la **Descripció**, l'**Objectiu** (Alumnes / Docents /
   PAS) i els seus **Blocs** de contingut (les preguntes/seccions, com a plantilles separades
   per tabuladors).
2. **Calcular destinataris** — l'EMS determina qui ha de rebre l'enquesta (filtrat per Nivell/
   Estudi/Grup, o per regles especials per assignatura/pràctiques en blocs individuals) i
   construeix la llista de **Destinataris**, cadascun amb la seva pròpia foto fixa de matrícula.
   Per treure algú de l'enquesta, useu la paperera de la seva fila a **Destinataris**: si ja s'havia
   pujat, també se'l treu del LimeSurvey. Podeu treure els destinataris de les enquestes que heu creat.
3. **Pujar** — l'enquesta i els seus destinataris es creen al mateix LimeSurvey mitjançant la
   seva API.
4. **Obrir** — l'enquesta queda activa; els destinataris poden respondre. Utilitzeu
   **Recordar** per reenviar la invitació a qui encara no hagi respost.
5. **Tancar** — deixa d'acceptar respostes.
6. **Descarregar** — porta les dades de resposta de tornada a l'EMS com a CSV, llestes per a
   l'anàlisi (per exemple, a Metabase).

![Una enquesta en esborrany, amb la barra d'estats del cicle de vida i el botó Calcular destinataris](../../assets/admin/admin-survey-form.png)

Podeu tornar una enquesta pujada/calculada a **Esborrany** (recalculant els destinataris des de
zero) en qualsevol moment abans de tancar-la.

---

## Visibilitat: qui veu quines enquestes

Tothom amb accés a Enquestes (administradors, coordinador i membres de la comissió de qualitat) veu totes
les enquestes de tot el centre, però la llista sempre s'obre filtrada amb **"Mostra només les
meves"** per defecte (una etiqueta a la barra de cerca), de manera que dia a dia tothom treballa
còmodament només amb les seves. Si traieu aquest filtre veureu totes les enquestes de tot el
centre, per quan necessiteu revisar la feina d'algú altre.

- Els **Administradors** poden gestionar completament qualsevol enquesta independentment del
  filtre — només afecta què es **mostra** per defecte, no què poden fer.
- El **coordinador de qualitat** i els **membres de la comissió de qualitat** només poden
  **crear, editar o eliminar les enquestes que ells mateixos hagin creat**: l'enquesta d'una
  altra persona s'obre en mode només lectura fins i tot amb el filtre tret.

Si el vostre compte no està vinculat a cap docent i preferiu no veure mai marcat "Mostra només
les meves", traieu-lo un cop i utilitzeu **Favorits → Desar cerca actual** a la barra de cerca,
marcant **Filtre per defecte** — l'Odoo ho recordarà des d'aleshores per a aquest usuari.

---

## Eliminar una enquesta

- Una enquesta es pot eliminar mentre estigui en estat **Esborrany**, **Destinataris
  calculats**, o **Tancada**.
- Eliminar una enquesta **Tancada** també l'elimina de manera permanent de LimeSurvey — si les
  dades de resposta encara no s'han descarregat, es perden per sempre. L'EMS demana
  confirmació abans de fer-ho.
- Una enquesta que estigui **Pujada**, **Oberta**, o en un altre estat intermedi no es pot
  eliminar directament — cal tancar-la primer.

---

[← Tornar als manuals d'Administrador](index.md)
