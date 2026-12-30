[Català](equipment-delivery.md) | [Castellano](../../es/admin/equipment-delivery.md) | [English](../../en/admin/equipment-delivery.md)

---

# Recepció de portàtils i albarans

Desar l'albarà amb què arriben els portàtils i registrar-los a partir de l'etiqueta de la caixa.

| Pas | Qui el fa |
|-----|-----------|
| 1. Pujar l'albarà | Secretaria, la coordinació TAC, Direcció i prefectura d'estudis |
| 2. Registrar els portàtils | La coordinació TAC, Direcció i prefectura d'estudis |

> L'asseguradora només accepta els portàtils amb un albarà on surt el número de sèrie.

---

## 1. Pujar l'albarà

**Equipament → Recepció → Albarans → Nou**

1. Escriu el número i la data, puja'n el **fitxer** i indica el **Lloc on es guarda**. Desa.
2. Fes clic a **Accions → Afegeix els números de sèrie** i enganxa els de l'albarà, un per línia.

![Un albarà](../../assets/admin/admin-equipment-delivery.png)

Cada número queda com a **Rebut**: ha arribat, però encara no és a l'inventari.

---

## 2. Registrar els portàtils

**Equipament → Recepció → Registre d'equips**, o **Accions → Registra els equips** des de l'albarà

Hi surten els portàtils de tots els albarans pendents de registrar. Per veure'n només els d'un, cerca'n l'albarà.

1. Fes una foto de l'etiqueta de cada caixa, amb tots els codis enfocats.
2. Fes clic a **Foto** i tria-les. En pots triar unes quantes alhora.
3. L'EMS en llegeix el número de sèrie i l'adreça MAC, i crea el portàtil. La foto es desa a la seva fitxa.

![Registre d'equips](../../assets/admin/admin-equipment-register.png)

També pots escriure el número, fer servir un lector de codis de barres o la càmera. Amb el lector, llegeix l'adreça MAC just després del número de sèrie.

> Fes una foto per caixa: si n'hi surten unes quantes, l'EMS no pot saber de quina és cada adreça MAC.

El portàtil passa a **Registrat** i surt a **Configuració → Equips per configurar** (vegeu [Inventari de portàtils](equipment.md#configurar-els-portàtils)).

---

## Quan un número no quadra

| Què diu l'EMS | Què cal fer |
|---------------|-------------|
| No és a cap albarà, però **n'hi ha un de gairebé igual** | L'albarà té un error d'escriptura. Comprova-ho i fes clic a **És...**: compta el número de l'etiqueta, i el de l'albarà es conserva |
| **No és a cap albarà** | Fes clic a **Registra'l sense albarà** i demana un albarà correcte al proveïdor |
| **La foto té diversos codis** | Fes clic al que és el número de sèrie |
| **No s'ha trobat cap número de sèrie a la foto** | Torna-la a fer de més a prop o escriu el número |

El que continua com a **Rebut** quan has acabat les caixes és el que falta: reclama'l al proveïdor. Per corregir un número de sèrie, esborra'n la línia a l'albarà i torna'l a afegir.

Si no es pot llegir l'etiqueta, fes clic a **Registra** a la línia del portàtil: es crea sense foto ni adreça MAC.

---

## Afegir l'albarà de portàtils que ja teniu

Crea l'albarà, puja'n el fitxer i afegeix-ne els números de sèrie. Els que ja són a l'inventari queden vinculats sols, sense llegir cap etiqueta.

Per veure quins portàtils encara no en tenen, aplica el filtre **Sense albarà** a la llista d'equipament.

---

## Documents per a una denúncia o l'asseguradora

1. A **Inventari → Equipament**, marca els portàtils (per exemple, amb el filtre **De baixa**) i fes clic a **Accions → Documents per a una reclamació**. També és a **Accions** a la fitxa de cada portàtil.
2. L'EMS avisa de quins no tenen albarà.
3. Fes clic a **Descarregar**.

![Documents per a una reclamació](../../assets/admin/admin-equipment-claim.png)

El ZIP conté un full de càlcul amb els portàtils (número de sèrie, codi SACE, model, preu, data de recepció i de baixa), els seus albarans, les fotos de les etiquetes i les denúncies que s'hagin adjuntat. El full de càlcul no inclou el nom de cap persona.

---

## Què es conserva

Quan s'ha registrat algun portàtil d'un albarà, l'albarà no es pot esborrar ni se'n pot treure el fitxer, però sí substituir-lo per un de més ben escanejat.

---

[← Tornar a l'índex](index.md)
