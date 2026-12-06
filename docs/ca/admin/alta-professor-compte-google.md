[Català](alta-professor-compte-google.md) | [Castellano](../../es/admin/alta-professor-compte-google.md) | [English](../../en/admin/alta-professor-compte-google.md)

---

# Alta d'un professor i creació del compte de correu corporatiu (Google Workspace)

Aquesta guia explica com donar d'alta un professor o membre del **PAS** (Personal d'Administració i Serveis) i com es genera automàticament el seu compte de correu corporatiu de Google Workspace.

**Rol necessari:** Administrador o Recursos Humans

---

## Índex

1. [Accés](#accés)
2. [Pas 1 — Crear el registre del professor](#pas-1--crear-el-registre-del-professor)
3. [Pas 2 — Omplir les dades bàsiques](#pas-2--omplir-les-dades-bàsiques)
4. [Pas 3 — Omplir el correu electrònic privat](#pas-3--omplir-el-correu-electrònic-privat)
5. [Què passa després](#què-passa-després)
6. [Casos especials](#casos-especials)

---

## Accés

**Comunitat Educativa → Professors**

---

## Pas 1 — Crear el registre del professor

Al menú superior, feu clic a **Professors (1)** i, a continuació, al botó **Nou (2)** per obrir el formulari d'alta.

![Menú Professors i botó Nou](../../assets/admin/alta-professor-01-menu-nou.png)

---

## Pas 2 — Omplir les dades bàsiques

Al formulari d'alta:

1. Escriviu el **Nom del professor/a (1)**.
2. Ompliu les dades laborals a **Departament / Categoria professional (2)**.
3. Opcionalment, indiqueu un **Nom d'usuari de Google suggerit (3)**: només la part abans del domini (p. ex. `jdoe`), que es mostra al costat de `@elpuig.xeill.net`. Si es deixa buit, el sistema en generarà un automàticament a partir del nom.

![Formulari d'alta amb nom, departament i usuari de Google suggerit](../../assets/admin/alta-professor-02-dades-formulari.png)

> El camp **Adreça electrònica de feina** es mostra en gris (no editable): és el correu corporatiu que es generarà automàticament (vegeu [Què passa després](#què-passa-després)).

---

## Pas 3 — Omplir el correu electrònic privat

Ompliu el camp **Correu electrònic privat (1)**, a la columna dreta de la pantalla principal, sota **Gestor** (el mateix camp també és a la pestanya **Informació privada**). Aquest correu electrònic personal serà on s'enviarà la contrasenya del nou correu electrònic del centre. Ha de ser una adreça realment personal: EMS no n'accepta cap del domini del centre.

![Formulari d'alta amb el camp de correu electrònic privat sota Gestor](../../assets/admin/alta-professor-03-correu-privat.png)

> **Important:** aquest camp de **Correu electrònic privat** és **obligatori** perquè es creï el compte de Google — el formulari no permet desar una fitxa **nova** de professor/PAS sense ell. A les fitxes creades abans d'aquesta regla pot faltar encara: en aquest cas no es crea cap compte automàticament i queda constància del motiu a l'historial de missatges de la fitxa.

> **Altres dades:** És important **emplenar la major quantitat de dades possibles** com el contacte d'emergència, telèfon personal, matrícula del cotxe ...

Un cop omplertes les dades, deseu la fitxa (Odoo la desa automàticament en canviar de pàgina, o feu clic al núvol de desar).

---

## Què passa després

En desar la fitxa, si totes les dades requerides hi són (nom i correu privat), el sistema crea automàticament el compte de Google Workspace en segon pla. Mentrestant, la fitxa mostra un avís i, quan el compte ja està creat, es refresca sola i mostra el correu corporatiu (si teniu canvis sense desar, no es refresca: deseu-los i torneu a carregar la pàgina).

![Fitxa del professor amb l'avís que el compte de Google s'està creant](../../assets/admin/alta-professor-04-compte-en-creacio.png)

En crear el compte:

- Assigna un correu corporatiu `@elpuig.xeill.net` (el nom d'usuari suggerit, o un de generat a partir del nom si no n'hi ha o ja està ocupat).
- Genera una contrasenya temporal (que caldrà canviar en el primer inici de sessió).
- **Crea automàticament l'usuari EMS del professor**, amb el correu corporatiu com a nom d'usuari i l'**inici de sessió amb Google ja connectat**: el professor entra a l'EMS amb el botó de Google, no necessita cap contrasenya separada i no s'envia cap correu de contrasenya. Els professors reben els permisos de *Professor*; el PAS rep un usuari intern bàsic (els seus permisos arriben amb els rols/càrrec).
- Envia les credencials per correu a l'adreça privada indicada al pas 3 (el missatge també explica com entrar a l'EMS).
- Desa un PDF amb les credencials a la fitxa del professor, al bloc **Compte de Google** de la pestanya **Recursos Humans**. Només el veuen els rols que gestionen el compte.

No cal prémer res més. Si faltava alguna dada obligatòria, completeu-la i deseu la fitxa: el compte es crea de la mateixa manera. El botó **Crear compte de Google**, a dalt de la fitxa, només apareix mentre el professor no té compte corporatiu i no se n'està creant cap (per exemple, si la creació automàtica ha fallat). En prémer-la s'inicia la creació, i en pocs moments el resultat apareix a l'historial de missatges de la fitxa.

---

## Casos especials

- **El professor ja tenia un correu corporatiu:** si el camp de correu de feina ja contenia una adreça `@elpuig.xeill.net`, el sistema l'adopta tal qual i no en crea un de nou. Si aquest professor encara no té usuari EMS, apareix l'opció **Crear usuari EMS** al menú **Accions** de la fitxa en lloc de **Crear compte de Google** — només crea/vincula l'usuari EMS, sense tocar el compte de Google.
- **El compte existeix a Google, però la fitxa no mostra el correu:** passa si la creació es va interrompre quan Google ja havia creat el compte. Trieu **Crear compte de Google** al menú **Accions**: EMS reconeix que és el compte d'aquesta persona (té el seu correu privat com a correu de recuperació i és a la unitat organitzativa del professorat o del PAS) i el vincula a la fitxa en lloc de crear-ne un altre. Si ningú no hi havia entrat encara, li posa una contrasenya temporal nova i envia les credencials; si ja s'havia fet servir, no li canvia la contrasenya.
- **El professor té un correu de feina d'un altre domini:** el sistema no el sobreescriu automàticament; es publica un avís a l'historial de missatges de la fitxa perquè es revisi manualment.
- **Assignació manual del correu:** el checkbox **Assignar correu corporatiu manualment**, a la fitxa del professor, permet que Recursos Humans introdueixi el correu de feina a mà, per a casos excepcionals. **Quan està marcat, el sistema no genera cap compte automàticament.** Un cop escrita una adreça corporativa, apareix el botó **Crear usuari EMS** per crear/vincular l'usuari EMS corresponent.
- **Corregir el nom:** si el nom del professor es va introduir malament, corregiu-lo a la fitxa i deseu. EMS actualitza tot sol, en segon pla, el nom del seu compte de Google (la primera paraula com a nom i la resta com a cognoms), de manera que el nom corregit és el que veuen els companys a Gmail, Classroom i la resta de Google. El seu usuari d'EMS agafa el nom nou a l'instant. L'historial de missatges de la fitxa en confirma el canvi. L'adreça de correu corporativa **no** canvia.
- **Baixa (arxivar la fitxa):** arxivar l'empleat **desactiva immediatament el seu usuari EMS**, de manera que ja no pot iniciar sessió. També s'arxiva el seu horari, de manera que deixa de sortir al tauler de guàrdies i als passis de llista; si desarxiveu l'empleat, recupera l'horari i els passis de llista tal com estaven. El compte de Google no se suspèn a l'instant: EMS li envia un correu (a l'adreça personal i a la corporativa) avisant-lo que el compte se suspendrà d'aquí a 30 dies, i mostra la data a la fitxa. Si el desarxiveu abans d'aquesta data, es restaura l'usuari EMS i s'anul·la la suspensió, i EMS li envia un correu per dir-li que el compte no es desactivarà. Si el compte ja s'havia suspès, en desarxivar-lo es reactiva i EMS li envia un correu per dir-li que torna a estar actiu. Per conservar el compte de Google encara que l'empleat continuï arxivat, trieu **Cancel·la la desactivació programada** al menú **Accions** de la fitxa. Per suspendre'l immediatament sense esperar, premeu **Suspèn el compte de Google**.
- **Una plaça que encara no cobreix ningú:** a **Tipus d'alta**, marqueu **Plaça pendent d'identificar** i ompliu el **Codi de plaça** (p. ex. `X1`) en lloc del correu personal. No tindrà compte de Google ni usuari d'EMS fins que s'identifiqui (vegeu [Crear i editar professorat](../head_of_studies/staff-management.md)).
- **La fitxa ja existia com a plaça "Pendent d'identificar":** si una importació d'horaris o el cap d'estudis la van crear abans de conèixer la persona (vegeu "Docents encara no contractats (pendents d'identificar)" a [Horaris de treball del professorat i marcs d'horari](working-schedules.md)), la fitxa ja té l'horari, les assignatures i les llistes d'assistència configurats — a **Tipus d'alta** marqueu **Docent nominal**, feu els **Pas 2** i **Pas 3** anteriors (substituir el nom provisional, omplir el correu personal) i deseu. El compte es crea automàticament, i això també fa desaparèixer l'etiqueta "Pendent d'identificar"; no cal refer res de l'horari ja importat.

- **El professor té usuari EMS, però no pot entrar amb Google:** si es perd la connexió entre l'usuari d'EMS i el seu compte de Google, Google accepta l'accés, però EMS respon *Accés denegat*, i no es resol restablint la contrasenya. Llavors apareix l'opció **Tornar a vincular l'accés amb Google** al menú **Accions** de la fitxa, al costat de **Suspendre el compte de Google**. En prémer-lo, es torna a demanar a Google l'identificador del compte i es restableix la connexió; el professor ja pot entrar. No canvia res més — ni el compte de Google, ni la contrasenya, ni el correu corporatiu — i no apareix mentre la connexió funciona.

- **El professor ha oblidat la contrasenya:** trieu **Restablir la contrasenya de Google** al menú **Accions** de la fitxa i confirmeu. El compte rep una contrasenya temporal nova, que cal canviar en el primer inici de sessió; les credencials noves s'envien al correu personal del professor i el PDF de la pestanya **Recursos Humans** se substitueix pel nou. Abans de restablir-la, comproveu que el correu personal és l'actual del professor: és on arriba la contrasenya.

---

[← Tornar a l'índex d'Administrador](index.md)
