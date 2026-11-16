# Informe final: reconocimiento genérico de informes de laboratorio

**Proyecto:** AQUA NORM  
**Fecha:** 15/11/2026  
**Alcance:** extracción y estructuración de informes de laboratorio escaneados y digitales, usando el informe UNI como caso de prueba y validando con documentos de otros laboratorios.

---

## 1. Resumen ejecutivo

Se auditó y corrigió el flujo de análisis inteligente para que reconozca informes de laboratorio de distintos formatos sin reglas exclusivas para un laboratorio. El caso UNI, que antes no producía resultados utilizables, ahora se estructura correctamente: **7 resultados, 2 secciones, 2 tablas, 4 columnas**, conservando decimales, unidades, métodos y notación científica.

La mejora no se limita a UNI. Se probaron tres documentos adicionales:

| Documento | Páginas | Resultados | Tablas | Estado | Tiempo aproximado |
|---|---:|---:|---:|---|---:|
| UNI (escaneado) | 1 | 7 | 2 | `ok` | ~4 s (con caché); ~20 s en frío |
| LIM / Hidrolab (digital) | 2 | 29 | 7 | `ok` | 0,3 s |
| INACAL / CERTIMIN (digital) | 18 | 517 | 17 | `parcial` | 2,5 s |
| Informe escaneado de 20 páginas | 20 | 53 | 17 | `ok` | ~132–135 s |

La comparación normativa sigue siendo determinística y se ejecuta en Python. La IA sólo extrae e interpreta; **no calcula cumplimiento ni modifica límites oficiales**.

---

## 2. Causas por las que fallaba el informe UNI

El fallo no era una sola causa, sino la combinación de varias:

1. **PDF escaneado sin capa de texto.** Los extractores de tablas (PyMuPDF/pdfplumber) no encontraban texto ni rejilla; el documento quedaba sin resultados.
2. **OCR con un único modo de página.** Tesseract con `psm 6` trataba la página como un bloque uniforme y perdía la relación entre encabezados, filas y columnas de la tabla.
3. **Orientación, inclinación y contraste irregulares.** El escaneo tenía sombras y ruido; el texto pequeño de la tabla se binarizaba mal.
4. **Encabezados confundidos con títulos de sección.** Títulos como «RESULTADOS DE ANÁLISIS FISICO QUIMICO» se interpretaban como encabezado de columnas, desplazando o perdiendo filas.
5. **Varias tablas y secciones en la misma página.** Al cambiar de sección no se recalculaban las columnas ni se conservaba el título de la nueva sección.
6. **Abreviaturas y artefactos OCR.** «D.Q.O» no coincidía con el catálogo; «DBO;» conservaba un punto y coma; aparecían símbolos como `N*` en lugar de `N°`.
7. **Notación científica incompleta.** «15 x10⁶» y «11 x10⁷» perdían el exponente al leer la celda completa.
8. **Metadatos dispersos.** Etiquetas y valores en la misma línea o en líneas distintas, fechas en español («11 de Noviembre de 2014») y campos multilínea (proyecto, documento de consulta).

---

## 3. Soluciones implementadas

### 3.1 Preprocesamiento de imagen

En `backend/app/services/ai/ocr.py`:

- Detección de orientación con Tesseract OSD (`spa`, `eng`, `osd`).
- Corrección de inclinación (*deskew*) estimada por proyección de líneas.
- Conversión a escala de grises, reducción de ruido y mejora de contraste.
- Eliminación de sombras mediante fondo estimado.
- Binarización Otsu y adaptativa Sauvola para iluminación desigual.
- Renderizado a la **resolución nativa** del escaneo.
- Reintento a **300 DPI** sólo si la estructura obtenida es pobre.

### 3.2 Selección adaptativa de PSM

- Se evalúan `psm 4`, `psm 3` y `psm 6`.
- Se puntúa cada candidato por estructura de tabla, número de columnas, encabezados reconocidos y calidad del texto.
- `psm 4` tiene preferencia inicial; UNI selecciona `psm 4` y conserva las 4 columnas.
- La decisión queda registrada en el diagnóstico.

### 3.3 Reconstrucción de tablas

En `backend/app/services/ai/document.py`:

- Reconstrucción por coordenadas de palabras: agrupación en líneas, detección de bandas de columnas y matriz de celdas.
- Detección de rejilla y de tablas sin cuadrícula.
- Corrección de `_find_header_index` para no confundir títulos de sección con encabezados.
- Detección de títulos de sección de una sola celda y recuperación de la sección inicial antes del encabezado.
- Recálculo de columnas al encontrar un nuevo encabezado dentro de la misma página.
- Recuento de varias tablas por página.
- Conservación de la columna «Referencia» como método cuando no existe una columna «Método» explícita.

### 3.4 Valores y unidades

- Separación de valor y unidad dentro de la celda cuando vienen juntos.
- Conservación de decimales, signos `<`, `>`, `≤`, `≥`, unidades y texto original.
- Recuperación de exponentes científicos: se recorta la zona del exponente, se reconoce con `psm 7` y `psm 8` y se exige consenso entre lecturas. Sin certeza, se conserva el texto original.
- Alias añadidos para DQO: `dqo`, `d.q.o`, `d q o`, «demanda química de oxígeno».

### 3.5 Metadatos generales

En `backend/app/services/parsers.py` y `backend/app/services/ai/document.py`:

- Fechas numéricas y fechas escritas en español (`11 de Noviembre de 2014`, `17 de Noviembre del 2014`, `26 Setiembre 2016`).
- Título y número de informe en la misma línea, con o sin `N°`:
  - `INFORME DE ANÁLISIS N*157/2014/LIA/FIA/UNI`
  - `Informe de Análisis 395872/2024.0`
  - `INFORME DE ENSAYO AG1609269`
- Número en la línea siguiente cuando el título está solo.
- Etiqueta y valor en líneas distintas (`N° Muestra:` / `395872-1/2024.0`).
- Bloques de etiquetas apiladas (`SOLICITANTE`, `DOMICILIO LEGAL`, `SOLICITADO POR`) sin tomar la etiqueta como valor.
- Laboratorio: se prefiere el nombre real con sufijo legal (`Laboratorio Hidrolab S.A.C`, `CERTIMIN S.A.`) sobre la leyenda de acreditación.
- Tipo de muestra: se descartan códigos de protocolo (`IC-MON-016`) y se usa la descripción del agua (`Agua Superficial`).
- Procedencia: se combina dirección y punto de muestreo cuando ambos existen (`CC.PP Astobamba (CAP-02)`).
- Filtrado de rellenos (`---`, `N/A`, «sin dato») para no convertirlos en proyecto o documento de consulta.
- Responsable: nombre ubicado encima del cargo en la firma (`Raquel Rosales Torres` / `Jefe de Laboratorio`).
- Campos nuevos: solicitante, proyecto, hora de muestreo, fecha de análisis, documento de consulta y responsable.

### 3.6 IA multimodal opcional

En `backend/app/services/ai/llm.py` y `backend/app/services/ai/pipeline.py`:

- Desactivada por defecto (`AI_VISION_ENABLED=false`).
- Reutiliza el proveedor OpenAI u Ollama configurado.
- Envía el texto OCR y una imagen de la página sólo si hay autorización expresa (`AI_ALLOW_EXTERNAL_DOCUMENTS=true`).
- Se invoca como complemento cuando hay menos de 3 resultados o el documento no quedó `ok`.
- Añade filas y metadatos faltantes; **nunca reemplaza filas ya extraídas**.
- Las filas nuevas se marcan como `vision-ia` y requieren revisión humana.
- Rechaza valores que no parezcan un resultado de laboratorio y no completa datos ausentes.

### 3.7 Interfaz, exportaciones y avisos

- Formulario de metadatos ampliado en `frontend/assets/js/views/ai-analysis.js`.
- Indicador de capacidad «IA visual» en el panel.
- Exportaciones PDF/Excel con las nuevas etiquetas de metadatos (`backend/app/services/ai/reporting.py`).
- Aviso automático de metadatos no reconocidos (`metadata_missing`) y notas de revisión.
- Variables documentadas en `README.md`.

---

## 4. Archivos modificados

### Backend

| Archivo | Cambios principales |
|---|---|
| `backend/app/services/ai/ocr.py` | Preprocesamiento, sombras, binarización Sauvola, multi-PSM, matriz por coordenadas, exponentes científicos, diagnóstico OCR. |
| `backend/app/services/ai/document.py` | DPI nativo, reconstrucción de tablas, secciones, múltiples tablas, metadatos, fechas, render de páginas para visión, corrección de `methods_skipped`. |
| `backend/app/services/parsers.py` | Fechas en español, etiqueta/valor en líneas distintas, títulos y números, laboratorio, placeholders, solicitante, responsable. |
| `backend/app/services/ai/llm.py` | Análisis multimodal opcional, validación de la respuesta, filtrado de filas incompletas. |
| `backend/app/services/ai/pipeline.py` | Metadatos ampliados, complemento visual, avisos de datos faltantes. |
| `backend/app/services/ai/validation.py` | Marca de revisión para filas `vision-ia`. |
| `backend/app/services/ai/reporting.py` | Etiquetas de metadatos en PDF y Excel. |
| `backend/app/services/ai/service.py` | Actualización de metadatos sin borrar campos no enviados (`exclude_unset`). |
| `backend/app/services/ai/training.py` | Nuevos campos de metadatos en el entrenamiento. |
| `backend/app/services/normalizer.py` | Alias de DQO con puntos y espacios. |
| `backend/app/config.py` | DPI de OCR, estrategia de tablas, límites y configuración de visión. |
| `backend/app/schemas.py` | Campos nuevos en `AIMetadata`, `AITrainingMetadata` y capacidades de visión. |
| `backend/app/routers/ai.py` | Capacidades de visión en `/api/ai/capabilities`. |

### Frontend y documentación

| Archivo | Cambios principales |
|---|---|
| `frontend/assets/js/views/ai-analysis.js` | Formulario de metadatos, lectura de campos nuevos, indicador de IA visual. |
| `README.md` | Variables `AI_VISION_*` y política de privacidad. |
| `backend/tests/test_ai.py` | Regresiones de tabla UNI sintética, metadatos, DQO, visión y columnas «Referencia». |
| `backend/tests/test_ai_documents.py` | Regresión UNI real e integración del complemento visual. |

---

## 5. Tecnologías utilizadas

- **Backend:** Python 3, FastAPI, SQLAlchemy, Pydantic.
- **Lectura de documentos:** PyMuPDF, pdfplumber, pandas, openpyxl.
- **Imagen y OCR:** Pillow, NumPy, pytesseract, Tesseract 5.4.0 (`spa`, `eng`, `osd`).
- **Exportaciones:** reportlab, openpyxl.
- **Frontend:** JavaScript, Bootstrap.
- **Pruebas:** pytest.
- **Opcional:** OpenAI u Ollama para sugerencias de nombres y análisis multimodal.

---

## 6. Resultados por documento

### 6.1 UNI (caso de prueba)

- Estado: `ok`.
- Páginas: 1.
- Resultados: 7.
- Tablas: 2.
- Secciones: `RESULTADOS DE ANÁLISIS FISICO QUIMICO` y `RESULTADOS DE ANALISIS MICROBIOLOGICO`.
- OCR: `psm 4`, matriz de 41×4, confianza aproximada 0,886.

| Parámetro | Valor | Unidad | Método |
|---|---|---|---|
| D.Q.O | 340 | mg/L | Colorimétrico |
| pH | 6.90 | — | Electrodo |
| DBO; | 340 | mg/L | Winkler |
| Sólidos Disueltos | 485 | mg/L | Gravimétrico |
| Sólidos Suspendidos | 212 | mg/L | Gravimétrico |
| Coliformes Fecales | 15 x10^6 | NMP/100 mL | Tubos Múltiples |
| Coliformes Totales | 11 x10^7 | NMP/100 mL | Tubos Múltiples |

Metadatos reconocidos: informe `INFORME DE ANÁLISIS`, número `157/2014/LIA/FIA/UNI`, laboratorio `LABORATORIO DE INVESTIGACION DEL AGUA`, solicitante `CONSULTORES DE PROYECTOS DE INVERSION SAC`, tipo `Agua Residual`, fechas `2014-11-11`, `2014-11-12` y `2014-11-17`, hora `5:50 p.m.`.

### 6.2 LIM / Hidrolab

- Estado: `ok`.
- Páginas: 2.
- Resultados: 29.
- Tablas: 7.
- Resultados con método: 23 de 29.
- Tiempo: 0,3 s.

Metadatos reconocidos:

- Código de muestra: `395872-1/2024.0`.
- Informe: `Informe de Análisis`.
- Número: `395872/2024.0`.
- Laboratorio: `Laboratorio Hidrolab S.A.C`.
- Tipo y matriz: `Aguas naturales`.
- Procedencia: `CC.PP Astobamba (CAP-02)`.
- Solicitante: `CONSORCIO MANANTIAL PASCO`.
- Hora de muestreo: `12:45`.
- Fechas: muestreo `2024-07-04`, recepción `2024-07-05`, emisión `2024-07-16`.
- Responsable: `Raquel Rosales Torres`.

La columna «Referencia» se mapeó como método (`SM 3030 F, 3120 B`, `SM 2510 B`, etc.).

### 6.3 INACAL / CERTIMIN

- Estado: `parcial`.
- Páginas: 18.
- Resultados: 517.
- Tablas: 17.
- Tiempo: 2,5 s.

Metadatos reconocidos:

- Código: `CAP-01`.
- Informe: `INFORME DE ENSAYO`.
- Número: `JUL1151-1.R23`.
- Laboratorio: `CERTIMIN S.A`.
- Tipo y matriz: `Agua Superficial`.
- Solicitante: `CONSORCIO MANANTIAL PASCO`.
- Fecha de muestreo: `2023-07-13`.
- Documento de consulta: `Yanahuanca / Daniel Alcides Carrion / Pasco Monitoreo de Calidad de Agua Superficial`.
- Responsable: `EDGAR NINA VELÁSQUEZ`.

Quedaron pendientes la fecha de recepción y la fecha de emisión porque el diseño apila etiquetas y valores en columnas desordenadas. Se dejaron en `null` para no inventar datos.

### 6.4 Informe escaneado de 20 páginas

- Estado: `ok`.
- Páginas: 20.
- Resultados: 53.
- Tablas: 17.
- Tiempo: ~132–135 s.
- Métodos: OCR y OCR por texto.

Metadatos reconocidos: informe `INFORME DE ENSAYO`, número `AG1609269`, laboratorio `LABORATORIO DE CALIDAD AMBIENTAL`, tipo/matriz `Agua Superfial` (así figura en el documento), procedencia `Palmadera Alto`, solicitante `Municipalidad Distrital de Yauya`, hora `13:40`, fecha de análisis `2016-09-26`, referencia `Distrito de Yauya`.

Es un escaneo de baja calidad: algunos nombres de parámetros contienen ruido OCR y requieren revisión humana. No se completaron valores faltantes.

---

## 7. Verificación

- **Suite de pruebas:** `109 passed, 1 skipped`.
  - El `skip` corresponde a una prueba que simula la ausencia de Tesseract; el entorno sí lo tiene instalado.
- **Compilación:** `python -m compileall` sin errores.
- **Sintaxis del frontend:** `node --check frontend/assets/js/views/ai-analysis.js` sin errores.
- **Módulos existentes verificados:** análisis manual, biblioteca de ejemplos, entrenamiento exclusivo de administrador, comparación normativa, exportaciones PDF/Excel, carga de informes y autenticación.
- **Compatibilidad:** los campos nuevos de metadatos son opcionales y las actualizaciones usan `exclude_unset`, por lo que no borran datos existentes.

---

## 8. Pendientes y recomendaciones

1. **Fechas de INACAL:** el diseño apila etiquetas y valores; conviene añadir alineación por coordenadas para asociar cada etiqueta con su valor. Mientras tanto, se conservan en `null` con aviso.
2. **Métodos en INACAL:** los métodos están en tablas separadas; hoy se omiten para no confundirlos con resultados. Se podría mapear por código de servicio en una mejora futura.
3. **Calidad del escaneo de 20 páginas:** revisar manualmente los parámetros con ruido OCR. La IA visual ayudaría, pero está desactivada.
4. **IA multimodal:** requiere proveedor con capacidad de imagen, `AI_VISION_ENABLED=true` y, si es externo, `AI_ALLOW_EXTERNAL_DOCUMENTS=true`. No se activó por defecto por privacidad.
5. **Word/LibreOffice:** no están disponibles en el entorno, por lo que no se pudo verificar visualmente el archivo `.docx` de la guía.
6. **Control de versiones:** el proyecto no es un repositorio git; los cambios están sólo en el entorno local.

---

## 9. Conclusión

El reconocimiento dejó de depender de un formato concreto. La combinación de preprocesamiento adaptativo, selección de PSM, reconstrucción de tablas por coordenadas, recuperación de exponentes y extracción genérica de metadatos permitió que UNI funcione y que LIM, INACAL y un escaneo de 20 páginas se estructuren sin reglas exclusivas.

La IA se mantiene como complemento opcional y validado. La decisión normativa sigue siendo determinística, trazable y separada de la interpretación del documento.
