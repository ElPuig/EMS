[Català](equipment.md) | [Castellano](../../es/admin/equipment.md) | [English](../../en/admin/equipment.md)

---

# Inventari de portàtils

Quins portàtils té el centre, on són i si encara hi són. Tot és al menú **Equipament**.

**Qui ho fa servir:** la coordinació TAC (ho pot fer tot), Direcció i prefectura d'estudis (registrar, editar, comptar i donar de baixa) i Secretaria (només consulta).

---

## Consultar els portàtils

**Equipament → Inventari → Equipament**

Cerca per número de sèrie, codi SACE, model o lloc. Els filtres separen els portàtils de l'alumnat i els del professorat, els que no s'han verificat i els que estan de baixa.

![Llista de portàtils](../../assets/admin/admin-equipment-list.png)

---

## Llegir una etiqueta

**Equipament → Inventari → Llegeix una etiqueta**

1. Escriu el número de sèrie, fes servir el lector de codis de barres o fes clic a **Càmera** i enfoca el codi.
2. Si el portàtil està registrat, se n'obre la fitxa.
3. Si no ho està, s'obre una fitxa nova amb el número de sèrie posat: revisa'l, completa-la i desa.

![Llegir una etiqueta](../../assets/admin/admin-equipment-scan.png)

> La càmera del mòbil només funciona si has entrat a l'EMS per l'adreça habitual (https).

---

## La fitxa d'un portàtil

![Fitxa d'un portàtil](../../assets/admin/admin-equipment-form.png)

- **Per a**: si es presta a l'alumnat o al professorat. Cal indicar-ho abans de posar l'adreça de VPN.
- **Adreça de VPN**: la que reparteix la coordinació TAC. No es pot repetir ni quedar fora dels rangs del seu col·lectiu.
- **Usuari del portàtil**: el que hi ha creat. L'EMS l'actualitza quan es prepara un préstec. En un portàtil que ja feia servir algú abans, escriu-lo a mà o a la columna `installed_username` de la importació: si és buit, Ansible l'instal·la des de zero.
- **Lloc**: l'aula o el magatzem on es guarda.
- **Préstec actual**: qui el té. La pestanya **Préstecs** en guarda l'historial. Per prestar-lo, fes clic a **Accions → Presta** (vegeu [Préstec de portàtils](equipment-loans.md)).
- **Vist per última vegada**: l'últim dia que algú en va llegir l'etiqueta. Si és buit, encara ningú no ha comprovat que sigui al centre.

---

## Importar els portàtils que ja teniu

1. A la llista, fes clic a la roda dentada ⚙ → **Importa registres**.
2. Descarrega la **Plantilla per a l'equipament** i omple una fila per portàtil. Només el número de sèrie (`serial`) és obligatori.
3. A la columna `audience` escriu `student` (alumnat) o `staff` (professorat).
4. Puja el fitxer, fes clic a **Prova** i, si no hi ha errors, a **Importa**.

Els portàtils importats queden sense verificar fins que algú en llegeix l'etiqueta.

---

## Comptar què hi ha en un lloc

**Equipament → Inventari → Recomptes**

1. Fes clic a **Nou** i tria el lloc.
2. Llegeix les etiquetes una per una. Per a cada una, l'EMS diu si és al seu lloc, si és d'un altre lloc, si està de baixa o si no està registrada.
3. Si no està registrada, fes clic a **Registra** a la seva línia.
4. La pestanya **Pendents de llegir** mostra què falta.
5. Fes clic a **Acaba el recompte**.

En acabar, tot el que s'ha llegit queda registrat en aquest lloc amb la data d'avui, i el que no s'ha llegit surt com a **Falta**. Si es llegeix un portàtil prestat, consta com a **Prestat** i no canvia de lloc. Cap portàtil es dona de baixa sol.

![Recompte d'una aula](../../assets/admin/admin-equipment-count.png)

---

## Donar de baixa un portàtil

1. A la fitxa, fes clic a **Accions → Dona de baixa**. Per a uns quants alhora, marca'ls a la llista.
2. Tria el motiu (robat, perdut, retirat, retornat a la Generalitat...), la data i els detalls, com ara el número de denúncia.

Si en rebeu un altre al seu lloc després d'una avaria, tria **Substituït per una avaria** i indica el nou a **Substituït per**. Per a una denúncia o l'asseguradora, vegeu [Recepció de portàtils i albarans](equipment-delivery.md).

Si el portàtil està prestat, registra'n abans la devolució, excepte si l'han robat o s'ha perdut.

La fitxa es conserva amb tot l'historial. Per trobar-la, fes servir el filtre **De baixa**.

- **Desfés la baixa**: el portàtil torna a l'inventari, sense lloc.
- **Allibera'n les adreces**: permet donar la seva VPN a un altre portàtil. Fes-ho només quan se n'hagi revocat la clau.

---

## Configuració (coordinació TAC)

- **Equipament → Configuració → Rangs de VPN**: la primera i l'última adreça reservades per a l'alumnat i per al professorat. Cada col·lectiu en pot tenir més d'un. Mentre no n'hi ha cap, s'accepta qualsevol adreça.
- **Equipament → Configuració → Categories**: per controlar altres coses a més dels portàtils. Desmarca **Té número de sèrie** si s'identifiquen amb un codi propi (claus, per exemple).

![Rangs de VPN](../../assets/admin/admin-equipment-vpn.png)

---

[← Tornar a l'índex](index.md)
