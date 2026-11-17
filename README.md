<<<<<<< HEAD
# AQUA NORM

Aplicación web para cargar informes de laboratorio de agua, normalizar sus
resultados y compararlos automáticamente con la normativa peruana:

- **D.S. N.° 031-2010-SA** — Reglamento de la Calidad del Agua para Consumo Humano.
- **D.S. N.° 004-2017-MINAM** — Estándares de Calidad Ambiental (ECA) para Agua.

El sistema separa estrictamente ambos alcances: el D.S. 031 se usa para agua de
consumo humano y el D.S. 004 para cuerpos de agua (ECA). No mezcla límites de una
norma con la otra.

> **Aviso:** la base normativa incluida es una transcripción de apoyo. Antes de
> usarla para decisiones oficiales, valide cada valor contra el texto publicado
> en el diario oficial o la entidad competente. La aplicación conserva la
> versión, la etiqueta normativa y la subcategoría en cada análisis para mantener
> la trazabilidad.

## Funcionalidades

- Panel de control con indicadores de cumplimiento, tendencia mensual, análisis
  recientes y parámetros con más incumplimientos.
- Carga de informes **PDF, XLSX, XLSM y CSV**, con extracción de metadatos,
  detección de encabezados, separación de valor/unidad y marcas de revisión.
- **Análisis con IA** para informes PDF, Excel, CSV e imágenes escaneadas:
  reconocimiento de tablas, parámetros, valores, unidades, fechas, muestras y
  trazabilidad por página, con vista previa corregible antes de guardar.
- Carga por lotes de varios documentos sin un límite arbitrario de archivos:
  cada documento se procesa por separado, con progreso y estado individual, y
  las muestras nunca se mezclan.
- **Análisis manual** para registrar resultados fila por fila sin cargar
  documentos: usa el mismo catálogo, motor determinístico y reportes que el
  análisis con IA.
- **Entrenamiento y mejora de IA** (sólo administradores): carga de informes
  reales, revisión en dos columnas (extracción original y versión corregida),
  validación de ejemplos y aprendizaje de alias, encabezados y plantillas de
  columnas que se aplican a informes similares.
- Catálogo de parámetros con alias, normalización de nombres, unidades y bases
  de expresión (por ejemplo `NO3`, `NO3-N`, `NH3`, `NH3-N`, `CaCO3`).
- Comparación automática con estados `CUMPLE`, `NO CUMPLE`, `NO EVALUABLE` y
  `NO SE ENCUENTRA EN EL INFORME`. La comparación incluye todos los parámetros
  aplicables de la norma, aunque el informe no los reporte.
- Soporte de operadores `<`, `≤`, `>`, `≥`, mínimos, máximos, rangos, ausencia,
  presencia, variación y reglas especiales.
- Reglas condicionales del D.S. 031 (nitritos según exposición, cloro residual
  en red de distribución, coliformes por área) y reglas especiales del amonio
  del D.S. 004 con interpolación según pH, temperatura y salinidad.
- Tabla comparativa de ocho columnas: N.°, parámetro normativo, resultado del
  informe, unidad, límite normativo, estado, referencia normativa y
  observaciones.
- Exportación a **PDF** y **Excel** con resumen, resultados y trazabilidad, de
  forma individual o consolidada. El reporte consolidado mantiene cada muestra
  en su propia sección u hoja.
- Historial de informes y análisis, filtros por estado y búsqueda.
- Base normativa editable por administradores: categorías, subcategorías y
  límites.
- Autenticación JWT con roles `admin` y `analyst`, auditoría de acciones y
  configuración de cuenta.
- Interfaz responsive en español, con Bootstrap 5 y Chart.js.

## Arquitectura

```text
backend/
  app/
    main.py            # aplicación FastAPI, estáticos y SPA
    config.py          # configuración por variables de entorno
    database.py        # SQLAlchemy y sesión
    models.py          # modelos ORM
    schemas.py         # esquemas Pydantic
    security.py        # hash de contraseñas y JWT
    deps.py            # autenticación y permisos
    routers/           # auth, informes, análisis, normativa, reportes, IA, entrenamiento
    services/
      parsers.py       # extracción CSV/XLSX/PDF
      normalizer.py    # parámetros, unidades, valores y bases
      comparison.py    # motor de comparación normativa
      reports.py       # exportación PDF/Excel
      seed.py          # carga idempotente de normas y usuarios demo
      ai/
        document.py    # detección de tablas y estructura del documento
        matching.py    # coincidencia semántica segura de parámetros
        validation.py  # estandarización, deduplicación y validación
        pipeline.py    # orquestación extracción → normalización → validación
        service.py     # persistencia, confirmación y comparación
        learning.py    # reglas aprendidas de ejemplos validados
        training.py    # ejemplos, corrección, validación y exportación
        reporting.py   # exportaciones IA con trazabilidad
        ocr.py         # OCR opcional (Tesseract), degradación controlada
        llm.py         # asistencia opcional de lenguaje, desactivada por defecto
    data/
      ds031.json       # semilla D.S. 031-2010-SA
      ds004.json       # semilla D.S. 004-2017-MINAM
  tests/               # pruebas con pytest
  tools/               # generadores de datos y ejemplos
frontend/
  index.html
  assets/css/styles.css
  assets/js/           # SPA modular (ES modules)
    views/             # vistas de la aplicación (analisis-ia.js, training.js, …)
samples/               # CSV, XLSX y PDF de ejemplo
storage/               # cargas y exportaciones temporales (se crea al iniciar)
```

El backend sirve la SPA y la API desde el mismo origen. El frontend usa módulos
ES nativos y CDN para Bootstrap y Chart.js; **no requiere Node.js en ejecución**.

### Documentación

- [Guía de usuario](AQUA_NORM_Guia_de_Usuario_v1.0.docx): recorrido funcional completo.
- [Informe técnico de entrenamiento de IA](Informe_Entrenamiento_IA_AQUA_NORM_v1.1.docx):
  cómo se carga, corrige, valida y aplica el conocimiento del módulo.
- [Versión Markdown del informe](INFORME_ENTRENAMIENTO_IA.md): mismo contenido en texto.

## Requisitos

- Python 3.12 o superior.
- SQLite para desarrollo (incluido en Python).
- PostgreSQL 16 o superior para producción (opcional).
- Docker y Docker Compose (opcional, para despliegue).
- OCR opcional para imágenes y PDF escaneados: `pytesseract` + el binario de
  Tesseract con los paquetes de idioma `spa` y `eng`. Sin OCR el resto del módulo
  de IA sigue funcionando.

## Instalación local

Desde la raíz del proyecto, en PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend\requirements.txt
# Opcional: OCR para imágenes y PDF escaneados
# pip install -r backend\requirements-ai.txt

cd backend
Copy-Item .env.example .env
```

Edite `backend/.env` si desea cambiar la clave secreta, la base de datos o las
credenciales demo. En desarrollo, SQLite se crea automáticamente en
`backend/aqua_norm.db` y las normas se cargan al primer arranque.

### OCR para PDF escaneados e imágenes (Windows)

`pip install pytesseract` **no instala Tesseract**: son dos componentes distintos.

1. Instale el motor con el instalador oficial (winget) o descárguelo de
   <https://github.com/UB-Mannheim/tesseract/wiki>:

   ```powershell
   winget install --id UB-Mannheim.TesseractOCR --exact
   ```

2. Instale las dependencias Python del OCR:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r backend\requirements-ai.txt
   ```

3. Descargue los idiomas `spa` y `eng` en `storage/tessdata`. Así no hace falta
   ejecutar como administrador ni escribir en `C:\Program Files`:

   ```powershell
   .\.venv\Scripts\python.exe backend\tools\setup_ocr.py
   ```

   El script detecta Tesseract, descarga sólo los idiomas que falten, combina los
   archivos del sistema con los del proyecto y ejecuta una prueba real de OCR.

4. Compruebe el estado desde el panel **Análisis inteligente con IA → Diagnóstico
   de OCR → Comprobar**, o por API:

   ```powershell
   curl.exe -H "Authorization: Bearer <token>" http://127.0.0.1:8000/api/ai/diagnostics
   ```

Si Tesseract está en una ruta no habitual, defina `TESSERACT_CMD` en
`backend/.env` (por ejemplo
`C:\Program Files\Tesseract-OCR\tesseract.exe`). Si los idiomas están en otro
directorio, defina `TESSDATA_DIR`. El detector también busca
`storage/tessdata`, `TESSDATA_PREFIX` y las rutas estándar del sistema.

### OCR en el servidor de producción (Ubuntu/Docker)

```bash
sudo apt update
sudo apt install -y tesseract-ocr tesseract-ocr-spa tesseract-ocr-eng
python -m pip install -r backend/requirements-ai.txt
python backend/tools/setup_ocr.py --check
```

El `Dockerfile` incluido ya instala esos paquetes de sistema y
`backend/requirements-ai.txt`; no hace falta añadir nada para desplegar con OCR.

El diagnóstico debe informar `status: ok`, el binario con su versión y los
idiomas `spa`, `eng` y `osd`. Si el contenedor se ejecuta sin red, copie
`spa.traineddata` y `eng.traineddata` a `storage/tessdata` durante el build.

### Ejecutar

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

También puede usar:

```powershell
..\.venv\Scripts\python.exe run.py
```

Abra:

- Aplicación: <http://127.0.0.1:8000>
- Documentación interactiva de la API: <http://127.0.0.1:8000/api/docs>
- Estado del servicio: <http://127.0.0.1:8000/api/health>

### Credenciales de demostración

| Rol | Correo | Contraseña |
|---|---|---|
| Administrador | `admin@aquanorm.pe` | `Admin123!` |
| Analista | `analista@aquanorm.pe` | `Analista123!` |

Cambie estas credenciales y la `SECRET_KEY` antes de cualquier despliegue real.
El registro público crea usuarios con rol `analyst`; las operaciones de la base
normativa requieren rol `admin`.

## Flujo de uso

1. Inicie sesión.
2. Elija una de las dos modalidades de análisis:
   - **Análisis con IA**: suba uno o varios documentos (PDF, XLSX, XLSM, CSV o
     imágenes), revise la vista previa de cada uno, corrija nombres, valores y
     unidades, y confirme los informes.
   - **Análisis manual**: seleccione la norma, complete los datos de la muestra
     y registre los resultados fila por fila. No se cargan archivos.
3. Seleccione la norma y, cuando corresponda, la subcategoría y la condición.
   - Para el D.S. 031 puede analizar toda la norma o una subcategoría y elegir
     una condición cuando corresponda.
   - Para el D.S. 004 debe elegir una subcategoría (A1, A2, A3, B1, B2, C1–C4,
     D1-NR, D1-R, D2, E1, E2-CS, E2-S, E3-E, E3-M).
   - Para el amonio del D.S. 004 complete pH, temperatura y, si corresponde,
     salinidad. Sin esos datos el resultado se marca `NO EVALUABLE`.
4. Ejecute la comparación y revise la tabla de ocho columnas, las métricas y las
   conclusiones automáticas. Los parámetros aplicables que el informe no
   contiene aparecen como `NO SE ENCUENTRA EN EL INFORME`, con su límite
   normativo y sin valor asignado.
5. Exporte el resultado a PDF o Excel. En **Reportes** puede seleccionar varios
   análisis y generar un reporte consolidado.
6. Consulte **Historial**, **Comparación normativa** y **Reportes** para
   recuperar, recalcular o exportar análisis anteriores.
7. Si su cuenta es **administrador**, use **Entrenamiento de IA** para cargar
   informes reales, validar la extracción y enseñar patrones reutilizables al
   motor. La opción no se muestra a los analistas y el backend rechaza su acceso.

Los archivos de `samples/` permiten probar el flujo completo:

- `samples/informe_laboratorio.csv`
- `samples/informe_laboratorio.xlsx`
- `samples/informe_laboratorio.pdf`

### Análisis con IA

La sección **Análisis con IA** (`/analisis-ia`) es la modalidad principal para
documentos de laboratorio con estructuras y formatos distintos:

1. **Subir** uno o varios archivos PDF, XLSX, XLSM, CSV o imágenes (PNG, JPG,
   TIFF, BMP, WEBP). No hay un límite arbitrario de documentos; el tiempo total
   depende de las páginas, las tablas, el OCR y los recursos del servidor.
2. **Seguir el lote**: el panel muestra el total de documentos, los completados,
   los que están en proceso, los pendientes y los que presentaron error. Cada
   documento se procesa por separado y un error no afecta a los demás.
3. **Analizar**: el backend detecta la tabla, los encabezados, las muestras, los
   parámetros, los valores, las unidades, los métodos y la ubicación (página y
   tabla). Los valores originales se conservan siempre.
4. **Revisar la vista previa**: corregir nombres, valores, unidades, fechas,
   códigos de muestra o excluir filas. Cada fila muestra su confianza, su estado
   de coincidencia y las alertas de validación.
5. **Guardar correcciones** si desea continuar después; la extracción queda
   registrada y puede retomarse desde la lista de análisis recientes.
6. **Confirmar**: se crea un informe normal (o uno por código de muestra) con los
   resultados revisados. Las muestras de control/QC se excluyen por defecto y
   pueden incluirse explícitamente.
7. **Seleccionar la norma**: D.S. 031-2010-SA o D.S. 004-2017-MINAM. Para el
   D.S. 004 es obligatorio elegir subcategoría; para el D.S. 031 se puede elegir
   una condición cuando corresponda.
8. **Comparar y exportar**: la evaluación numérica la ejecuta el mismo motor
   determinístico de comparación. El resultado incluye tabla extraída, tabla
   estandarizada, tabla comparativa de ocho columnas, listas de `CUMPLE`,
   `NO CUMPLE`, `NO EVALUABLE` y `NO SE ENCUENTRA EN EL INFORME`, porcentaje de
   cumplimiento, observaciones técnicas, conclusiones automáticas y
   trazabilidad; se exporta a PDF y Excel, de forma individual o consolidada.

La IA **no evalúa límites normativos**: sólo estructura y sugiere coincidencias.
Toda comparación numérica usa la base normativa verificada y el motor
determinístico. Si un dato falta, la unidad es incompatible o el valor es
ambiguo, el resultado es `NO EVALUABLE`; nunca se inventan valores.

#### Formatos y reconocimiento

- **PDF con texto**: extracción de tablas con PyMuPDF y, cuando no hay
  cuadrícula completa, reconstrucción por coordenadas de palabras y respaldo de
  texto. Se reconocen tablas anchas (parámetro × muestras), largas (una fila por
  resultado) y **transpuestas** (parámetros en filas y una columna por muestra),
  encabezados partidos en varias líneas, unidades dentro de la celda de
  resultado y columnas auxiliares de unidad/detección.
- **Tablas partidas entre páginas**: el encabezado de la tabla se conserva como
  contexto para la página siguiente, de modo que una tabla que continúa sin
  repetir títulos no pierde filas.
- **Varios informes en un mismo PDF**: se separan por título y número de
  informe. Dos informes que repiten el mismo código de muestra no se fusionan;
  al confirmar se crea un informe por cada uno.
- **Tablas con código y bloque de muestra**: en informes como
  `CÓD. | PARÁMETRO | UNIDAD DE MEDIDA | MÉTODO | LÍMITE DE DETECCIÓN | MUESTRA`
  se reconoce el código interno del parámetro (`SM13`, `FQ03`, `NU04`) como
  `parameter_code`, se conserva el límite de detección y se extrae el código de
  muestra de un bloque de metadatos de varias filas (`Código de cliente`,
  `Código de laboratorio`, `Fecha de muestreo`). Si el resultado está en una
  columna sin encabezado explícito, la columna se elige por el contenido de sus
  celdas, no por su posición fija. Las filas de título de sección
  (`SM | SERVICIOS DE MUESTREO Y MEDICIÓN`) se usan como contexto y no se
  confunden con resultados.
- **Encabezados equivalentes**: se reconocen `PARÁMETRO`/`ANALITO`/
  `DETERMINACIÓN`/`DESCRIPCIÓN`, `RESULTADO`/`VALOR`/`CONCENTRACIÓN`,
  `UNIDAD`/`UNIDAD DE MEDIDA` y `MÉTODO`/`TÉCNICA`/`PROCEDIMIENTO`. Una columna
  llamada «Descripción» o «Método» no descarta la página completa: sólo se omite
  una tabla cuando su estructura es realmente de métodos o de taxonomía.
- **Excel/CSV**: lectura de todas las hojas, detección de encabezados y
  separación de valor/unidad. Los archivos con varias muestras generan un
  informe por muestra al confirmar.
- **Imágenes y PDF escaneado**: OCR opcional mediante Tesseract, con detección
  automática del ejecutable, corrección de orientación EXIF/OSD (sólo con
  confianza suficiente), corrección de inclinación fina, escala de grises,
  reducción de ruido, autocontraste, ampliación de imágenes pequeñas y
  binarización de Otsu como reintento. La tabla se reconstruye por anclas de
  columna a partir de las coordenadas de las palabras, conservando `<`, `>`,
  `≤`, `≥`, decimales y notación científica. Si falta Tesseract, PyMuPDF o un
  idioma, el diagnóstico indica exactamente qué componente falta y no se
  inventan resultados. El OCR no se aplica a páginas que ya produjeron
  resultados.
- **Diagnóstico administrativo**: `GET /api/ai/diagnostics` y el panel de OCR
  muestran el estado de `pytesseract`, el binario, su versión y ruta, los
  idiomas instalados, PyMuPDF, Pillow, NumPy y una prueba real de reconocimiento.
- **Filtrado**: fechas, horas, notas y etiquetas (`Nota`, `Observación`) no se
  tratan como resultados; las tablas de métodos y taxonomía se omiten.
- **Valores originales**: se conservan decimales, signos, operadores (`<`, `>`,
  `≤`, `≥`), unidades y notación científica. La incertidumbre declarada
  (`0.50 ± 0.05`) se conserva aparte sin alterar el valor central.
- **Coincidencia semántica segura**: se normalizan nombres y alias, pero no se
  equiparan parámetros peligrosamente parecidos. Por ejemplo, no se igualan
  coliformes `NMP` con `UFC`, ni fracciones disuelto/total, libre/total, o
  métodos distintos. Los símbolos químicos desconocidos permanecen sin
  coincidencia en lugar de asignarse por parecido.

#### Diagnóstico y reintento

Cada extracción conserva un diagnóstico por documento (`document`): estado
(`ok`, `parcial`, `sin_resultados`, `error`), páginas y páginas procesadas,
método usado por página, caracteres de texto extraídos, tablas interpretadas,
parámetros reconocidos, tiempo, errores, notas y motivo del fallo. La vista
previa muestra ese panel con el detalle por página y los informes detectados.

Si un documento no se reconoce, **no se descarta**: queda registrado con su
motivo y puede reprocesarse con otro método desde la vista previa o con
`POST /api/ai/{id}/retry?method=...`:

| Método | Uso |
|---|---|
| `auto` | Texto digital, reconstrucción de tablas y OCR sólo si hace falta. |
| `texto` | Sólo capa de texto seleccionable; no aplica OCR. |
| `ocr` | Fuerza OCR en las páginas (requiere Tesseract). |
| `visual` | Reconstruye la tabla por coordenadas de palabras. |


#### Lotes y reportes consolidados

- Cada documento del lote genera su propia extracción y, al confirmar, sus
  propios informes. Un archivo puede contener varias muestras: el sistema crea
  un informe por código de muestra y conserva la separación.
- Los estados del lote son pendiente, procesando, completado (extraído, en
  revisión o confirmado) y error. Un archivo con error no modifica los
  resultados de los demás.
- Solo se consolidan análisis confirmados. Si el lote aún no tiene ninguno, la
  exportación se rechaza con un mensaje claro.
- `GET /api/ai/batches/{batch_id}/pdf` y `.../xlsx` generan el reporte del lote:
  el PDF abre una sección por muestra y el Excel una hoja de resumen más una
  hoja por muestra.
- La comparación incluye todos los parámetros aplicables de la norma, aunque el
  informe no los contenga. Los ausentes aparecen como
  `NO SE ENCUENTRA EN EL INFORME`, con su límite y referencia, sin valor de
  laboratorio.

#### Configuración de IA

Las variables se definen en `backend/.env` (ver `.env.example`):

| Variable | Valor por defecto | Descripción |
|---|---|---|
| `AI_ENABLED` | `true` | Activa el módulo de análisis inteligente. |
| `AI_OCR_ENABLED` | `true` | Permite usar OCR si el motor está disponible. |
| `AI_OCR_LANG` | `spa+eng` | Idiomas de Tesseract; se pueden combinar con `+`. |
| `AI_MIN_CONFIDENCE` | `0.55` | Confianza mínima para aceptar una coincidencia automática. |
| `AI_REVIEW_CONFIDENCE` | `0.80` | Por debajo de este valor la fila se marca para revisión. |
| `AI_MAX_PAGES` | `60` | Límite de páginas procesadas en PDF. |
| `AI_MAX_PAGES_OCR` | `25` | Límite de páginas con OCR. |
| `AI_MAX_ROWS` | `5000` | Límite de filas procesadas. |
| `AI_MAX_SECONDS` | `240` | Presupuesto de tiempo por documento; al agotarse se conserva lo extraído. |
| `AI_PDF_TABLE_STRATEGY` | `lines` | Estrategia inicial de detección de tablas (`lines` o `text`). |
| `AI_LAYOUT_RECONSTRUCTION` | `true` | Reconstruye tablas por coordenadas cuando no hay cuadrícula completa. |
| `AI_OCR_MIN_CHARS` | `80` | Texto mínimo por página para considerar que no es escaneada. |
| `AI_OCR_IMAGE_COVERAGE` | `0.35` | Cobertura de imagen que sugiere una página escaneada. |
| `AI_OCR_DPI` | `300` | Resolución de renderizado para OCR. |
| `TESSERACT_CMD` | (auto) | Ruta del ejecutable de Tesseract si no está en el `PATH`. |
| `TESSDATA_DIR` | `storage/tessdata` | Directorio con `spa.traineddata`, `eng.traineddata`, etc. |
| `AI_LLM_ENABLED` | `false` | Activa la asistencia opcional de lenguaje. |
| `AI_LLM_PROVIDER` | `none` | `none`, `openai` u `ollama`. |
| `AI_LLM_BASE_URL` | `https://api.openai.com/v1` | URL del proveedor. |
| `AI_LLM_MODEL` | `gpt-4o-mini` | Modelo a consultar. |
| `AI_LLM_API_KEY` | vacío | Clave del proveedor externo. |
| `AI_LLM_TIMEOUT` | `30` | Tiempo máximo de espera (segundos). |
| `AI_LLM_MAX_ITEMS` | `25` | Máximo de nombres enviados por solicitud. |
| `AI_ALLOW_EXTERNAL_DOCUMENTS` | `false` | Autoriza enviar nombres de parámetros a un proveedor externo. |
| `AI_VISION_ENABLED` | `false` | Activa el análisis multimodal opcional (texto OCR + imagen de página). |
| `AI_VISION_MODEL` | `gpt-4o-mini` | Modelo con capacidad de imagen. |
| `AI_VISION_MAX_PAGES` | `3` | Máximo de páginas enviadas al análisis multimodal. |
| `AI_VISION_MAX_SIDE` | `1800` | Lado máximo de la imagen enviada, en píxeles. |

Cuando se trunca un documento por los límites anteriores, la vista previa lo
informa como advertencia; no se completan ni se inventan las filas omitidas.

#### Privacidad

- El procesamiento local (PyMuPDF, pdfplumber, pandas, OCR) es el comportamiento
  por defecto.
- El proveedor de lenguaje está desactivado por defecto. Aunque se active, sólo
  recibe **nombres de parámetros y el catálogo canónico**, nunca valores,
  metadatos ni el documento completo.
- El análisis multimodal está desactivado por defecto. Cuando se activa, envía
  el texto OCR y una imagen de la página; se usa sólo como complemento, sus
  filas se marcan para revisión y nunca sustituyen datos ya extraídos.
- Para proveedores externos se exige además
  `AI_ALLOW_EXTERNAL_DOCUMENTS=true`, de modo que ningún documento confidencial
  se envía a un servicio externo sin autorización explícita.

## Análisis manual

La vista **Análisis manual** (`/analisis-manual`) permite registrar resultados
sin cargar documentos. Es la modalidad secundaria, útil cuando el informe está
escaneado sin OCR, solo se dispone de algunos resultados o el formato no puede
interpretarse con seguridad.

1. **Datos de la muestra**: código de muestra y nombre del informe son
   obligatorios; laboratorio, fechas y notas son opcionales. El código no es una
   clave única: dos registros con el mismo código crean informes independientes.
2. **Norma**: seleccione D.S. 031-2010-SA o D.S. 004-2017-MINAM. Para el
   D.S. 004 la subcategoría es obligatoria; para el D.S. 031 puede elegir una
   condición cuando corresponda.
3. **Parámetros**: pulse **Cargar parámetros de la norma** para prellenar
   nombres y unidades, y agregue, edite o elimine filas. Las filas con nombre
   pero sin resultado se tratan como parámetros ausentes; las filas
   completamente vacías se ignoran.
4. **Comparar y exportar**: se usa el mismo motor y los mismos reportes que en
   el análisis con IA. Las filas ausentes se muestran como
   `NO SE ENCUENTRA EN EL INFORME`, sin valor asignado; nunca se rellenan con
   cero ni con el límite normativo.

## Entrenamiento y mejora de IA (sólo administradores)

La vista **Entrenamiento de IA** (`/entrenamiento-ia`) permite mejorar el
reconocimiento del motor con informes reales. Es exclusiva del rol `admin`: no
aparece en el menú de los analistas, un acceso directo por URL muestra una
tarjeta de acceso restringido y todos los endpoints responden `403` a cualquier
otro rol.

1. **Cargar ejemplos**: suba PDF, XLSX, XLSM, CSV o imágenes (hasta 20 MB por
   archivo) y clasifíquelos por laboratorio, tipo de informe y estructura. El
   archivo original se conserva con un identificador único.
2. **Revisar en dos columnas**: a la izquierda queda la extracción original de
   la IA, inmutable; a la derecha, la versión corregida. El administrador puede
   corregir nombres, códigos de parámetro, valores, unidades, límites de
   detección, métodos, fechas, número de informe, muestra y procedencia, agregar
   resultados faltantes o eliminar filas incorrectas.
3. **Guardar como ejemplo validado**: guarda la versión corregida y deriva un
   perfil reutilizable. La extracción original nunca se sobrescribe; ambas
   versiones quedan disponibles para trazabilidad.
4. **Aplicar el aprendizaje**: sólo los ejemplos `validado` y activos alimentan
   las reglas. El motor aprende alias de parámetros y unidades, sinónimos de
   encabezados (`PARÁMETRO/ANALITO/DETERMINACIÓN`,
   `RESULTADO/VALOR/CONCENTRACIÓN`, `UNIDAD/UNIDADES`,
   `MÉTODO/TÉCNICA/PROCEDIMIENTO`), firmas de columnas y títulos de sección.
5. **Generalizar sin memorizar**: las reglas se aplican a informes con
   estructuras similares, no a un documento concreto. Si dos ejemplos proponen
   destinos distintos para el mismo alias, la regla se descarta y se informa
   como conflicto; nunca se adivina.
6. **Administrar la biblioteca**: busque, filtre, desactive, reactive o elimine
   ejemplos. Desactivar un ejemplo lo excluye del aprendizaje sin borrar su
   historial. **Reanalizar** vuelve a extraer el archivo y archiva la extracción
   anterior en `previous_versions`.
7. **Exportar el conjunto**: descarga un JSON con archivos, clasificación,
   extracción original, versión corregida y perfil aprendido.

El entrenamiento **no modifica límites normativos, conversiones ni estados de
cumplimiento**. Sólo influye en el reconocimiento y la estandarización. La
extracción de entrenamiento es determinística y no envía documentos a servicios
externos.

## Motor de comparación

El motor (`backend/app/services/comparison.py`) sigue estas reglas:

1. Normaliza el nombre del parámetro contra el catálogo y conserva el nombre
   original si no hay coincidencia.
2. Selecciona los límites de la norma y, si aplica, de la subcategoría y de la
   condición indicada.
3. Convierte unidades compatibles (por ejemplo `mg/L` ↔ `µg/L`,
   `UFC/mL` ↔ `UFC/100 mL`).
4. Convierte bases de expresión cuando corresponde (`NO3` ↔ `NO3-N`,
   `NO2` ↔ `NO2-N`, `NH3` ↔ `NH3-N`).
5. Evalúa el valor según el operador normativo.
6. Si falta un dato imprescindible, la unidad no es compatible o el valor es
   ambiguo, devuelve `NO EVALUABLE` con una observación; **no inventa** un
   resultado ni una unidad.
7. Agrega una fila por cada parámetro normativo aplicable que el informe no
   reporta, con su límite y referencia, `report_result_id` vacío y estado
   `NO SE ENCUENTRA EN EL INFORME`. Esas filas no se eliminan, no se marcan como
   conformes y no reciben valor.

El porcentaje de cumplimiento se calcula como:

```text
CUMPLE / (CUMPLE + NO CUMPLE) × 100
```

Los resultados `NO EVALUABLE` y los parámetros `NO SE ENCUENTRA EN EL INFORME`
se excluyen del denominador y se informan por separado. Las métricas
`total_applicable` (parámetros normativos únicos), `found` (informados) y
`not_found` (ausentes) describen el alcance completo de la comparación.

### Reglas especiales incluidas

- **D.S. 031**
  - Nitritos con límites condicionales por exposición corta/larga.
  - Cloro residual libre con rango y condición de red de distribución.
  - Coliformes con condiciones por área de muestreo.
- **D.S. 004**
  - Amonio en agua dulce según pH y temperatura (tabla e interpolación).
  - Amonio en agua marina según pH, temperatura y salinidad (10, 20 y 30).
  - Combinaciones no cubiertas por la tabla se marcan `NO EVALUABLE`.

## API principal

Todas las rutas, excepto el inicio de sesión y el registro, requieren
`Authorization: Bearer <token>`.

| Método | Ruta | Descripción |
|---|---|---|
| `POST` | `/api/auth/login` | Iniciar sesión. |
| `POST` | `/api/auth/register` | Registrar analista. |
| `GET` | `/api/auth/me` | Usuario autenticado. |
| `GET` | `/api/normatives` | Normativas con categorías y subcategorías. |
| `GET` | `/api/normatives/{id}/limits` | Límites con búsqueda y filtros. |
| `POST` | `/api/reports/upload` | Subir y extraer un informe. |
| `POST` | `/api/reports` | Guardar un informe y sus resultados. |
| `GET` | `/api/reports` | Listar informes paginados. |
| `GET` | `/api/ai/capabilities` | Capacidades, formatos y estado resumido del OCR. |
| `GET` | `/api/ai/diagnostics?test=true\|false` | Diagnóstico de Tesseract, idiomas, PyMuPDF, Pillow, NumPy y prueba de OCR. |
| `POST` | `/api/ai/extract` | Analizar un documento con IA. |
| `POST` | `/api/ai/extract-batch` | Analizar varios documentos como lote independiente. |
| `GET` | `/api/ai/batches/{batch_id}` | Estado y progreso por documento del lote. |
| `GET` | `/api/ai/batches/{batch_id}/pdf` | Exportar el lote confirmado a PDF consolidado. |
| `GET` | `/api/ai/batches/{batch_id}/xlsx` | Exportar el lote confirmado a Excel consolidado. |
| `GET` | `/api/ai` | Listar extracciones inteligentes. |
| `GET` | `/api/ai/{id}` | Obtener una extracción con sus ítems. |
| `PUT` | `/api/ai/{id}` | Guardar correcciones de la vista previa. |
| `POST` | `/api/ai/{id}/retry?method=auto\|texto\|ocr\|visual` | Reprocesar el archivo original con otro método, conservando el diagnóstico. |
| `DELETE` | `/api/ai/{id}` | Eliminar una extracción no confirmada. |
| `POST` | `/api/ai/{id}/confirm` | Confirmar y crear el informe (y comparar si se solicita). |
| `GET` | `/api/ai/{id}/pdf` | Exportar la extracción/comparación a PDF. |
| `GET` | `/api/ai/{id}/xlsx` | Exportar la extracción/comparación a Excel. |
| `GET` | `/api/training` | Listar ejemplos de entrenamiento (sólo admin). |
| `POST` | `/api/training/upload` | Cargar y analizar ejemplos (sólo admin). |
| `GET` | `/api/training/capabilities` | Formatos, límites y conteos del módulo (sólo admin). |
| `GET` | `/api/training/stats` | Estadísticas de la biblioteca (sólo admin). |
| `GET` | `/api/training/rules` | Reglas aprendidas activas y conflictos (sólo admin). |
| `GET` | `/api/training/export` | Exportar el conjunto de ejemplos (sólo admin). |
| `GET` | `/api/training/{id}` | Consultar un ejemplo con ambas versiones (sólo admin). |
| `PUT` | `/api/training/{id}` | Guardar la versión corregida (sólo admin). |
| `POST` | `/api/training/{id}/validate` | Validar y derivar el perfil aprendido (sólo admin). |
| `POST` | `/api/training/{id}/activate` | Activar un ejemplo (sólo admin). |
| `POST` | `/api/training/{id}/deactivate` | Desactivar un ejemplo (sólo admin). |
| `POST` | `/api/training/{id}/reanalyze` | Reextraer conservando el historial (sólo admin). |
| `GET` | `/api/training/{id}/file` | Descargar el archivo original (sólo admin). |
| `DELETE` | `/api/training/{id}` | Eliminar un ejemplo y su archivo (sólo admin). |
| `POST` | `/api/analyses` | Ejecutar una comparación normativa. |
| `POST` | `/api/analyses/manual` | Registrar una muestra y comparar resultados sin documento. |
| `GET` | `/api/analyses` | Listar análisis con filtros. |
| `POST` | `/api/analyses/{id}/recalculate` | Recalcular un análisis. |
| `GET` | `/api/exports/analyses/consolidated/pdf` | Exportar varios análisis a PDF consolidado (`?ids=1,2,3`). |
| `GET` | `/api/exports/analyses/consolidated/xlsx` | Exportar varios análisis a Excel consolidado (`?ids=1,2,3`). |
| `GET` | `/api/exports/analyses/{id}/pdf` | Exportar análisis a PDF. |
| `GET` | `/api/exports/analyses/{id}/xlsx` | Exportar análisis a Excel. |
| `GET` | `/api/exports/reports/{id}/xlsx` | Exportar resultados del informe. |
| `GET` | `/api/dashboard/summary` | Indicadores del panel. |
| `GET` | `/api/settings` | Información del sistema. |

La documentación completa, con esquemas y ejemplos, está en `/api/docs`.

## Pruebas

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q
```

Las pruebas cubren autenticación y roles, carga CSV/XLSX/PDF, creación y
edición de informes, comparación con ambas normas, exportaciones PDF/Excel,
búsqueda y CRUD de la base normativa, normalización de unidades/bases y lectura
de los archivos de ejemplo. También cubren el módulo de IA: extracción de
documentos, coincidencia semántica segura, validación y confirmación,
comparación con D.S. 031 y D.S. 004 (incluida la subcategoría obligatoria),
muestras de control, separación de muestras por lote y exportaciones con
trazabilidad. El análisis manual se prueba de extremo a extremo: registro de
resultados, parámetros ausentes sin valores ficticios, porcentaje de
cumplimiento y consistencia de las tablas PDF/Excel. Los reportes consolidados
verifican que cada muestra conserve su propia sección u hoja.

El OCR tiene pruebas específicas (`backend/tests/test_ocr.py`) para la
reconstrucción de columnas con `<`, `>`, `≤`, `≥` y notación científica, la
selección de idioma `spa+eng`, el rechazo de giros de orientación con baja
confianza, el diagnóstico por componente y, cuando Tesseract está instalado, el
reconocimiento real de una tabla y de una imagen PNG. Las pruebas de OCR real se
omiten automáticamente si el motor no está disponible.

El módulo de entrenamiento se prueba con acceso exclusivo de administrador
(incluido el rechazo `403` a analistas), conservación de la extracción original
frente a la corregida, aprendizaje de alias de parámetros y unidades,
reconocimiento de encabezados en cargas nuevas, exclusión de ejemplos
desactivados, eliminación, exportación del conjunto y bloqueo de escalamiento de
rol. También se prueba la tabla larga con columna de código, unidad, método,
límite de detección y bloque de muestra, tanto sobre la matriz de extracción como
a través de una carga XLSX real.

`tests/test_ai_documents.py` cubre con PDF generados los diseños que fallaban:
tablas sin cuadrícula, tablas partidas entre páginas, tablas transpuestas
(parámetros × muestras), columna «Descripción», varios informes con el mismo
código de muestra, documentos sin resultados (con motivo explícito),
incertidumbre y notación científica, y el reintento por método a través de la
API. La suite completa se ejecuta con:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q
```

Para regenerar los ejemplos:

```powershell
cd backend
..\.venv\Scripts\python.exe tools\build_samples.py
```

## PostgreSQL en producción

1. Cree una base de datos y un usuario.
2. Instale las dependencias (incluye `psycopg`).
3. Defina en `backend/.env`:

```env
ENVIRONMENT=production
SECRET_KEY=<clave-larga-y-aleatoria>
DATABASE_URL=postgresql+psycopg://usuario:clave@host:5432/aqua_norm
ALLOWED_ORIGINS=https://su-dominio.example
```

4. Inicie con:

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Las tablas y los datos normativos se crean de forma idempotente al arrancar.

## Docker

```powershell
docker compose up --build
```

La aplicación queda en <http://localhost:8000>. El servicio `db` usa PostgreSQL
16 con un volumen persistente. Antes de usarlo en producción:

- Defina una `SECRET_KEY` segura en el entorno o en un archivo `.env` junto al
  `docker-compose.yml`.
- Cambie las credenciales de PostgreSQL.
- Restrinja `ALLOWED_ORIGINS` al dominio real.
- Configure respaldo del volumen `postgres_data` y del volumen de archivos.

## Limitaciones y criterios de revisión

- La extracción automática de PDF depende de que el documento tenga texto
  seleccionable y tablas legibles. Si el OCR opcional está instalado, también se
  procesan PDF escaneados e imágenes; si no lo está, el documento se marca para
  revisión y debe ingresarse manualmente.
- El reconocimiento automático puede confundir encabezados partidos, celdas
  combinadas o columnas auxiliares. Por eso toda extracción pasa por una vista
  previa editable y conserva el texto original, la página y la tabla de origen.
- Los nombres, unidades y valores ambiguos se conservan tal como aparecen y se
  marcan para revisión humana; el sistema no completa datos faltantes.
- La comparación solo es válida si el informe y la norma usan magnitudes
  compatibles. Cuando no lo son, el resultado es `NO EVALUABLE`.
- La base normativa es editable, pero los cambios deben ser auditados por un
  responsable técnico. Cada análisis guarda la versión y etiquetas de la norma
  utilizada.
- La aplicación es una herramienta de apoyo técnico y no sustituye la
  interpretación de un profesional competente ni un laboratorio acreditado.
=======
# AQUA-NORM
El software recibe informes de laboratorio de agua en PDF, Excel, CSV o imágenes, extrae los parámetros con apoyo de OCR, permite revisarlos y los compara contra dos normas peruanas. El resultado es una tabla por parámetro con su estado, el límite aplicado y la trazabilidad de la extracción.
>>>>>>> 4b4c1ba5e99232e42b3a3c8a0c8d18930e5c532d
