"""Construye la presentación técnica de AQUA NORM (18 diapositivas, 16:9)."""

from __future__ import annotations

from pathlib import Path

from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from deck_style import (
    AMBER, API, CMP, DATA, DOC, EXT, FONT, FRONT, GREEN, IA, INK, LINE, MUTED,
    NAVY, PANEL, RED, REP, TOTAL, WHITE, blank, box, card, deck, fit, footer,
    frame, header, light, notes, para, pic, pill, runs, sidebar, stat, text,
)

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "diagramas"
OUT = ROOT / "AQUA_NORM_presentacion_tecnica.pptx"


def plate(prs, n, image, color, takeaway, speaker):
    """Lámina a página completa: el diagrama conserva su tamaño y su texto."""
    s = blank(prs)
    width = 12.44
    left = (13.333 - width) / 2
    s.shapes.add_picture(str(IMG / image), Inches(left), Inches(0.02), width=Inches(width))
    box(s, 0, 7.02, 13.333, 0.48, fill=WHITE)
    box(s, 0, 7.02, 13.333, 0.014, fill=color)
    tb = s.shapes.add_textbox(Inches(0.46), Inches(7.09), Inches(11.5), Inches(0.34))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = 0
    tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.space_before = Pt(0)
    r1 = p.add_run()
    r1.text = "CÓMO SE LEE · "
    r1.font.size = Pt(8.4)
    r1.font.bold = True
    r1.font.color.rgb = color
    r1.font.name = FONT
    r2 = p.add_run()
    r2.text = takeaway
    r2.font.size = Pt(9.4)
    r2.font.color.rgb = INK
    r2.font.name = FONT
    text(s, 12.16, 7.12, 0.80, 0.24, f"{n:02d} / {TOTAL}", size=8, color=MUTED, align=PP_ALIGN.RIGHT)
    notes(s, speaker)
    return s


def main():
    prs = deck()
    prs.core_properties.title = "AQUA NORM · Análisis técnico del software"
    prs.core_properties.author = "Análisis técnico AQUA NORM"
    prs.core_properties.subject = "Arquitectura, procesamiento de informes y comparación normativa"

    # ------------------------------------------------------------------ 1
    s = blank(prs)
    box(s, 0, 0, 13.333, 7.5, fill=NAVY)
    box(s, 0, 0, 0.10, 7.5, fill=FRONT)
    text(s, 0.85, 0.72, 9.0, 0.3, "ANÁLISIS TÉCNICO DEL SOFTWARE", size=10.5, color=RGBColor(0x8F, 0xC9, 0xE8), bold=True)
    text(s, 0.85, 1.12, 11.0, 1.0, "AQUA NORM", size=54, color=WHITE, bold=True)
    box(s, 0.88, 2.28, 1.55, 0.05, fill=FRONT)
    text(s, 0.85, 2.52, 11.2, 0.95,
         "Arquitectura, procesamiento de informes\ny comparación normativa", size=22, color=RGBColor(0xD9, 0xE2, 0xEC), spacing=1.05)
    text(s, 0.85, 3.72, 10.4, 0.62,
         "Cómo funciona el sistema por dentro: del PDF del laboratorio al estado de cumplimiento,\ncon revisión humana y trazabilidad completa.",
         size=12, color=RGBColor(0xA9, 0xB8, 0xC9), spacing=1.15)
    chips = [("Presentación", FRONT), ("API REST", API), ("IA + OCR", IA), ("Comparación", CMP), ("Informes", REP), ("Datos", DATA)]
    x = 0.85
    for label, color in chips:
        pill(s, x, 4.72, 1.72, 0.40, label, RGBColor(0xFF, 0xFF, 0xFF), size=9.2, fill=color)
        x += 1.86
    box(s, 0.85, 5.62, 11.6, 0.012, fill=RGBColor(0x2C, 0x44, 0x60))
    text(s, 0.85, 5.80, 8.4, 0.3, "Documento basado en el código y en pruebas reales · Noviembre 2026", size=9.6, color=RGBColor(0x9F, 0xB0, 0xC2))
    text(s, 0.85, 6.10, 9.6, 0.3, "D.S. 031-2010-SA (agua de consumo humano)  ·  D.S. 004-2017-MINAM (estándares de calidad ambiental)", size=9.6, color=RGBColor(0x9F, 0xB0, 0xC2))
    text(s, 11.0, 6.72, 1.6, 0.3, "18 diapositivas", size=9, color=RGBColor(0x7D, 0x90, 0xA6), align=PP_ALIGN.RIGHT)
    notes(s, "Esta presentación no es comercial: documenta cómo está construido AQUA NORM y cómo procesa un informe de laboratorio real. Todo lo que se afirma se apoya en el código del backend y del frontend y en pruebas ejecutadas. Cuando algo no está implementado se dice explícitamente y se marca como propuesta de mejora. La idea central es separar dos responsabilidades: la IA extrae y estructura filas; la comparación normativa es determinística y auditable. Esa separación explica por qué un parámetro ausente nunca puede convertirse en un 'cumple'.")

    # ------------------------------------------------------------------ 2
    s = blank(prs)
    header(s, "01 · Contexto", "Qué es AQUA NORM y por qué analizarlo",
           "Un sistema web para convertir informes de laboratorio heterogéneos en resultados comparables", NAVY, 2)
    text(s, 0.62, 1.72, 6.15, 1.55,
         "AQUA NORM recibe informes de laboratorio en PDF, Excel, CSV o escaneos, extrae los parámetros con apoyo de OCR, permite revisarlos y los compara contra dos normas peruanas de agua. El resultado es una tabla por parámetro con su estado, su límite aplicado y la trazabilidad de la extracción.",
         size=11.6, color=INK, spacing=1.14)
    stat(s, 0.62, 3.38, 1.85, "76", "endpoints REST en\n10 routers", NAVY)
    stat(s, 2.62, 3.38, 1.85, "13", "tablas y 180\nparámetros", NAVY)
    stat(s, 4.62, 3.38, 1.85, "809", "límites normativos\ncargados", NAVY)
    card(s, 0.62, 4.62, 6.10, 1.72, "Qué resuelve",
         "Estandariza nombres, unidades y bases; distingue el valor original del valor normalizado; evalúa cada parámetro contra el límite que le corresponde y deja constancia de lo que no pudo evaluar.",
         CMP, tsize=12, bsize=10.4)
    box(s, 7.02, 1.66, 5.71, 4.98, fill=PANEL, line=LINE, radius=0.03)
    text(s, 7.24, 1.82, 5.2, 0.3, "CÓMO LEER ESTA PRESENTACIÓN", size=9.6, color=NAVY, bold=True)
    items = [
        ("01", "Primero el problema y el alcance", "Qué necesita resolver el sistema y qué queda fuera del análisis."),
        ("02", "Después la estructura", "Capas, componentes, clases y métodos reales, con sus nombres en el código."),
        ("03", "Luego el recorrido", "Cómo viaja un informe desde el archivo hasta el estado de cumplimiento."),
        ("04", "Al final, el control", "Comparación determinística, informes, despliegue, seguridad y mejoras."),
    ]
    y = 2.28
    for num, head, body in items:
        text(s, 7.24, y, 0.5, 0.3, num, size=14, color=FRONT, bold=True)
        text(s, 7.82, y - 0.01, 4.55, 0.28, head, size=11.2, color=INK, bold=True)
        text(s, 7.82, y + 0.28, 4.55, 0.52, body, size=9.4, color=MUTED, spacing=1.03)
        y += 0.98
    text(s, 7.24, 6.12, 5.2, 0.42, "Los diagramas A–J se explican por separado, con sus componentes y relaciones.", size=8.8, color=MUTED, italic=True)
    footer(s, 2)
    notes(s, "El sistema tiene 17 360 líneas en el backend, 457 funciones y 79 clases; el frontend es una SPA sin paso de compilación. El análisis se hizo leyendo routers, modelos, esquemas, servicios, el motor de IA, el comparador y los generadores de informes, además de las 11 vistas del cliente. Las cifras que se muestran son conteos reales del proyecto: 76 endpoints, 13 tablas, 180 parámetros canónicos y 809 límites normativos. La suite de pruebas quedó en 109 pruebas aprobadas y 1 omitida, y también se validó la sintaxis con compileall y node --check.")

    # ------------------------------------------------------------------ 3
    s = blank(prs)
    header(s, "02 · Problema", "Por qué comparar a mano no escala",
           "Los informes llegan en formatos distintos y las normas no se aplican igual", AMBER, 3)
    probs = [
        ("Informes heterogéneos", "PDF digitales, escaneos, Excel y CSV con estructuras distintas: tablas por muestra, columnas por fecha, nombres y unidades inconsistentes.", FRONT),
        ("Comparación manual", "Copiar valores, buscar el límite y decidir el estado consume tiempo y produce errores difíciles de auditar.", CMP),
        ("Dos normas, dos lógicas", "El D.S. 031-2010-SA regula agua de consumo humano; el D.S. 004-2017-MINAM fija ECA y exige subcategoría según el cuerpo de agua.", IA),
        ("Sin trazabilidad", "Un resultado sin diagnóstico no permite saber si el valor se leyó, se corrigió o simplemente no estaba en el informe.", DATA),
    ]
    for i, (head, body, color) in enumerate(probs):
        x = 0.62 + (i % 2) * 6.18
        y = 1.68 + (i // 2) * 1.48
        card(s, x, y, 5.95, 1.34, head, body, color, tsize=13, bsize=10.8)
    box(s, 0.62, 5.05, 12.11, 1.42, fill=NAVY, radius=0.03)
    text(s, 0.92, 5.24, 7.2, 0.34, "Un parámetro ausente no es un parámetro que cumple.", size=16, color=WHITE, bold=True)
    text(s, 0.92, 5.66, 11.5, 0.62,
         "La respuesta del sistema es separar tres cosas: extracción asistida por IA, revisión humana obligatoria y evaluación determinística contra el límite normativo. Cada etapa deja evidencia.",
         size=10.6, color=RGBColor(0xC9, 0xD6, 0xE3), spacing=1.05)
    footer(s, 3)
    notes(s, "El problema no es sólo leer el PDF. Los informes reales mezclan texto digital, tablas y escaneos; en una misma página conviven el nombre del parámetro, el valor, la unidad y el método. Además, las normas no son intercambiables: el D.S. 031 usa anexos sin subcategoría, mientras que el D.S. 004 exige elegir A1…E3 según el cuerpo de agua. Comparar a mano obliga a recordar esa condición. El sistema resuelve la parte mecánica y deja al analista la decisión sobre la calidad del dato. La frase clave de la diapositiva es la regla de negocio: ausencia de dato no equivale a cumplimiento.")

    # ------------------------------------------------------------------ 4
    s = blank(prs)
    header(s, "03 · Objetivos y funcionalidades", "Qué debe lograr y qué hace hoy",
           "Objetivo general, objetivos específicos y funciones realmente disponibles", CMP, 4)
    box(s, 0.62, 1.68, 5.25, 1.18, fill=light(CMP, 0.94), line=light(CMP, 0.55), radius=0.05)
    box(s, 0.62, 1.68, 0.055, 1.18, fill=CMP)
    text(s, 0.80, 1.80, 4.9, 0.26, "OBJETIVO GENERAL", size=9.4, color=CMP, bold=True)
    text(s, 0.80, 2.08, 4.92, 0.70, "Determinar el cumplimiento normativo de un informe de laboratorio de agua con evidencia verificable y revisión humana.", size=11.4, color=INK, spacing=1.08)
    objs = [
        ("Estructurar", "Convertir páginas, tablas y escaneos en filas con parámetro, valor, unidad y método."),
        ("Normalizar", "Resolver alias, unidades, bases y calificadores sin alterar el valor original."),
        ("Evaluar", "Aplicar el límite correcto según norma, anexo o subcategoría y emitir un estado."),
        ("Documentar", "Generar PDF y Excel, conservar el diagnóstico y registrar cada acción."),
    ]
    y = 3.05
    for head, body in objs:
        box(s, 0.62, y, 0.30, 0.30, fill=CMP, radius=0.5)
        text(s, 0.62, y + 0.03, 0.30, 0.24, "✓", size=11, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
        text(s, 1.04, y - 0.01, 1.35, 0.30, head, size=11.2, color=NAVY, bold=True)
        text(s, 2.34, y - 0.01, 3.5, 0.62, body, size=9.6, color=MUTED, spacing=1.02)
        y += 0.90

    text(s, 6.22, 1.70, 6.4, 0.28, "FUNCIONALIDADES IMPLEMENTADAS", size=9.4, color=NAVY, bold=True)
    funcs = [
        ("Acceso y roles", "JWT 8 h · bcrypt · admin / analyst", FRONT),
        ("Carga de informes", "PDF, XLSX, CSV e imágenes ≤ 20 MB", FRONT),
        ("Extracción con IA", "texto, tablas, malla y OCR selectivo", IA),
        ("Revisión humana", "vista previa editable y alertas", DOC),
        ("Comparación", "D.S. 031 y D.S. 004 con 4 estados", CMP),
        ("Informes", "PDF A4 horizontal y Excel multipágina", REP),
        ("Catálogo normativo", "180 parámetros · 146 alias · 809 límites", DATA),
        ("Auditoría y entrenamiento", "registro de acciones y perfiles", EXT),
    ]
    for i, (head, body, color) in enumerate(funcs):
        x = 6.22 + (i % 2) * 3.22
        y = 2.02 + (i // 2) * 1.05
        box(s, x, y, 3.05, 0.92, fill=WHITE, line=light(color, 0.45), radius=0.06)
        box(s, x, y, 0.05, 0.92, fill=color)
        text(s, x + 0.14, y + 0.09, 2.8, 0.26, head, size=10.6, color=color, bold=True)
        text(s, x + 0.14, y + 0.36, 2.8, 0.50, body, size=8.9, color=INK, spacing=1.02)
    text(s, 6.22, 6.42, 6.3, 0.28, "Cada función corresponde a rutas y servicios existentes; no se listan módulos previstos.", size=8.6, color=MUTED, italic=True)
    footer(s, 4)
    notes(s, "El objetivo general se descompone en cuatro operaciones encadenadas: estructurar, normalizar, evaluar y documentar. Las funcionalidades de la derecha son las que existen en el código: autenticación con JWT y bcrypt, carga con límite de 20 MB, extracción que combina lectura digital y OCR, revisión con vista previa, comparación contra dos normas, informes en PDF y Excel, catálogo normativo y auditoría. El módulo de entrenamiento guarda ejemplos corregidos para mejorar la coincidencia de nombres, pero no entrena un modelo generativo: aprende plantillas y alias a partir de las correcciones humanas.")

    # ------------------------------------------------------------------ 5
    s = blank(prs)
    header(s, "04 · Tecnologías", "Con qué está construido",
           "Un backend Python, una SPA sin compilación y OCR local", IA, 5)
    techs = [
        ("Backend", "Python 3.12 · FastAPI · Pydantic\nSQLAlchemy 2 · uvicorn\n76 endpoints en 10 routers\ncontratos validados y sesión por petición", API),
        ("Frontend", "HTML + CSS + JavaScript\nBootstrap 5.3.3 · Chart.js 4.4.3\nrouter por hash, sin build\ndescargas Blob y token en localStorage", FRONT),
        ("IA y OCR", "PyMuPDF · Tesseract 5.4.0\nidiomas spa, eng, osd\nLLM y visión desactivados por defecto\nsin envío de documentos al exterior", IA),
        ("Datos", "SQLite en desarrollo\nPostgreSQL 16 en producción\n13 tablas y catálogo JSON\nvolumen persistente en producción", DATA),
        ("Informes", "ReportLab: PDF A4 horizontal\nopenpyxl: Excel multipágina\nconclusiones automáticas\nsin recalcular estados", REP),
        ("Calidad", "pytest: 109 passed, 1 skipped\ncompileall y node --check\nentorno .venv reproducible\npruebas de comparación y OCR", EXT),
    ]
    for i, (head, body, color) in enumerate(techs):
        x = 0.62 + (i % 3) * 4.07
        y = 1.68 + (i // 3) * 2.14
        box(s, x, y, 3.94, 1.92, fill=WHITE, line=light(color, 0.50), radius=0.05)
        box(s, x, y, 3.94, 0.07, fill=color)
        text(s, x + 0.20, y + 0.22, 3.5, 0.30, head, size=13, color=color, bold=True)
        text(s, x + 0.20, y + 0.62, 3.55, 1.16, body, size=9.4, color=INK, spacing=1.12)
    box(s, 0.62, 6.22, 12.11, 0.56, fill=PANEL, radius=0.10)
    text(s, 0.84, 6.32, 11.7, 0.36,
         "Sin servicios externos obligatorios: el OCR corre local y el proveedor LLM está desactivado (AI_LLM_ENABLED=false) y no recibe documentos (AI_ALLOW_EXTERNAL_DOCUMENTS=false).",
         size=9.6, color=MUTED)
    footer(s, 5)
    notes(s, "El backend está en Python 3.12 con FastAPI y Pydantic; la base se maneja con SQLAlchemy y las migraciones se resuelven con create_all más ALTER TABLE idempotentes. El frontend es una SPA de HTML, CSS y JavaScript con Bootstrap y Chart.js, sin paso de compilación: se sirve tal cual. Para documentos se usa PyMuPDF y, cuando hace falta, Tesseract 5.4 con los paquetes spa, eng y osd. El proveedor LLM y la visión están disponibles pero desactivados por defecto, igual que el envío de documentos al exterior. La calidad se sostiene con pytest y verificaciones de sintaxis; la suite quedó en 109 pruebas aprobadas y una omitida.")

    # ------------------------------------------------------------------ 6
    plate(prs, 6, "B_arquitectura.png", API,
          "Cuatro capas con dependencia única · el navegador sólo consume JSON · los servicios comparten sesión y catálogo.",
          "La arquitectura es una aplicación monolítica modular: un solo proceso sirve la API y el frontend estático. La capa 1 es el navegador; la capa 2 son los 10 routers con 76 endpoints protegidos por JWT; la capa 3 contiene los servicios de dominio (motor de IA, comparación, informes, parsers y seguridad); la capa 4 es SQLAlchemy con SQLite o PostgreSQL y el almacenamiento en disco. La regla de diseño es que la presentación no conoce tablas ni límites: sólo consume la API. Las flechas horizontales entre capas no son decorativas: representan llamadas de función dentro del mismo proceso, por eso no hay latencia de red interna. El único salto de red es navegador→API y, opcionalmente, API→proveedor LLM.")

    # ------------------------------------------------------------------ 7
    plate(prs, 7, "A_casos_de_uso.png", CMP,
          "Dos actores · «include» para extraer y evaluar · «extend» sólo para exportar.",
          "El diagrama separa lo que hace el usuario de lo que sólo puede hacer un administrador. El usuario inicia sesión, carga informes, analiza con IA, revisa la extracción, elige normativa y subcategoría, ejecuta la comparación, consulta resultados y registra análisis manuales. El administrador gestiona la base normativa, entrena perfiles de extracción, administra usuarios y consulta la auditoría. Las relaciones «include» indican reutilización obligatoria: analizar siempre implica extraer y comparar siempre implica evaluar. «extend» marca una variante opcional: exportar el informe. Tesseract y el proveedor LLM no son actores: son componentes internos que el sistema invoca.")

    # ------------------------------------------------------------------ 8
    plate(prs, 8, "G_componentes.png", DOC,
          "Tres fronteras: REST/JSON, llamadas en proceso y SQLAlchemy · los informes escriben archivos sin tocar la base.",
          "Este diagrama responde a una pregunta concreta: quién llama a quién. Arriba, la SPA con app.js y api.js; en medio, los routers que validan contratos con Pydantic y autorizan con get_current_user o require_admin; abajo, los servicios de dominio. ai/pipeline.py orquesta; document.py y ocr.py leen; matching.py y validation.py normalizan; comparison.py y normalizer.py evalúan. Las interfaces se marcan con círculos: la API expone REST/JSON; los servicios exponen funciones Python. La única escritura fuera de la base son los PDF y XLSX generados en storage/exports, que se descargan como archivos. No hay colas ni servicios distribuidos: todo ocurre en el mismo proceso.")

    # ------------------------------------------------------------------ 9
    plate(prs, 9, "D_clases.png", DATA,
          "13 tablas · informe 1—N resultados · análisis 1—N filas · la extracción se conserva con SET NULL.",
          "El modelo no guarda el comportamiento: sólo el estado. User es el propietario de informes y extracciones. LaboratoryReport representa el informe con su laboratorio, fecha y metadatos. ReportResult conserva el valor tal como lo reporta el laboratorio, además del valor numérico normalizado, la unidad, la base y el calificador. Analysis y AnalysisResult guardan la comparación: una fila por parámetro evaluado. El catálogo se divide en Normative, NormCategory, NormSubcategory y NormLimit; el D.S. 031 usa anexos sin subcategoría y el D.S. 004 exige A1…E3. AuditLog registra acciones con entidad e id sin clave foránea estricta. AITrainingExample guarda el original y el corregido por separado para aprender plantillas sin memorizar valores.")

    # ------------------------------------------------------------------ 10
    plate(prs, 10, "E_metodos.png", IA,
          "Cada endpoint valida y delega · analyze_document orquesta · los informes no recalculan estados.",
          "Este diagrama ordena las funciones por módulo y muestra su entrada y su salida. En la API, los endpoints reciben multipart o JSON y devuelven esquemas Pydantic. En el pipeline, analyze_document recibe el archivo y el catálogo y devuelve un ExtractionBundle; standardize_items convierte RawItem en filas normalizadas; _build_suggestions produce alertas y _confidence calcula el puntaje. En documento y OCR, extract_document devuelve DocumentContent y las funciones internas construyen la matriz de celdas. En coincidencia, normalize_parameter y match_parameter resuelven alias y unidades. En comparación, run_comparison recibe el informe y la subcategoría, busca límites y evalúa. En informes, las funciones sólo leen Analysis o AIExtraction: no recalculan estados.")

    # ------------------------------------------------------------------ 11
    plate(prs, 11, "C_flujo_general.png", AMBER,
          "Acceso, carga, extracción, revisión, comparación y resultados · dos rutas alternativas con diagnóstico.",
          "El flujo tiene cinco etapas. Primero el acceso con JWT y el panel principal. Segundo, la carga y extracción: se valida el archivo, se lee con PyMuPDF y, si no hay resultados suficientes, se activa el OCR adaptativo; si aun así falla, se devuelve un error controlado con diagnóstico. Tercero, la revisión humana: estandarización, vista previa editable y confirmación. Cuarto, la comparación: se elige la normativa y, si es el D.S. 004, la subcategoría obligatoria; luego run_comparison aplica el límite. Quinto, los resultados: se guarda el Analysis, se consulta en pantalla, se exporta y queda registro en auditoría. La regla transversal es la trazabilidad: cada ejecución conserva método, páginas, tablas, ítems, errores y tiempo.")

    # ------------------------------------------------------------------ 12
    plate(prs, 12, "H_procesamiento_documentos.png", DOC,
          "Lectura digital primero · OCR selectivo con PSM 4/3/6 · vista previa y confirmación antes de persistir.",
          "El procesamiento es incremental. Primero se valida el archivo y se lee el texto digital por página y las tablas detectadas. Si hay texto y tablas suficientes, se estructura directamente. Si no, se renderiza la página a DPI nativo o 300, se corrigen sombras y orientación y se prueban los modos PSM 4, 3 y 6 de Tesseract; se elige la matriz con más ítems. Después se normalizan nombres, unidades, bases y calificadores, se deduplica y se ordena. La salida incluye un diagnóstico con método, páginas, tablas, ítems, errores y tiempo. Sobre documentos reales: el informe UNI dio 7 ítems en una página; el LIM, 29 ítems en dos páginas; el INACAL, 517 ítems en 18 páginas; un escaneo de 20 páginas dio 53 ítems en unos 132–135 segundos.")

    # ------------------------------------------------------------------ 13
    plate(prs, 13, "F_secuencia.png", IA,
          "Extraer no evalúa · la comparación ocurre al confirmar · la vista previa vuelve antes de escribir.",
          "El diagrama de secuencia demuestra el orden real. El usuario sube el informe; la SPA envía un POST multipart con JWT; la API llama a analyze_document; el pipeline invoca extract_document y devuelve ítems, metadatos y diagnóstico. Luego el pipeline hace la coincidencia y la validación, consulta el catálogo y devuelve un ExtractionBundle que la API convierte en AIExtractionOut. Sólo después de que el usuario revisa y confirma, la API llama a confirm_extraction, que crea el informe y los ReportResult y dispara run_comparison. La comparación lee los límites, calcula estados y guarda el Analysis. La respuesta vuelve al navegador con la tabla por parámetro. Ninguna escritura ocurre antes de la confirmación humana.")

    # ------------------------------------------------------------------ 14
    plate(prs, 14, "I_comparacion_normativa.png", CMP,
          "Comparación determinística · cuatro estados distintos · el porcentaje se calcula sobre evaluables.",
          "La comparación es la parte más importante del sistema y no usa IA. Para cada ReportResult se busca el límite aplicable según la norma y la subcategoría; si no hay límite, el parámetro no se evalúa. Si hay límite, se convierte la unidad del informe a la unidad del límite y se verifica la base. Después se interpreta el valor: numérico, menor que, mayor que, ausencia o rango. Según el operador se decide CUMPLE o NO CUMPLE; si falta unidad, base o condición, el estado es NO EVALUABLE; si el parámetro no está en el informe, NO SE ENCUENTRA EN EL INFORME. Los contadores del Analysis separan encontrados, no encontrados, conformes, no conformes y no evaluables. El D.S. 031 usa anexos; el D.S. 004 exige subcategoría y tiene reglas especiales, como el amonio según pH y temperatura.")

    # ------------------------------------------------------------------ 15
    s = blank(prs)
    header(s, "14 · Generación de informes", "Cuatro salidas y una misma fuente",
           "Los reportes leen el análisis; no recalculan estados", REP, 15)
    text(s, 0.62, 1.66, 4.9, 0.28, "FORMATOS DISPONIBLES", size=9.4, color=REP, bold=True)
    outs = [
        ("PDF de análisis", "A4 horizontal, una fila por parámetro con valor, límite, estado y observación.", REP),
        ("Excel de análisis", "Hojas de resumen, resultados y parámetros no encontrados.", REP),
        ("PDF consolidado", "Varios análisis en un solo documento para revisión comparativa.", CMP),
        ("PDF / Excel con IA", "Añade la traza de la extracción: método, páginas, ítems y confianza.", IA),
    ]
    for i, (head, body, color) in enumerate(outs):
        x = 0.62 + (i % 2) * 2.72
        y = 2.02 + (i // 2) * 1.44
        card(s, x, y, 2.58, 1.32, head, body, color, tsize=10.6, bsize=9.6)
    box(s, 6.10, 1.66, 6.64, 4.86, fill=PANEL, line=LINE, radius=0.03)
    text(s, 6.34, 1.84, 6.1, 0.28, "EVIDENCIA DE PROCESAMIENTO", size=9.4, color=NAVY, bold=True)
    text(s, 6.34, 2.12, 6.1, 0.30, "Documentos reales usados para validar la extracción", size=8.8, color=MUTED)
    rows, cols = 5, 4
    table = s.shapes.add_table(rows, cols, Inches(6.34), Inches(2.52), Inches(6.14), Inches(2.55)).table
    widths = [1.72, 0.86, 0.80, 2.76]
    for j, w in enumerate(widths):
        table.columns[j].width = Inches(w)
    data = [
        ("Documento", "Páginas", "Ítems", "Diagnóstico"),
        ("UNI", "1", "7", "2 tablas · PSM 4"),
        ("LIM", "2", "29", "texto digital · 0,3 s"),
        ("INACAL", "18", "517", "extracción parcial · revisión"),
        ("Escaneo", "20", "53", "OCR · 132–135 s"),
    ]
    for i, row in enumerate(data):
        table.rows[i].height = Inches(0.44)
        for j, value in enumerate(row):
            cell = table.cell(i, j)
            cell.margin_left = cell.margin_right = Inches(0.08)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.fill.solid()
            cell.fill.fore_color.rgb = NAVY if i == 0 else (WHITE if i % 2 else light(PANEL, 0.55))
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if j in (0, 3) else PP_ALIGN.CENTER
            run = p.add_run()
            run.text = value
            run.font.name = FONT
            run.font.size = Pt(9.0 if i else 8.8)
            run.font.bold = i == 0 or j == 0
            run.font.color.rgb = WHITE if i == 0 else INK
    text(s, 6.34, 4.90, 6.1, 0.62,
         "Los valores se citan tal como los reporta cada documento: no se completan ni se redondean. El escaneo se procesó con OCR y su tiempo corresponde a 20 páginas.",
         size=8.6, color=MUTED, spacing=1.04)
    text(s, 6.34, 5.52, 6.1, 0.36, "Fuente: INFORME_RECONOCIMIENTO_IA.md · suite 109 passed, 1 skipped.", size=8.4, color=NAVY, bold=True)
    text(s, 6.34, 5.92, 6.1, 0.52,
         "Los PDF y XLSX se escriben en storage/exports y se descargan como archivo: no se guardan en la base ni se envían por correo.",
         size=8.6, color=MUTED, spacing=1.04)
    box(s, 0.62, 5.06, 5.35, 1.20, fill=light(REP, 0.94), line=light(REP, 0.60), radius=0.04)
    box(s, 0.62, 5.06, 0.055, 1.20, fill=REP)
    text(s, 0.86, 5.20, 4.9, 0.26, "MISMA FUENTE, MISMO RESULTADO", size=9.2, color=REP, bold=True)
    text(s, 0.86, 5.50, 4.95, 0.90,
         "Los informes no vuelven a comparar: leen Analysis, AnalysisResult y AIExtraction. El archivo descargado coincide con lo que se vio en pantalla.",
         size=10.2, color=INK, spacing=1.08)
    footer(s, 15)
    notes(s, "Hay cuatro salidas. Dos sobre un análisis: PDF A4 horizontal y Excel. Una consolidada que reúne varios análisis. Y una variante que añade la trazabilidad de la extracción con IA. Todas leen las mismas entidades, de modo que el archivo descargado coincide con lo que se validó en pantalla. La tabla de la derecha resume la evidencia real: el informe UNI se resolvió con una página, dos tablas y 7 ítems; el LIM con dos páginas y 29 ítems en 0,3 segundos; el INACAL con 18 páginas y 517 ítems en modo parcial; y un escaneo de 20 páginas con 53 ítems en unos 132–135 segundos. Son documentos de prueba, no valores inventados, y los valores originales se conservan tal como aparecen.")

    # ------------------------------------------------------------------ 16
    plate(prs, 16, "J_despliegue.png", EXT,
          "Un contenedor con uvicorn · PostgreSQL 16 en la red interna · LLM opcional y desactivado.",
          "El despliegue principal es un contenedor con python:3.12-slim que ejecuta uvicorn en el puerto 8000. La imagen instala Tesseract y corre con un usuario sin privilegios. El frontend estático se sirve desde la misma aplicación, con fallback SPA y CORS. PostgreSQL 16 vive en la red interna de docker-compose, con un volumen para los datos; storage/ conserva uploads, exports y tessdata. El healthcheck consulta /api/health cada 30 segundos. Al iniciar se ejecutan create_all y las migraciones idempotentes, y se siembran normativas, parámetros y límites. En desarrollo se usa SQLite y uvicorn --reload sin Docker, con la misma aplicación y las mismas pruebas.")

    # ------------------------------------------------------------------ 17
    s = blank(prs)
    header(s, "16 · Seguridad y control", "Qué protege el sistema y qué distingue",
           "Autenticación, validación, privacidad e integridad del dato", API, 17)
    sec = [
        ("Autenticación y roles", "JWT HS256 de 8 h y contraseñas con bcrypt; roles admin / analyst y require_admin en las rutas sensibles.", FRONT),
        ("Validación de entrada", "Pydantic valida cada contrato; se comprueban extensión, tamaño ≤ 20 MB y archivo no vacío. Respuestas 415, 413 y 422.", API),
        ("Privacidad documental", "AI_ALLOW_EXTERNAL_DOCUMENTS=false: el documento no sale del servidor. El OCR corre local y el LLM está apagado.", IA),
        ("Integridad del dato", "El valor original y el normalizado se guardan por separado; una corrección humana nunca es silenciosa.", DATA),
    ]
    for i, (head, body, color) in enumerate(sec):
        x = 0.62 + (i % 2) * 6.18
        y = 1.66 + (i // 2) * 1.32
        card(s, x, y, 5.95, 1.20, head, body, color, tsize=12.2, bsize=10.0)
    text(s, 0.62, 4.46, 7.6, 0.30, "CUATRO ESTADOS QUE NO SE CONFUNDEN", size=9.4, color=NAVY, bold=True)
    states = [
        ("CUMPLE", "el valor respeta el límite", GREEN),
        ("NO CUMPLE", "excede el máximo o no alcanza el mínimo", RED),
        ("NO EVALUABLE", "hay dato, pero falta unidad, base o condición", AMBER),
        ("NO SE ENCUENTRA", "el parámetro no está en el informe", EXT),
    ]
    for i, (label, body, color) in enumerate(states):
        x = 0.62 + i * 3.06
        pill(s, x, 4.78, 2.88, 0.44, label, color, size=9.4)
        text(s, x + 0.04, 5.30, 2.80, 0.70, body, size=9.0, color=MUTED, spacing=1.04)
    box(s, 0.62, 6.12, 12.11, 0.54, fill=PANEL, radius=0.12)
    text(s, 0.84, 6.23, 11.7, 0.34,
         "La ausencia de un parámetro no es un incumplimiento ni un cumplimiento: es un estado propio, y así se conserva en pantalla, en la base y en el informe exportado.",
         size=9.2, color=INK)
    footer(s, 17)
    notes(s, "La seguridad se apoya en tres capas. La primera es la autenticación: JWT firmado con HS256, vigencia de 8 horas, contraseñas con bcrypt y roles admin o analyst; las rutas sensibles usan require_admin. La segunda es la validación: Pydantic comprueba cada contrato y la carga verifica extensión, tamaño y contenido; los errores se devuelven como 415, 413 o 422. La tercera es la privacidad: por defecto el documento no se envía a ningún proveedor externo y el OCR corre en el servidor. Sobre integridad, el valor original y el normalizado se conservan por separado, y el analista ve qué se corrigió. La distinción de estados es una regla de negocio, no un detalle de interfaz: no encontrado no es no evaluable y ninguno de los dos es cumplimiento.")

    # ------------------------------------------------------------------ 18
    s = blank(prs)
    header(s, "17 · Conclusiones", "Qué queda demostrado y qué falta",
           "Resultados verificables y mejoras propuestas, sin confundirlos", NAVY, 18)
    box(s, 0.62, 1.66, 5.95, 4.30, fill=light(GREEN, 0.95), line=light(GREEN, 0.60), radius=0.03)
    box(s, 0.62, 1.66, 5.95, 0.075, fill=GREEN)
    text(s, 0.86, 1.84, 5.5, 0.30, "IMPLEMENTADO Y VERIFICADO", size=9.8, color=GREEN, bold=True)
    done = [
        "Extracción robusta: lectura digital, tablas y OCR selectivo con diagnóstico.",
        "Comparación determinística con cuatro estados y contadores separados.",
        "Catálogo real: 180 parámetros, 146 alias y 809 límites normativos.",
        "Informes PDF y Excel que leen el análisis sin recalcularlo.",
        "109 pruebas aprobadas y 1 omitida; compileall y node --check correctos.",
    ]
    y = 2.28
    for item in done:
        text(s, 0.90, y, 0.30, 0.28, "✓", size=13, color=GREEN, bold=True)
        text(s, 1.22, y, 5.10, 0.62, item, size=9.8, color=INK, spacing=1.04)
        y += 0.70
    box(s, 6.78, 1.66, 5.95, 4.30, fill=light(AMBER, 0.95), line=light(AMBER, 0.60), radius=0.03)
    box(s, 6.78, 1.66, 5.95, 0.075, fill=AMBER)
    text(s, 7.02, 1.84, 5.5, 0.30, "PROPUESTAS DE MEJORA · NO IMPLEMENTADAS", size=9.8, color=AMBER, bold=True)
    todo = [
        "Cola de trabajos para lotes largos: el OCR de 20 páginas tarda más de dos minutos.",
        "Versionado formal de migraciones con Alembic en lugar de ALTER idempotente.",
        "Panel de calidad por laboratorio para priorizar plantillas y revisiones.",
        "Hash o firma de los informes exportados para verificar su integridad.",
        "Cobertura automática del catálogo: detectar parámetros sin límite aplicable.",
    ]
    y = 2.28
    for item in todo:
        text(s, 7.06, y, 0.30, 0.28, "→", size=12, color=AMBER, bold=True)
        text(s, 7.38, y, 5.10, 0.62, item, size=9.8, color=INK, spacing=1.04)
        y += 0.70
    box(s, 0.62, 6.10, 12.11, 0.72, fill=NAVY, radius=0.05)
    text(s, 0.90, 6.20, 11.6, 0.52,
         "La conclusión técnica: la IA estructura, el analista valida y el comparador decide. Esa separación es lo que hace auditable el resultado.",
         size=12.4, color=WHITE, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    footer(s, 18)
    notes(s, "El sistema demuestra tres cosas. Primero, que puede convertir documentos heterogéneos en filas revisables con un diagnóstico completo. Segundo, que la comparación normativa puede ser determinística, explícita y distinta de la extracción. Tercero, que el catálogo y los informes están conectados de punta a punta. Las mejoras de la derecha son propuestas: no están implementadas y se presentan como trabajo futuro. Las más urgentes son la cola de trabajos para lotes largos, porque el OCR de 20 páginas supera los dos minutos, y el versionado formal de migraciones. Cerramos con la idea que ordena todo el diseño: la IA estructura, el analista valida y el comparador decide. Si se mezclan esas responsabilidades, el resultado deja de ser auditable.")

    prs.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
