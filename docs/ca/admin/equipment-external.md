[Català](equipment-external.md) | [Castellano](../../es/admin/equipment-external.md) | [English](../../en/admin/equipment-external.md)

---

# Comparar els portàtils amb INDIC i GLPI

Veure què no quadra entre l'EMS, la llista de la Generalitat (INDIC) i el que s'ha vist a la xarxa (GLPI), i què cal fer.

**Qui ho fa servir:** la coordinació TAC, Direcció i prefectura d'estudis. Secretaria consulta els avisos.

> INDIC i GLPI només informen: no canvien mai un préstec ni donen de baixa cap portàtil.

---

## Pujar un fitxer

**Equipament → Inventari → INDIC i GLPI → Compara amb un fitxer**

1. Tria **INDIC** o **GLPI** i puja el fitxer (Excel o CSV) tal com el dona l'aplicació.
2. Revisa què és cada columna. El número de sèrie és obligatori; deixa en blanc les que no calguin.
3. Fes clic a **Compara** i després a **Mostra els avisos**.

![Triar les columnes](../../assets/admin/admin-equipment-compare.png)

- D'INDIC, puja sempre la llista sencera: el que no surt al fitxer es considera que ja no és a INDIC.
- De GLPI, inclou la data de l'últim inventari.
- Tria també la columna **Tipus d'equip**: així l'EMS no avisa dels ordinadors de sobretaula, els projectors i altres equips que no porta.
- L'EMS recorda les columnes triades per a la vegada següent.
- Només es desen les columnes triades. Els noms, els DNI i les claus del fitxer no es guarden enlloc.
- Si un portàtil no té codi SACE a l'EMS, es copia el d'INDIC.

Puja el d'INDIC un cop al mes i el de GLPI, si pot ser, cada setmana.

---

## Revisar els avisos

**Equipament → Inventari → INDIC i GLPI → Avisos**

![Avisos](../../assets/admin/admin-equipment-warnings.png)

| Avís | Què vol dir i què cal fer |
|------|---------------------------|
| **Robat o perdut, però s'ha vist a la xarxa** | S'ha connectat després de la baixa. Avisa qui porta la denúncia i no n'alliberis l'adreça de VPN. La coordinació TAC també ho rep de seguida |
| **De baixa a l'EMS, però no a INDIC** | Demana que ho corregeixin a INDIC |
| **Desaparegut a INDIC, però s'ha vist a la xarxa** | Algú l'ha fet servir fa poc. Localitza'l i demana que ho corregeixin a INDIC |
| **El codi SACE no coincideix** | Comprova l'etiqueta i corregeix el que estigui malament |
| **Encara no surt a INDIC** | Fa més de 3 mesos que es va rebre de la Generalitat. Reclama-ho |
| **Substituït, però no se sap per quin** | A la fitxa, omple **Substituït per** |
| **Preparat, però no s'ha vist mai a la xarxa** | Fa més d'una setmana que es va preparar. Revisa'n la instal·lació |
| **Prestat, però fa setmanes que no es veu a la xarxa** | Fa més de 30 dies. Pregunta a qui el té |
| **És a INDIC, però no a l'EMS** | Busca'l al centre i, si hi és, registra'l |
| **Vist a la xarxa, però no és a l'EMS** | Registra'l |

Els avisos desapareixen sols quan se'n soluciona la causa. Per a un que no s'hagi de seguir (un ordinador d'aula, per exemple), fes clic a **No n'avisis més**; també pots marcar-ne uns quants alhora.

Per recuperar un avís, ves a **Què diuen INDIC i GLPI**, aplica el filtre **Sense avisos**, marca'l i fes clic a **Torna a avisar**.

---

## Estats d'INDIC

**Equipament → Paràmetres → Estats d'INDIC**

Els estats surten aquí amb el primer fitxer. Comprova que **Ja no és al centre** estigui marcat només en els que ho volen dir (desaparegut, baixa...): així l'EMS sap quan INDIC ja té registrada una baixa.

---

## Tipus d'equip

**Equipament → Paràmetres → Tipus a INDIC i GLPI**

Els tipus també surten amb el primer fitxer. Marca **Es porta a l'EMS** en els que vulgueu controlar: l'EMS només avisa que un equip no està registrat quan és d'un d'aquests tipus.

---

[← Tornar a l'índex](index.md)
