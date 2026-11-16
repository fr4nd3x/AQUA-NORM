# Informe: cómo se entrena la IA en AQUA NORM

**Módulo:** Entrenamiento y mejora de IA  
**Sistema:** AQUA NORM — Gestión normativa del agua  
**Versión del informe:** 1.1  
**Fecha:** Noviembre de 2026  
**Público objetivo:** administradores del sistema, responsables de calidad y personal técnico que opere el módulo.

---

## Resumen ejecutivo

AQUA NORM incorpora un módulo de **Entrenamiento y mejora de IA** exclusivo para usuarios con rol `admin`. Su finalidad es que el motor de extracción reconozca cada vez mejor los informes reales de laboratorio: nombres de parámetros, unidades, encabezados de tablas, distribuciones de columnas y títulos de sección.

El entrenamiento **no reentrena una red neuronal ni ajusta los pesos de un modelo de lenguaje**. Lo que hace es construir una **biblioteca de reglas verificadas** a partir de informes reales corregidos por un administrador. Esas reglas se aplican después, de forma determinística, cuando se analiza un informe nuevo con estructura similar.

El principio central es la separación de tres versiones:

1. **Extracción original:** exactamente lo que produjo el motor al cargar el archivo. Nunca se modifica.
2. **Versión corregida:** lo que el administrador revisó y ajustó. Es la fuente del aprendizaje.
3. **Perfil aprendido:** reglas generales derivadas de la comparación entre ambas versiones. No guarda valores ni resultados concretos.

La evaluación normativa queda fuera del entrenamiento. La IA estructura y sugiere; el motor determinístico sigue siendo el único que aplica límites, conversiones y estados de cumplimiento.

---

## 1. Objetivo y alcance

### 1.1 Objetivo

Explicar, de forma operativa y técnica, cómo se carga un ejemplo, cómo se corrige, qué aprende el sistema, cómo se agregan las reglas y cómo se aplican a informes nuevos.

### 1.2 Alcance

El informe cubre:

- el flujo completo de entrenamiento desde la interfaz;
- el modelo de datos y los archivos que intervienen;
- la derivación y agregación de reglas;
- los puntos del motor donde se aplican;
- las medidas de seguridad, auditoría y trazabilidad;
- los endpoints disponibles;
- un ejemplo práctico de principio a fin;
- buenas prácticas, errores frecuentes y limitaciones.

### 1.3 Fuera de alcance

- El entrenamiento no modifica la base normativa ni los límites del D.S. 031-2010-SA o del D.S. 004-2017-MINAM.
- No convierte a la IA en fuente de verdad: la revisión humana sigue siendo obligatoria.
- No sustituye la validación técnica del informe original.

---

## 2. Conceptos clave

| Concepto | Definición |
|---|---|
| Ejemplo de entrenamiento | Archivo real cargado en el módulo, junto con su extracción, correcciones y perfil. |
| Extracción original | Salida exacta del motor al analizar el archivo. Es inmutable y sirve como evidencia. |
| Versión corregida | Copia editable revisada por el administrador. Puede diferir de la original en nombres, valores, unidades, métodos, fechas o metadatos. |
| Perfil aprendido | Conjunto de reglas generales derivadas de un ejemplo validado: alias, encabezados, firmas de columnas y secciones. |
| Regla aprendida | Asociación reutilizable, por ejemplo `indicador interno zq-42 → Demanda bioquímica de oxígeno (DBO5)`. |
| Conflicto | Situación en la que dos ejemplos proponen destinos distintos para el mismo alias. La regla se descarta y se informa. |
| Ejemplo validado | Ejemplo confirmado por un administrador. Sólo los ejemplos validados y activos alimentan el aprendizaje. |
| Ejemplo activo | Ejemplo que participa en el aprendizaje. Desactivarlo lo excluye sin borrar su historial. |
| Firma de columnas | Combinación de distribución de tabla y encabezados por rol, usada para reconocer plantillas similares. |

---

## 3. Arquitectura del aprendizaje

### 3.1 Vista general

```text
Archivo real (PDF, Excel, CSV o imagen)
        │
        ▼
Extracción determinística (sin LLM en entrenamiento)
        │
        ├──► original_json  (inmutable)
        │
        ▼
Revisión del administrador en dos columnas
        │
        ├──► corrected_json (editable)
        │
        ▼
derive_profile(original, corrected)
        │
        ▼
profile_json (reglas generales del ejemplo)
        │
        ▼
Validación + activación
        │
        ▼
Agregación de todos los ejemplos validados y activos
        │
        ▼
LearningProfile (reglas sin conflictos)
        │
        ├──► document.py   (encabezados, tablas, columnas, secciones)
        ├──► matching.py   (alias de parámetros)
        └──► validation.py (alias de unidades)
```

### 3.2 Componentes principales

| Archivo | Responsabilidad |
|---|---|
| `backend/app/models.py` | Modelo `AITrainingExample`: archivo, clasificación, versiones y perfil. |
| `backend/app/schemas.py` | Esquemas de entrada y salida del módulo. |
| `backend/app/routers/training.py` | Endpoints `/api/training`, todos protegidos con `require_admin`. |
| `backend/app/services/ai/training.py` | Carga, guardado, corrección, validación, reanálisis, exportación y borrado. |
| `backend/app/services/ai/learning.py` | Derivación, agregación y carga del perfil aprendido. |
| `backend/app/services/ai/document.py` | Lectura de PDF, Excel, CSV e imágenes; reconocimiento de tablas y encabezados. |
| `backend/app/services/ai/matching.py` | Coincidencia de parámetros, incluidos los alias aprendidos. |
| `backend/app/services/ai/validation.py` | Estandarización de valores, unidades y salida estructurada. |
| `backend/app/services/ai/pipeline.py` | Orquesta extracción, normalización y validación. |
| `frontend/assets/js/views/training.js` | Interfaz de carga, revisión en dos columnas, reglas y biblioteca. |
| `backend/tests/test_training.py` | Pruebas de acceso, trazabilidad, aprendizaje, desactivación, exportación y borrado. |

---

## 4. Flujo operativo del entrenamiento

### 4.1 Acceso

El módulo sólo está disponible para el rol `admin`.

- La opción **Entrenamiento de IA** no se muestra en el menú de los analistas.
- Si un analista escribe directamente la ruta `#/entrenamiento-ia`, la interfaz muestra una tarjeta de **acceso restringido**.
- Todos los endpoints del backend vuelven a comprobar el rol y responden `403` a cualquier usuario que no sea administrador.
- Cada operación que crea, corrige, valida, activa, desactiva, reanaliza o elimina queda registrada en la auditoría del sistema.

### 4.2 Carga de ejemplos

1. El administrador entra en **Entrenamiento de IA**.
2. Selecciona uno o varios archivos.
3. Puede indicar laboratorio, tipo de informe, estructura y una nota para el revisor.
4. Pulsa **Cargar y analizar**.

Formatos admitidos: PDF, XLSX, XLSM, CSV e imágenes PNG, JPG, JPEG, TIF, TIFF, BMP y WEBP. Límite por archivo: 20 MB. Límites de extracción: 60 páginas PDF, 25 páginas con OCR y 5000 filas.

Cada archivo se guarda con un nombre único:

```text
<almacenamiento>/training/<AAAAMMDDhhmmss>-<uuid>-<nombre-seguro>
```

El archivo original **no se sobrescribe**. Si un documento falla, los demás del lote continúan procesándose.

### 4.3 Extracción original

Al cargar el archivo, el motor produce una estructura con:

- información del documento: nombre, tipo, páginas, tablas, OCR, diseño detectado (`larga`, `ancha`, etc.);
- metadatos: laboratorio, número de informe, fechas, muestra, procedencia, matriz;
- resultados: parámetro original, código interno del parámetro (`parameter_code`), nombre reconocido, valor, unidad, método, límite de detección, sección, página, ubicación, confianza y marcas de revisión;
- advertencias, estadísticas, sugerencias y nivel de confianza global.

En informes como `CÓD. | PARÁMETRO | UNIDAD DE MEDIDA | MÉTODO | LÍMITE DE DETECCIÓN | MUESTRA`, el motor además:

- toma el código de la primera columna como `parameter_code` y no lo confunde con el nombre ni con el código de muestra;
- extrae el código de muestra del bloque de metadatos de la cabecera (`Código de cliente`, `Código de laboratorio`, `Fecha de muestreo`, `Hora de muestreo`);
- elige la columna de resultado por el contenido de sus celdas cuando no existe un encabezado `RESULTADO`;
- usa las filas de título de sección (`SM | SERVICIOS DE MUESTREO Y MEDICIÓN`) como contexto, sin tratarlas como resultados.

Esa salida se guarda como `original_json`. **No se modifica al corregir.**

> En el módulo de entrenamiento la extracción se ejecuta con `use_llm=False`. Esto mantiene el proceso determinístico y evita enviar documentos a servicios externos.

### 4.4 Revisión en dos columnas

La pantalla de detalle muestra:

- **Izquierda:** extracción original de la IA, sólo lectura.
- **Derecha:** versión corregida, editable.

El administrador puede:

- corregir el nombre del parámetro;
- ajustar el valor y la unidad;
- completar o corregir el método;
- asignar o corregir la sección;
- corregir fechas, número de informe, tipo de muestra, procedencia y código de muestra;
- agregar filas que la IA no detectó;
- eliminar filas incorrectas o duplicadas.

La corrección se guarda con **Guardar correcciones**. En ese momento el sistema recalcula el perfil del ejemplo, pero todavía no lo marca como validado.

### 4.5 Validación

El administrador pulsa **Guardar como ejemplo validado**.

Condición mínima: la versión corregida debe contener al menos un resultado. Si no hay resultados, la validación se rechaza con un error controlado.

Al validar:

- el ejemplo pasa a estado `validado`;
- se marca como activo;
- se registra la fecha de validación;
- se recalcula el perfil aprendido;
- el ejemplo empieza a participar en la agregación global.

> Un ejemplo validado pero desactivado **no** alimenta el aprendizaje. Puede reactivarse sin perder su historial.

### 4.6 Reanálisis

La opción **Reanalizar** vuelve a extraer el archivo original.

- La extracción anterior se archiva en `original_json["previous_versions"]`.
- Se conserva un máximo de 10 versiones anteriores.
- La versión corregida no se borra.
- Si el ejemplo estaba validado, vuelve a `pendiente` para que el administrador revise la nueva extracción.
- El archivo original sigue siendo el mismo.

### 4.7 Desactivación, reactivación y eliminación

| Acción | Efecto |
|---|---|
| Desactivar | El ejemplo deja de alimentar el aprendizaje. No se borra nada. |
| Reactivar | El ejemplo vuelve a participar si está validado. |
| Eliminar | Se borra el registro y el archivo original. La operación queda auditada. |
| Exportar | Descarga un JSON con referencias de archivo, clasificación, extracción original, versión corregida y perfil. |

La exportación usa el formato `aquanorm-training-dataset`, versión 1. Por defecto excluye los ejemplos inactivos; puede incluirse con `include_inactive=true`.

---

## 5. Qué aprende la IA

El aprendizaje se concentra en **patrones de reconocimiento**, no en resultados concretos.

| Tipo de regla | Qué asocia | Ejemplo |
|---|---|---|
| Alias de parámetro | Texto original del laboratorio → nombre canónico corregido | `indicador interno zq-42` → `Demanda bioquímica de oxígeno (DBO5)` |
| Alias de unidad | Forma original de la unidad → unidad estándar | `mgr/l` → `mg/L` |
| Sinónimos de encabezado | Nuevo encabezado → rol de columna | `analito` → columna de parámetro |
| Encabezados de tabla ancha | Nombre de columna que representa un parámetro | `DBO5` como columna de resultados |
| Firma de columnas | Distribución de encabezados por rol | `layout=larga`, `parameter=analito`, `value=concentracion`, `unit=unidades`, `method=tecnica` |
| Títulos de sección | Sección recurrente del informe | `Parámetros fisicoquímicos` |

### 5.1 Lo que no aprende

- No aprende valores, fechas ni resultados concretos.
- No memoriza un documento completo.
- No modifica límites normativos.
- No cambia conversiones de unidades.
- No altera estados de cumplimiento.
- No reemplaza la revisión humana.

### 5.2 Sinónimos de encabezado reconocidos

El motor ya reconoce, entre otros:

- parámetro: `PARÁMETRO`, `ANALITO`, `DETERMINACIÓN`, `ENSAYO`, `ANÁLISIS`, `DESCRIPCIÓN`, `PRUEBA`;
- resultado: `RESULTADO`, `VALOR`, `CONCENTRACIÓN`, `MEDIDA`, `LECTURA`, `CUANTIFICACIÓN`;
- unidad: `UNIDAD`, `UNIDADES`, `UNIDAD DE MEDIDA`, `EXPRESIÓN`;
- método: `MÉTODO`, `TÉCNICA`, `PROCEDIMIENTO`, `METODOLOGÍA`;
- muestra: `MUESTRA`, `CÓDIGO DE MUESTRA`, `SAMPLE ID`;
- límite de detección: `LÍMITE DE DETECCIÓN`, `LD`;
- código interno: `CÓD.`, `CÓDIGO`, `CODE`, `ITEM`, `NRO`, `N°`;
- bloque de muestra: `CÓDIGO DE CLIENTE`, `CÓDIGO DE LABORATORIO`, `PUNTO DE MUESTREO`, `PROCEDENCIA`.

Los sinónimos que no están en la base se aprenden desde los ejemplos y se agregan a los anteriores.

---

## 6. Cómo se deriva el conocimiento

### 6.1 Comparación entre original y corregido

La función `derive_profile(original, corrected)` recorre la versión corregida y, cuando corresponde, también la original. Genera votos para cada regla:

- **Alias de parámetro:** si la fila está reconocida (`matched`) y el texto original normalizado es distinto del nombre canónico, se registra un voto `texto_original → nombre_canónico`.
- **Alias de unidad:** si `unit_raw` es distinto de `unit`, se registra `unidad_original → unidad_corregida`.
- **Encabezados:** se toman de `column_headers` y `column_header`. Se excluyen los encabezados que ya reconoce la base para no inflar el perfil.
- **Tabla ancha:** si el encabezado de la columna de parámetro es un nombre propio de columna, se registra como encabezado ancho.
- **Sección:** se registra el título de sección normalizado.
- **Firma de columnas:** se guarda la relación `layout + rol → encabezado`.

La versión original también aporta encabezados detectados, aunque el administrador no los haya editado. Así se aprende la plantilla del laboratorio.

### 6.2 Regla de oro: no adivinar

Un ejemplo puede producir un voto. La regla sólo se convierte en aprendizaje cuando **todos los votos coinciden**:

- Si un alias tiene un solo destino → se aprende.
- Si dos ejemplos proponen destinos distintos → se descarta y se informa como **conflicto**.
- Si un encabezado aparece asociado a dos roles distintos → se descarta.
- Las firmas de columnas se deduplican por combinación de layout y encabezados.

Esta política evita que un ejemplo atípico contamine el reconocimiento de todos los informes.

### 6.3 Agregación global

`load_learning(db)` carga únicamente los ejemplos con:

```text
status = "validado"  AND  is_active = true
```

Luego `aggregate_profiles(...)`:

1. reúne todos los perfiles;
2. acumula votos por alias, unidad, encabezado, sección y firma;
3. conserva sólo las reglas sin conflicto;
4. devuelve un `LearningProfile` con:
   - `parameter_aliases`
   - `unit_aliases`
   - `headers`
   - `wide_headers`
   - `column_signatures`
   - `sections`
   - `conflicts`

### 6.4 Ejemplo de perfil

```json
{
  "laboratory": "Laboratorio de entrenamiento",
  "report_type": "Informe de ensayo",
  "structure": "larga",
  "parameter_aliases": {
    "indicador interno zq-42": "Demanda bioquímica de oxígeno (DBO5)"
  },
  "unit_aliases": {
    "mgr/l": "mg/L"
  },
  "headers": {},
  "wide_headers": [],
  "column_signatures": [
    {
      "layout": "larga",
      "headers": {
        "parameter": "analito",
        "value": "concentracion",
        "unit": "unidades",
        "method": "tecnica"
      },
      "parameter_header": null
    }
  ],
  "sections": [],
  "ambiguous_parameter_aliases": [],
  "ambiguous_unit_aliases": []
}
```

---

## 7. Dónde se aplica lo aprendido

### 7.1 Extracción de documentos (`document.py`)

El perfil aprendido se usa para:

- ampliar los encabezados base con sinónimos aprendidos (`_headers`);
- ampliar los metadatos de tablas anchas (`_wide_meta`);
- detectar tablas anchas y localizar su encabezado;
- detectar columnas en tablas largas;
- reconocer títulos de sección;
- conservar `column_headers`, `section` y `parameter_code` en cada resultado.

En particular, una tabla con `PARÁMETRO` junto a `UNIDAD`, `MÉTODO` o `LÍMITE DE DETECCIÓN` se clasifica como **larga** aunque tenga muchas columnas. Si no hay un encabezado de resultado, la columna se elige sumando cuántas celdas parecen valores y se prefiere la más a la derecha en caso de empate. Así se reconocen informes con columnas en distinto orden, con código interno y con el resultado al final.

Esto permite reconocer tablas con distinta posición, tamaño, distribución o nombres de columna.

### 7.2 Coincidencia de parámetros (`matching.py`)

Después de las reglas exactas y antes de las reglas semánticas, el motor consulta los alias aprendidos:

- el alias se busca por texto normalizado;
- el destino debe existir en el catálogo normativo;
- no debe existir conflicto semántico;
- si se aplica, la coincidencia queda con confianza `0.97` y método `aprendido`.

Si el destino no existe en el catálogo, la regla no se aplica. El sistema no inventa parámetros.

### 7.3 Estandarización y unidades (`validation.py`)

- Las unidades originales se traducen con `unit_aliases` antes de validar compatibilidad.
- Los alias de parámetros se pasan a `match_parameter`.
- La salida conserva `section`, `column_header` y `column_headers` para trazabilidad y para el siguiente aprendizaje.
- La unidad aprendida no cambia las conversiones ni los límites: sólo normaliza la forma de escribirla.

### 7.4 Pipeline (`pipeline.py`)

`analyze_document(..., learning=...)` propaga el perfil a todo el proceso. Cuando el análisis dispone de reglas aprendidas, el proveedor de la extracción se marca como:

```text
deterministico+aprendizaje
```

Así queda visible en la vista previa que el resultado usó conocimiento aprendido.

---

## 8. Seguridad, permisos y trazabilidad

### 8.1 Permisos

- Sólo `admin` puede acceder al módulo.
- El router completo usa `Depends(require_admin)`.
- Cada operación vuelve a comprobar el rol.
- La interfaz oculta la opción a los analistas y bloquea el acceso directo por URL.
- No existe un endpoint para que un usuario cambie su propio rol.
- El registro público crea siempre analistas; no acepta `role` en el payload.

### 8.2 Auditoría

Cada operación registra una acción:

| Acción auditada | Momento |
|---|---|
| `ai_training_upload` | Carga de un ejemplo. |
| `ai_training_update` | Guardado de correcciones. |
| `ai_training_validate` | Validación del ejemplo. |
| `ai_training_activate` | Reactivación. |
| `ai_training_deactivate` | Desactivación. |
| `ai_training_reanalyze` | Reanálisis del archivo. |
| `ai_training_delete` | Eliminación. |

### 8.3 Trazabilidad

- La extracción original nunca se sobrescribe.
- La versión corregida se conserva aparte.
- El reanálisis archiva la extracción anterior en `previous_versions`.
- El perfil aprendido no guarda valores del documento.
- La exportación incluye original, corregido y perfil.
- La eliminación borra registro y archivo, y queda auditada.

### 8.4 Privacidad

El entrenamiento usa extracción local y determinística. No envía documentos ni nombres de parámetros a proveedores externos. La asistencia opcional de lenguaje (`AI_LLM_ENABLED`) no se utiliza en este módulo.

---

## 9. Modelo de datos

La tabla `ai_training_examples` guarda:

| Campo | Contenido |
|---|---|
| `id` | Identificador del ejemplo. |
| `created_by_id` | Administrador que lo cargó. |
| `original_filename` | Nombre original del archivo. |
| `source_file` | Ruta del archivo conservado. |
| `file_type` | Tipo de archivo (`pdf`, `xlsx`, `csv`, imagen, etc.). |
| `laboratory` | Laboratorio clasificado. |
| `report_type` | Tipo de informe. |
| `structure` | Estructura detectada o indicada. |
| `status` | `pendiente` o `validado`. |
| `is_active` | Si participa en el aprendizaje. |
| `notes` | Nota para el revisor. |
| `original_json` | Extracción original inmutable. |
| `corrected_json` | Versión corregida por el administrador. |
| `profile_json` | Perfil de reglas del ejemplo. |
| `created_at`, `updated_at` | Fechas de creación y actualización. |
| `validated_at` | Fecha de validación. |

---

## 10. API del módulo

Todos los endpoints requieren `Authorization: Bearer <token>` con rol `admin`.

| Método | Ruta | Función |
|---|---|---|
| `GET` | `/api/training` | Listar ejemplos con búsqueda, estado, laboratorio y actividad. |
| `POST` | `/api/training/upload` | Cargar y analizar uno o varios archivos. |
| `GET` | `/api/training/capabilities` | Formatos, límite de tamaño y conteos. |
| `GET` | `/api/training/stats` | Totales, pendientes, validados, inactivos y clasificaciones. |
| `GET` | `/api/training/rules` | Reglas activas y conflictos. |
| `GET` | `/api/training/export` | Exportar el conjunto de ejemplos. |
| `GET` | `/api/training/{id}` | Consultar un ejemplo con original y corregido. |
| `PUT` | `/api/training/{id}` | Guardar correcciones. |
| `POST` | `/api/training/{id}/validate` | Validar y derivar el perfil. |
| `POST` | `/api/training/{id}/activate` | Activar el ejemplo. |
| `POST` | `/api/training/{id}/deactivate` | Desactivar el ejemplo. |
| `POST` | `/api/training/{id}/reanalyze` | Reextraer conservando el historial. |
| `GET` | `/api/training/{id}/file` | Descargar el archivo original. |
| `DELETE` | `/api/training/{id}` | Eliminar el ejemplo y su archivo. |

---

## 11. Ejemplo práctico completo

### 11.1 Archivo de entrada

```csv
Analito,Concentracion,Unidades,Tecnica
Indicador interno ZQ-42,15,mgr/l,SM 5210 B
Turbiedad,2.5,UNT,SM 2130 B
```

### 11.2 Extracción original

El motor detecta:

- estructura `larga`;
- encabezados: `Analito`, `Concentracion`, `Unidades`, `Tecnica`;
- dos resultados;
- `Indicador interno ZQ-42` no coincide con el catálogo (`matched=false`);
- unidad `mgr/l`.

### 11.3 Corrección del administrador

En la columna derecha:

- cambia `Indicador interno ZQ-42` por `Demanda bioquímica de oxígeno (DBO5)`;
- cambia `mgr/l` por `mg/L`;
- conserva la sección y los encabezados detectados.

La interfaz envía sólo los campos editables. No envía `matched` ni `column_headers`. El backend infiere el reconocimiento porque el nombre cambió y conserva los encabezados de la extracción.

### 11.4 Validación y reglas

Al validar, el perfil genera:

```text
alias de parámetro: indicador interno zq-42 → Demanda bioquímica de oxígeno (DBO5)
alias de unidad:    mgr/l → mg/L
firma de columnas:  layout=larga, parameter=analito, value=concentracion,
                    unit=unidades, method=tecnica
```

### 11.5 Uso en un informe nuevo

Se carga otro CSV con la misma estructura y el mismo texto `Indicador interno ZQ-42`. El motor:

- reconoce la tabla por su firma de columnas;
- aplica el alias de parámetro;
- aplica el alias de unidad;
- devuelve `parameter_name = Demanda bioquímica de oxígeno (DBO5)`;
- devuelve `unit = mg/L`;
- marca `match_method = aprendido`.

El resultado queda disponible para la revisión normal y, después, para la comparación normativa determinística.

---

## 12. Buenas prácticas

1. **Use informes reales y representativos.** No entrene con datos ficticios ni con documentos incompletos.
2. **Valide sólo cuando la versión corregida coincida con el informe original.** La validación es una declaración de calidad.
3. **Corrija el nombre canónico y la unidad estándar.** No invente variantes que no existan en el catálogo.
4. **Revise los conflictos.** Un conflicto indica que dos ejemplos proponen destinos distintos para el mismo alias.
5. **Desactive ejemplos obsoletos.** Si un laboratorio cambió de formato, el ejemplo antiguo puede dejar de ser útil.
6. **Documente el criterio en las notas.** Facilita la revisión por otro administrador.
7. **Pruebe con una carga nueva después de validar.** Confirme que las reglas se aplican antes de confiar en ellas.
8. **Mantenga ejemplos de distintos laboratorios y estructuras.** El aprendizaje generaliza mejor con variedad controlada.
9. **No use el módulo para corregir límites normativos.** Eso se hace en la base normativa, no en el entrenamiento.
10. **Recuerde que la IA no decide cumplimiento.** La comparación siempre la ejecuta el motor determinístico.

---

## 13. Errores frecuentes y cómo resolverlos

| Síntoma | Causa probable | Solución |
|---|---|---|
| `403` o tarjeta de acceso restringido | La cuenta no es administrador. | Solicite el cambio de rol a un administrador. |
| Formato no soportado | Extensión distinta de PDF, XLSX, XLSM, CSV o imagen compatible. | Convierta el archivo o use un formato admitido. |
| Archivo demasiado grande | Supera 20 MB. | Reduzca el tamaño o divídalo. |
| No se puede validar | La versión corregida no contiene resultados. | Agregue al menos una fila con parámetro y resultado. |
| Las reglas no se aplican | El ejemplo está pendiente, inactivo o fue descartado por conflicto. | Valide, active y revise conflictos. |
| El alias no se aprende | El nombre corregido es igual al original o la fila no está reconocida. | Corrija el nombre canónico y valide. |
| No se reconocen los encabezados | El encabezado es nuevo y no hay ejemplos validados de esa plantilla. | Cargue y valide un ejemplo de ese formato. |
| El archivo original no está disponible | El ejemplo fue eliminado o el archivo se movió. | Vuelva a cargar el informe. |
| El reanálisis cambió el estado | El ejemplo validado vuelve a pendiente. | Revise la nueva extracción y valide otra vez. |

---

## 14. Limitaciones

- **No es aprendizaje profundo.** No se reentrena un modelo ni se ajustan pesos; se aprenden reglas explícitas.
- **Depende de la calidad de los ejemplos.** Un ejemplo mal corregido puede producir reglas incorrectas o conflictos.
- **No corrige nombres fuera del catálogo.** Un alias aprendido sólo se aplica si el destino existe en el catálogo normativo.
- **No reemplaza la revisión humana.** La vista previa sigue siendo obligatoria antes de confirmar un informe.
- **No modifica la norma.** Límites, conversiones y estados quedan fuera del aprendizaje.
- **Los formatos muy distintos requieren ejemplos propios.** Una plantilla nueva puede necesitar uno o más ejemplos validados.
- **El OCR introduce ruido.** En documentos escaneados, la calidad del texto afecta el reconocimiento.
- **Los conflictos se descartan, no se resuelven automáticamente.** El administrador debe revisar y decidir qué ejemplo conservar.
- **La desactivación es la forma segura de revertir.** No existe un “deshacer” automático de reglas agregadas.

---

## 15. Verificación y pruebas

La suite del backend incluye pruebas específicas del módulo:

- acceso exclusivo de administrador y rechazo `403` a analistas;
- conservación de la extracción original frente a la corregida;
- aprendizaje de alias de parámetros y unidades;
- reconocimiento de encabezados y firmas de columnas en cargas nuevas;
- inferencia de `matched` con el payload parcial que envía la interfaz;
- exclusión de ejemplos desactivados;
- eliminación de ejemplos y archivos;
- exportación del conjunto;
- bloqueo de escalamiento de rol;
- extracción de tablas largas con código de parámetro, unidad, método, límite de detección y bloque de muestra, incluida una carga XLSX completa y etiquetas de muestra con el valor en la misma celda;
- clasificación de tablas anchas con filas de unidad y límite de detección, para evitar que la nueva detección las absorba.

Resultado de la última ejecución:

```text
65 passed, 1 warning
```

También se verificó la sintaxis del frontend con `node --check` y la compilación del backend con `compileall`.

---

## Anexo A. Glosario

| Término | Definición |
|---|---|
| Alias | Forma alternativa de escribir un parámetro o una unidad. |
| Firma de columnas | Combinación de layout y encabezados que identifica una plantilla de tabla. |
| Perfil | Conjunto de reglas generales derivadas de un ejemplo. |
| Voto | Aporte de un ejemplo a una posible regla. |
| Conflicto | Votos incompatibles para el mismo alias o encabezado. |
| Extracción determinística | Resultado reproducible obtenido sin modelos generativos. |
| `matched` | Indicador de que un parámetro fue reconocido en el catálogo. |
| `previous_versions` | Historial de extracciones archivadas por reanálisis. |

---

## Anexo B. Lista de verificación del entrenamiento

- [ ] La cuenta tiene rol administrador.
- [ ] El archivo es real, representativo y está completo.
- [ ] El formato y el tamaño son admitidos.
- [ ] La extracción original fue revisada.
- [ ] La versión corregida coincide con el informe original.
- [ ] Los nombres de parámetros son canónicos.
- [ ] Las unidades son estándar.
- [ ] Las secciones y encabezados se conservaron.
- [ ] El ejemplo se validó y está activo.
- [ ] Las reglas aprendidas no presentan conflictos.
- [ ] Se probó una carga nueva con estructura similar.
- [ ] El ejemplo quedó documentado con una nota.

---

**Fin del informe.**
