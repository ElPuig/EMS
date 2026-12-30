[Català](equipment-loans.md) | [Castellano](../../es/admin/equipment-loans.md) | [English](../../en/admin/equipment-loans.md)

---

# Préstec de portàtils

Prestar un portàtil a un alumne o a una persona del personal, demanar que l'accepti, lliurar-lo i recuperar-lo.

**Qui ho fa servir:** la coordinació TAC, Direcció i prefectura d'estudis. Secretaria ho consulta tot sense canviar res.

| Pas | Qui el fa |
|-----|-----------|
| 1. Assignar el portàtil | Qui gestiona l'equipament |
| 2. Acceptar el préstec | La família, l'alumne major d'edat o la persona del personal |
| 3. Preparar el portàtil | La coordinació TAC |
| 4. Lliurar-lo | Qui gestiona l'equipament |
| 5. Registrar-ne la devolució | Qui gestiona l'equipament |

Els passos 2 i 3 es poden fer en qualsevol ordre. Sense tots dos, el portàtil no es pot lliurar.

---

## Abans de començar: activar el text del préstec

**Gestió acadèmica → Configuració → Formularis d'autorització**

1. Aplica el filtre **Arxivat** i obre **Préstec d'un portàtil del centre**.
2. Revisa'n el text i canvia el que calgui.
3. Fes clic a la roda dentada ⚙ → **Desarxivar**.
4. Fes el mateix amb el del personal.

Fins que el formulari no està actiu, no es pot demanar que s'accepti cap préstec.

---

## Prestar un portàtil

**Equipament → Préstecs → Préstecs → Nou**

1. Tria **Estudiant** o **Personal** i la persona.
2. Indica el portàtil. Pots llegir-ne l'etiqueta a dalt, amb un lector de codis, amb **Càmera** o amb **Foto**, o escriure'n el número de sèrie. També el pots triar al camp **Portàtil**, que només ofereix els **disponibles**.
3. Desa.
4. Fes clic a **Accions → Demana l'acceptació del préstec**. L'alumnat i les famílies reben un correu i responen al portal; el personal rep una tasca i respon a l'EMS.

![Préstec nou, amb el lector d'etiquetes](../../assets/admin/admin-equipment-loan-new.png)

![Préstec d'un portàtil](../../assets/admin/admin-equipment-loan-form.png)

- Si el portàtil que llegeixes està prestat, donat de baixa o sense registrar, l'EMS ho diu i no el posa al préstec.
- Un alumne només pot tenir un portàtil. Si una persona del personal ja en té un altre, l'EMS avisa, però ho permet.
- Un portàtil per a l'alumnat no es pot prestar al personal, ni al revés: canvia-ho abans a la seva fitxa, amb la nova adreça de VPN.
- Per insistir a qui no ha respost, fes servir **Accions → Torna a demanar l'acceptació**.
- La resposta t'arriba al resum diari.

---

## Prestar portàtils a tot un grup

**Equipament → Préstecs → Presta a un grup**

1. Tria el grup. Surten els alumnes que encara no tenen portàtil.
2. Assigna els portàtils de la manera que et vagi millor:
   - Fes clic a **Assigna automàticament**: l'EMS en reparteix un dels disponibles a cada alumne que no en té.
   - Llegeix les etiquetes una per una: cada portàtil s'assigna a l'alumne següent de la llista.
   - Tria'l a mà a la línia de cada alumne. Els que ja has triat no surten a les altres línies.
3. Deixa marcat **Demana l'acceptació ara** si vols que els arribi el correu de seguida.
4. Fes clic a **Presta**.

A dalt es veu quants alumnes no tenen portàtil i quants portàtils queden disponibles.

![Prestar portàtils a un grup](../../assets/admin/admin-equipment-loan-group.png)

---

## Preparar i lliurar

1. Baixa el fitxer per a Ansible: **Equipament → Configuració → Fitxer per a Ansible** (tots els pendents), o marca'n uns quants a **Equips per configurar** i fes clic a **Accions → Fitxer per a Ansible**.
   - Cada línia diu l'usuari que cal crear, el que cal esborrar i si el portàtil s'ha d'instal·lar o només canvia d'usuari.
   - Els que tenen res a la columna **Què li falta** no surten al fitxer: completa'n la fitxa (VPN, IP de Wi-Fi) o el correu corporatiu de la persona. Si la persona no en té, marca **Usuari convidat** a la fitxa del portàtil.
   - El fitxer no porta claus ni la contrasenya, només el seu resum xifrat. Els de l'usuari `convidat` surten sense.
   - Els portàtils en ús amb la contrasenya canviada també hi surten, amb **Només canvia la contrasenya**.
2. Quan el portàtil ja té l'usuari creat, fes clic a **Accions → Ja està configurat** al préstec, o marca'l a **Equips per configurar** i fes clic al mateix botó. L'EMS et demana confirmació.
3. El filtre **Per lliurar** mostra els que ja es poden donar.
4. Obre el préstec, fes clic a **Accions → Lliura** i llegeix l'etiqueta del portàtil. Si no és el d'aquest préstec, l'EMS t'ho diu.
5. Indica si va amb carregador i, si cal, en quin estat es lliura.

![Fitxer per a Ansible](../../assets/admin/admin-equipment-ansible.png)

![Lliurament d'un portàtil](../../assets/admin/admin-equipment-loan-deliver.png)

---

## La contrasenya del portàtil

L'EMS la genera quan baixes el fitxer per a Ansible. Per veure-la, obre el préstec i fes clic a **Accions → Mostra la contrasenya**.

![Contrasenya d'un portàtil](../../assets/admin/admin-equipment-password.png)

**Qui la pot veure:** qui gestiona l'equipament, el tutor de l'alumne i els seus superiors, i la persona que té el portàtil quan ja se li ha lliurat (l'alumne, al portal). La pestanya **Qui ha vist la contrasenya** diu qui l'ha consultada i quan.

Per canviar-la:

1. Fes clic a **Accions → Canvia la contrasenya**. Mentre el portàtil no la té, es mostren l'anterior i la nova.
2. Baixa el fitxer per a Ansible i executa'l. El filtre **Contrasenya per canviar** mostra els portàtils pendents.
3. Fes clic a **Accions → Ja està configurat**.

Els préstecs que has carregat com a ja lliurats no tenen contrasenya a l'EMS fins que la canvies.

---

## Registrar la devolució

1. Obre el préstec i fes clic a **Accions → Registra la devolució**.
2. Llegeix l'etiqueta del portàtil.
3. Indica on es guarda, si torna el carregador i si té desperfectes. L'EMS proposa el lloc on era abans del préstec.

Amb **Cal tornar-lo a configurar** marcat, el portàtil va a **Equips per configurar** abans de tornar-se a prestar; si ho desmarques, queda disponible de seguida. El préstec queda al seu historial.

---

## Si marxa del centre sense tornar-lo

La baixa o la graduació no s'aturen. El que encara no s'havia lliurat s'anul·la. Si té el portàtil, el préstec continua obert, surt al filtre **Per recuperar** i es crea la tasca **Recupereu el portàtil de...**, amb el nom i el número de sèrie. El préstec conserva el grup on era l'alumne.

Per triar qui rep aquesta tasca, obre l'[assignació de tasques](task-assignment.md) i busca **Recupereu el portàtil**. Si no hi ha ningú triat, la rep la coordinació TAC.

---

## Si el roben o es perd

[Dona de baixa el portàtil](equipment.md#donar-de-baixa-un-portàtil) amb el motiu **Robat** o **Perdut**: el préstec es tanca sol. Amb qualsevol altre motiu, registra'n abans la devolució.

---

## Quan un alumne fa 18 anys

L'EMS li demana que accepti ell mateix el préstec. Mentrestant, conserva el portàtil. La resposta de la família es manté al préstec.

---

## Carregar els préstecs que ja teniu

1. Importa abans els portàtils (vegeu [Inventari de portàtils](equipment.md)).
2. A la llista de préstecs, fes clic a la roda dentada ⚙ → **Importa registres** i descarrega la **Plantilla per als préstecs actuals**.
3. Omple una fila per préstec: el número de sèrie, l'IDALU de l'alumne (o el correu corporatiu, també per al personal), la data i `1` a `already_delivered`.
4. Puja el fitxer, fes clic a **Prova** i, si no hi ha errors, a **Importa**.
5. Marca'ls a la llista i fes clic a **Demana l'acceptació del préstec**.

---

[← Tornar a l'índex](index.md)
