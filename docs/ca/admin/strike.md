[Català](strike.md) | [Castellano](../../es/admin/strike.md) | [English](../../en/admin/strike.md)

---

# Strikes: gestionar motius i llindar d'escalat

**Rol necessari:** Administrador/a

---

## Gestionar els motius de strike

Els motius entre els quals trien els professors en posar un strike es configuren a **Convivència → Configuració → Strikes → Motius**.

![Llistat de motius de strike](../../assets/admin/admin-strike-reasons-list.png)

- Cada motiu té un **Nom** (traduïble) i una **Seqüència** (arrossega per reordenar — el primer actiu de la llista és el motiu preseleccionat als dos diàlegs de strike: passar llista i **Nou strike**).
- Fes servir l'acció estàndard **Arxivar** (menú ⚙ al formulari, o selecciona files a la llista i fes servir el mateix menú) per retirar un motiu sense esborrar-lo — els strikes existents el continuen referenciant correctament. Els motius arxivats queden amagats per defecte; fes servir **Filtres → Arxivat** a la llista per tornar-los a veure, o per desarxivar-ne un.
- El motiu inicial "Other / General" (`ems.strike_reason_other`) és el primer de la llista, així que és el que es preselecciona per defecte — mantén-lo actiu i al capdamunt si no vols un altre motiu per defecte.
- **Avisa la família a l'instant**: activa-ho en un motiu els strikes del qual han d'arribar sempre i de seguida a la família, sigui quin sigui el que digui l'opció de [Configurar la notificació a la família](#configurar-la-notificació-a-la-família). El motiu *Ús inadequat d'un dispositiu mòbil o equip electrònic* ja ve amb l'opció activada. La regla habitual sobre qui es pot avisar continua vigent (la família d'un menor, o d'un alumne major d'edat que hagi autoritzat compartir).

---

## Configurar el llindar d'escalat

A **Configuració → Gestió EMS → "Strikes Settings" (Configuració dels strikes)**, defineix quants strikes acumulats disparen un correu d'escalat al coordinador de convivència — el coordinador torna a ser notificat cada vegada que el recompte arriba a un nou múltiple d'aquest número (per exemple, amb el valor per defecte de 3: als 3, 6, 9 strikes...).

---

## Configurar la notificació a la família

Al mateix bloc "Strikes Settings" hi ha també una opció **Family notification**: **All strikes** notifica la família a cada strike (segons la regla habitual de minoria d'edat/autorització), **Kicked out only** només la notifica quan el strike també té marcat "Expulsat de classe". L'alumne i el tutor de grup sempre són notificats en qualsevol cas. Les instal·lacions noves comencen amb **Kicked out only**; una instal·lació que actualitza des d'una versió anterior manté **All strikes**.

---

## Configurar l'avís de possible duplicat

El mateix bloc "Strikes Settings" també té l'opció **Avís de possible duplicat**: si un docent ja ha posat un strike al mateix alumne durant aquests minuts (1 per defecte), des de la mateixa sessió del passi de llista o des del diàleg **Nou strike**, se l'avisa i se li demana que ho confirmi abans d'enviar-ne un de nou. Posa-hi 0 per desactivar l'avís.

---

## Assignar el rol de Convivència

Els coordinadors de convivència s'assignen com qualsevol altre rol, a **Comunitat → Configuració → Professorat → Rols**, afegint un empleat al rol "Coexistence coordinator". A diferència de la majoria de rols de coordinació, aquest no es limita a una sola persona — assigna'n un per cada branca de cap d'estudis / cap d'estudis adjunt/a segons calgui, ja que els correus d'escalat s'envien al coordinador de la branca de l'alumne: el que depèn del cap d'estudis del departament que gestiona el grup de l'alumne (indicat a cada estudi, al camp **Gestionat pel departament**), o del cap d'estudis del tutor quan cap departament no el gestiona. Si cap dels dos camins no porta a cap coordinador, el reben tots els coordinadors. Consulta el manual [Rols de professorat i nivells de permisos](teacher-roles.md) per al flux general d'assignació de rols.

---

[← Tornar als manuals d'Administrador](index.md)
