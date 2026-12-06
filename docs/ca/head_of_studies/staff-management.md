[Català](staff-management.md) | [Castellano](../../es/head_of_studies/staff-management.md) | [English](../../en/head_of_studies/staff-management.md)

---

# Crear i editar professorat

La prefectura d'estudis, la prefectura d'estudis adjunta i la coordinació TAC poden crear fitxes noves de professorat i editar les existents, sense haver de passar per una persona administradora. Gestionen la fitxa del professorat sencera, incloses les pestanyes **Informació privada** i **Recursos Humans**.

**Càrrec necessari:** cap d'estudis, cap d'estudis adjunt, director/a o coordinador/a TAC

---

## Accés

Aneu a: **Comunitat Educativa → Professorat**

---

## Crear una fitxa de professorat

1. Aneu a **Comunitat Educativa → Professorat**.
2. Feu clic a **Nou**.
3. Deixeu **Tipus d'alta** a **Docent nominal**, i ompliu el nom i, a la columna de la dreta sota **Gestor**, el **Correu electrònic privat**. Aquest és obligatori, i l'apartat següent explica per què.
4. Feu clic a **Desa**. La resta de dades (categoria professional, departament, horari) es poden completar ara o més endavant.

En desar també es crea l'horari setmanal propi del professor o professora, precarregat a partir del marc horari del centre. No cal crear-lo a mà: obriu la pestanya **Horari** de la fitxa per ajustar-lo.

### Per què el correu personal és obligatori

És l'adreça on s'envien les credencials del compte de Google nou. Sense ella el compte corporatiu simplement no es crea: la fitxa es desa, però no passa res més i queda una nota a l'historial de missatges explicant què falta. Demaneu una adreça personal abans de crear la fitxa: no és cap formalitat, és l'única manera que la persona rebi la seva contrasenya. El camp surt dues vegades a la fitxa: a la pantalla principal, perquè res obligatori quedi amagat darrere d'una pestanya mentre la creeu, i al seu lloc habitual dins la pestanya **Informació privada**. És el mateix camp: si n'ompliu un, s'omple l'altre. Tampoc pot ser una adreça del domini del centre: EMS no la deixa desar, perquè també és l'adreça de recuperació del compte corporatiu.

---

## Crear una plaça pendent d'identificar

Quan una plaça ja té departament, horari, etc., però encara no hi ha ningú que la cobreixi, doneu-la d'alta com a plaça: no se li crea compte de Google ni usuari d'EMS.

1. Aneu a **Comunitat Educativa → Professorat** i feu clic a **Nou**.
2. Sota el nom, a **Tipus d'alta**, marqueu **Plaça pendent d'identificar**.
3. Ompliu el **Codi de plaça** (p. ex. `X1`). Dues places actives no poden tenir el mateix codi. Si més endavant un fitxer d'horaris porta aquest mateix codi, l'horari s'importa a aquesta fitxa.
4. Si voleu, feu servir el **Nom** per descriure la plaça (p. ex. "Plaça mitja jornada AAI"); si el deixeu en blanc, la fitxa pren el codi de plaça com a nom. No es demana correu personal.
5. Feu clic a **Desa**. La fitxa mostra la cinta **Pendent d'identificar**.

![Fitxa de professorat donada d'alta com a plaça: Tipus d'alta a Plaça pendent d'identificar, amb el seu codi de plaça](../../assets/head_of_studies/hos-staff-management-vacancy.png)

### Quan es cobreix la plaça

1. Obriu la fitxa de la plaça.
2. A **Tipus d'alta**, marqueu **Docent nominal**.

![La plaça passada a Docent nominal: apareixen el Correu electrònic privat i el nom d'usuari de Google suggerit](../../assets/head_of_studies/hos-staff-management-vacancy-identify.png)

3. Substituïu el **Nom** pel nom real de la persona i ompliu el seu **Correu electrònic privat**.
4. Feu clic a **Desa**. En pocs moments es creen automàticament el compte de Google i l'usuari d'EMS, la cinta desapareix i l'historial de missatges de la fitxa recull el codi de plaça que tenia. L'horari, les assignatures i les llistes d'assistència es mantenen. Mentre es crea el compte, la fitxa mostra un avís i, en acabar, es refresca sola i mostra el correu corporatiu.

Un cop desada com a docent nominal, la fitxa ja no mostra **Tipus d'alta**: no es pot tornar a convertir en plaça.

Si la persona ja té un compte corporatiu (per exemple, en una altra fitxa), marqueu **Docent nominal**, activeu **Assignar correu corporatiu manualment** i escriviu el seu correu corporatiu: no es crea cap compte nou. Després, feu servir **Crear usuari EMS** al menú **Accions**.

---

## Editar una fitxa de professorat

1. Aneu a **Comunitat Educativa → Professorat** i obriu la fitxa.
2. Canvieu el que calgui i feu clic a **Desa** (o marxeu de la pantalla, l'Odoo desa automàticament).

---

## Document d'identitat i número de la Seguretat Social

La pestanya **Informació privada** de la fitxa d'un docent comença amb un grup **Identificació** amb el **Document d'identitat** (DNI/NIE) i el **Núm. de la Seguretat Social**. Vosaltres, l'adjunt/a, el director i el coordinador TAC els podeu editar a les fitxes del professorat; la Secretaria els manté al dia per a tot el personal, PAS inclòs.

El Cap de departament i el Cap de seminari d'un docent també poden veure aquests dos camps, només de lectura, a les fitxes del personal del seu propi departament (només la seva pròpia cadena de comandament, no la d'altres departaments). Per a ells la pestanya només mostra el grup **Identificació**: la resta de la informació privada queda amagada.

---

## Crear el compte corporatiu de Google

Quan deseu la fitxa d'un professor nou amb el nom i el correu personal, el compte corporatiu es crea automàticament en pocs moments: no cal prémer res.

Les accions que gestionen el compte corporatiu són a dalt de la fitxa, agrupades al menú **Accions** quan n'hi ha més d'una. Quines apareixen depèn de l'estat del compte:

| Botó | Quan apareix | Què fa |
|------|--------------|--------|
| **Crea el compte de Google** | El professorat no té compte corporatiu i no se n'està creant cap | Crea el compte de Google Workspace i l'usuari d'EMS en un sol pas. Només cal si no s'ha pogut crear automàticament. Si el compte va quedar creat a Google, però la fitxa no mostra el correu, el recupera en lloc de crear-ne un altre. |
| **Crea l'usuari d'EMS** | El correu corporatiu ja existeix, però no hi ha cap usuari d'EMS vinculat | Només vincula o crea l'usuari d'EMS, no toca res de Google |
| **Suspèn el compte de Google** | El compte és actiu | El suspèn (per exemple, quan la persona deixa el centre) |
| **Reactiva el compte de Google** | El compte està suspès | El torna a activar |
| **Restablir la contrasenya de Google** | El compte existeix i no està suspès | Assigna al compte una contrasenya temporal nova, que cal canviar en el primer inici de sessió, i lliura credencials noves (vegeu més avall). Per a qui ha oblidat la contrasenya |

![El menú Accions d'una fitxa de professorat sense compte encara, amb Crear compte de Google](../../assets/head_of_studies/hos-staff-management-create-account.png)

Quan el compte es crea, o se'n restableix la contrasenya, les credencials viatgen per dues vies: es desa un PDF a la fitxa, al bloc **Compte de Google** de la pestanya **Recursos Humans**, i s'envia un correu amb la contrasenya a l'adreça personal. La fitxa només conserva l'últim PDF, i només el veuen els rols que gestionen el compte. Si el compte no es pot crear perquè falten dades obligatòries, es publica una nota a l'historial de missatges de la fitxa que indica exactament quins camps falten.

---

## Imprimir les declaracions horàries

La declaració horària oficial del Departament de cada docent ("Horari professor/a"), a punt per signar: a **Comunitat Educativa → Professors**, passeu a la vista de llista, seleccioneu els docents i trieu **Imprimeix → Declaració horària** (una pàgina per docent), o obriu un docent i trieu **Accions → Imprimeix la declaració horària**. A [Imprimir la declaració horària oficial](../admin/working-schedules.md#imprimir-la-declaració-horària-oficial) teniu què conté cada pàgina i com s'omple el quadre resum.

Les hores d'un bloc d'*Atenció a l'alumnat* compten a la fila del seu nivell o a la fila de tutoria d'aquest nivell segons el nivell i el tipus d'atenció indicats a la seva targeta: vegeu [Horaris dels docents i marcs horaris](../admin/working-schedules.md).

![El menú Imprimeix de la llista de professors, amb dos docents seleccionats i Declaració horària](../../assets/head_of_studies/hos-declaracio-horaria-llista.png)

![La fitxa d'un docent amb el desplegable Accions obert: Imprimeix la declaració horària](../../assets/head_of_studies/hos-declaracio-horaria-accions.png)

La declaració dels grups funciona igual: a **Comunitat Educativa → Grups**, passeu a la vista de llista, seleccioneu els grups principals i trieu **Imprimeix → Declaració horària** (una pàgina cadascun), o obriu un grup i trieu **Accions → Imprimeix la declaració horària**. A [Imprimir la declaració horària oficial](../admin/working-schedules.md#imprimir-la-declaració-horària-oficial) teniu què contenen les pàgines.

## Registrar una substitució

Quan un docent és substituït mentre és absent, registreu-ho a la fitxa del **substitut**, perquè l'EMS sàpiga qui substitueix qui:

1. Aneu a **Comunitat Educativa → Professorat** i obriu la fitxa del substitut.
2. A la pestanya **Ensenyament**, a **Substitució**, trieu el docent substituït a **Substitut de**. L'EMS us avisa que es reemplaçarà l'horari del substitut.
3. Feu clic a **Desa**.

![La fitxa d'un substitut: la cinta Substitut i, a la pestanya Ensenyament, a qui substitueix](../../assets/head_of_studies/hos-substitucio.png)

A partir d'aquest moment, i fins que s'acabi la substitució:

- **Horari:** l'horari del substitut passa a ser una còpia de l'horari del docent substituït, amb les classes i les guàrdies. La còpia es fa una sola vegada: si després canvia l'horari del docent substituït, modifiqueu també el del substitut.
- **Cinta:** la fitxa del substitut mostra la cinta **Substitut** i la del docent substituït, la cinta **Substituït**, amb el nom del substitut a **Substituït per** (pestanya Ensenyament).
- **Tauler de guàrdies:** el docent substituït ja no hi apareix. Les seves classes i guàrdies (lavabos, pati...) són del substitut, de manera que no cal cobrir-les.
- **Què veu el substitut:** el mateix que el docent substituït com a docent i com a tutor: l'alumnat del seu grup de tutoria i les seves incidències d'assistència, els seus passis de llista i les seves notes. Els avisos i les tasques de tutoria també arriben al substitut.
- **Què continua sent del docent substituït:** les seves absències, fitxatges i declaracions de vaga, i els seus rols (el substitut d'un cap de departament no esdevé cap de departament).

**Quan el docent substituït torna**, arxiveu el substitut, com qualsevol docent que deixa el centre. Això acaba la substitució: el seu horari s'arxiva amb ell (els passis de llista que ha fet conserven l'historial), el docent substituït torna a aparèixer al tauler de guàrdies i el substitut deixa de tenir accés a les seves dades. La seva fitxa arxivada continua mostrant a qui va substituir. Si més endavant torna al centre, desarxivar-lo no reprèn la substitució antiga: **Substitut de** i el seu horari queden buits, a punt per a una de nova.

Si buideu a mà el camp **Substitut de**, només es desfà la substitució (feu-ho si us heu equivocat de docent): l'horari copiat es queda tal com està, així que ajusteu-lo a la pestanya **Horari** o trieu el docent correcte, cosa que en torna a copiar l'horari.

Si el substitut també és substituït, a la fitxa del nou substitut, trieu el primer al camp **Substitut de**: també actua com el docent original.

---

## Què no podeu fer

Hi ha dos límits deliberats, i l'Odoo rebutjarà l'operació si ho proveu:

- **No podeu esborrar una fitxa de personal.** Esborrar està reservat a l'administració. Si una persona deixa el centre, no esborreu la seva fitxa: suspeneu-li el compte de Google i arxiveu la fitxa, així se'n conserva l'historial.
- **No podeu editar fitxes del Personal d'Administració i Serveis (PAS).** Les podeu consultar — i, com que ara teniu els permisos de recursos humans, també la seva informació privada — però l'edició i la creació queden restringides al personal docent. Les fitxes del PAS les gestiona la secretaria.

---

## Qui més ho pot fer

Crear i editar professorat també està disponible per a la direcció (que hereta els permisos de la prefectura d'estudis) i per a l'administració, que a més pot esborrar fitxes i gestionar el PAS. Vegeu [Càrrecs del professorat i nivells de permisos](../admin/teacher-roles.md) per veure l'escala completa de permisos i com s'assigna el càrrec de coordinació TAC.

---

[← Torna a l'índex de Prefectura d'Estudis](index.md)
