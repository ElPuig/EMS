[Català](../../ca/admin/equipment-delivery.md) | [Castellano](equipment-delivery.md) | [English](../../en/admin/equipment-delivery.md)

---

# Recepción de portátiles y albaranes

Guardar el albarán con el que llegan los portátiles y registrarlos a partir de la etiqueta de la caja.

| Paso | Quién lo hace |
|------|---------------|
| 1. Subir el albarán | Secretaría, la coordinación TAC, Dirección y jefatura de estudios |
| 2. Registrar los portátiles | La coordinación TAC, Dirección y jefatura de estudios |

> La aseguradora solo acepta los portátiles con un albarán en el que sale el número de serie.

---

## 1. Subir el albarán

**Equipamiento → Recepción → Albaranes → Nuevo**

1. Escribe el número y la fecha, sube el **fichero** e indica el **Lugar donde se guarda**. Guarda.
2. Haz clic en **Acciones → Añade los números de serie** y pega los del albarán, uno por línea.

![Un albarán](../../assets/admin/admin-equipment-delivery.png)

Cada número queda como **Recibido**: ha llegado, pero todavía no está en el inventario.

---

## 2. Registrar los portátiles

**Equipamiento → Recepción → Registro de equipos**, o **Acciones → Registrar los equipos** desde el albarán

Salen los portátiles de todos los albaranes pendientes de registrar. Para ver solo los de uno, busca el albarán.

1. Haz una foto de la etiqueta de cada caja, con todos los códigos enfocados.
2. Haz clic en **Foto** y elígelas. Puedes elegir varias a la vez.
3. EMS lee el número de serie y la dirección MAC, y crea el portátil. La foto se guarda en su ficha.

![Registro de equipos](../../assets/admin/admin-equipment-register.png)

También puedes escribir el número, usar un lector de códigos de barras o la cámara. Con el lector, lee la dirección MAC justo después del número de serie.

> Haz una foto por caja: si salen varias, EMS no puede saber de cuál es cada dirección MAC.

El portátil pasa a **Registrado** y sale en **Configuración → Equipos por configurar** (consulta [Inventario de portátiles](equipment.md#configurar-los-portátiles)).

---

## Cuando un número no cuadra

| Qué dice EMS | Qué hay que hacer |
|-----------------|-------------------|
| No está en ningún albarán, pero **hay uno casi igual** | El albarán tiene un error de escritura. Compruébalo y haz clic en **Es...**: cuenta el número de la etiqueta, y el del albarán se conserva |
| **No está en ningún albarán** | Haz clic en **Registrarlo sin albarán** y pide un albarán correcto al proveedor |
| **La foto tiene varios códigos** | Haz clic en el que es el número de serie |
| **No se ha encontrado ningún número de serie en la foto** | Vuelve a hacerla de más cerca o escribe el número |

Lo que sigue como **Recibido** cuando has acabado las cajas es lo que falta: reclámalo al proveedor. Para corregir un número de serie, borra su línea en el albarán y vuelve a añadirlo.

Si no se puede leer la etiqueta, haz clic en **Registrar** en la línea del portátil: se crea sin foto ni dirección MAC.

---

## Añadir el albarán de portátiles que ya tenéis

Crea el albarán, sube su fichero y añade los números de serie. Los que ya están en el inventario quedan vinculados solos, sin leer ninguna etiqueta.

Para ver qué portátiles todavía no tienen, aplica el filtro **Sin albarán** en la lista de equipamiento.

---

## Documentos para una denuncia o la aseguradora

1. En **Inventario → Equipamiento**, marca los portátiles (por ejemplo, con el filtro **De baja**) y haz clic en **Acciones → Documentos para una reclamación**. También está en **Acciones** en la ficha de cada portátil.
2. EMS avisa de cuáles no tienen albarán.
3. Haz clic en **Descargar**.

![Documentos para una reclamación](../../assets/admin/admin-equipment-claim.png)

El ZIP contiene una hoja de cálculo con los portátiles (número de serie, código SACE, modelo, precio, fecha de recepción y de baja), sus albaranes, las fotos de las etiquetas y las denuncias que se hayan adjuntado. La hoja de cálculo no incluye el nombre de ninguna persona.

---

## Qué se conserva

Cuando se ha registrado algún portátil de un albarán, el albarán no se puede borrar ni se le puede quitar el fichero, pero sí sustituirlo por uno mejor escaneado.

---

[← Volver al índice](index.md)
