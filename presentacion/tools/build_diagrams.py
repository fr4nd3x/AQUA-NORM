"""Genera los diagramas A-J de la presentación técnica de AQUA NORM."""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.patches as mpatches

from diagram_lib import (
    AMBER, API, CMP, DATA, DOC, EXT, FRONT, GRAY, GREEN, IA, INK, LINE, MUTED,
    NAVY, PANEL, RED, REP, WHITE, Diagram, tint,
)

OUT = Path(__file__).resolve().parent.parent / "diagramas"


def comp(d, x, y, w, h, name, lines, color, size=8.4, title_size=10.4):
    """Caja UML de componente: título, líneas y el icono de componente."""
    d.box(x, y, w, h, name, lines, color, size=size, title_size=title_size)
    ix, iy = x + w - 42, y + 9
    d.ax.add_patch(mpatches.Rectangle((ix, iy), 26, 15, facecolor=WHITE, edgecolor=color, lw=1.0, zorder=4))
    d.ax.add_patch(mpatches.Rectangle((ix - 5, iy + 3), 10, 4, facecolor=WHITE, edgecolor=color, lw=0.8, zorder=4))
    d.ax.add_patch(mpatches.Rectangle((ix - 5, iy + 8), 10, 4, facecolor=WHITE, edgecolor=color, lw=0.8, zorder=4))


# ---------------------------------------------------------------------------
# A. Casos de uso
# ---------------------------------------------------------------------------
def diagram_a():
    d = Diagram("A", "Diagrama de casos de uso", "Actores, funcionalidades y relaciones «include» / «extend»", CMP)
    d.band(310, 110, 1140, 790, "AQUA NORM · límite del sistema", CMP)
    d.actor(150, 520, "Usuario\n(analista o administrador)", NAVY)
    d.actor(1600, 560, "Administrador", NAVY)

    ys = [180, 275, 370, 465, 560, 655, 750, 845]
    left = [
        "Iniciar sesión",
        "Cargar informe(s)\nde laboratorio",
        "Analizar documento\ncon IA",
        "Revisar y corregir\nla extracción",
        "Seleccionar normativa\ny subcategoría",
        "Ejecutar comparación\nnormativa",
        "Consultar resultados\ny estados",
        "Registrar análisis\nmanual",
    ]
    for y, label in zip(ys, left):
        d.ellipse(560, y, 250, 64, label, CMP)
        d.arrow((168, 520), (433, y), None, tint(CMP, 0.35), 1.0)

    inc = [
        (370, "Extraer, normalizar\ny validar parámetros", DOC),
        (655, "Evaluar cumplimiento\npor parámetro", CMP),
        (750, "Exportar informe\nPDF / Excel", REP),
    ]
    for y, label, color in inc:
        d.ellipse(920, y, 250, 64, label, color)
    d.arrow((687, 370), (793, 370), "«include»", DOC, 1.25, True, size=8.0, label_offset=(0, -17))
    d.arrow((687, 655), (793, 655), "«include»", CMP, 1.25, True, size=8.0, label_offset=(0, -17))
    d.arrow((687, 750), (793, 750), "«extend»", REP, 1.25, True, size=8.0, label_offset=(0, -17))

    admin = [
        (275, "Gestionar base\nnormativa"),
        (465, "Entrenar perfiles\nde extracción"),
        (655, "Gestionar\nusuarios"),
        (845, "Consultar\nauditoría"),
    ]
    for y, label in admin:
        d.ellipse(1265, y, 230, 64, label, DATA)
        d.arrow((1583, 560), (1382, y), None, tint(DATA, 0.3), 1.0)

    d.text(40, 908, "«include»: el caso base reutiliza la extracción o la evaluación. «extend»: variante opcional de consulta.", size=8.2, color=MUTED)
    d.text(40, 924, "Tesseract (OCR) y el proveedor LLM son componentes internos del sistema, no actores del negocio.", size=8.2, color=MUTED)
    d.legend(1250, 946, [("Asociación", GRAY, False), ("include / extend", MUTED, True)], size=8.2, gap=190)
    return d.save(OUT, "A_casos_de_uso")


# ---------------------------------------------------------------------------
# B. Arquitectura
# ---------------------------------------------------------------------------
def diagram_b():
    d = Diagram("B", "Arquitectura general del software", "Capas, componentes y comunicación real entre módulos", API)
    d.band(40, 110, 1720, 140, "1 · Presentación (navegador)", FRONT)
    d.band(40, 262, 1720, 142, "2 · API REST (FastAPI)", API)
    d.band(40, 412, 1720, 314, "3 · Lógica de negocio y servicios Python", CMP)
    d.band(40, 736, 1720, 164, "4 · Persistencia y archivos", DATA)

    d.box(60, 146, 790, 96, "SPA · HTML + CSS + JavaScript",
          ["index.html · app.js (router por hash) · api.js (fetch + JWT)",
           "11 vistas: inicio, IA, manual, comparación, historial, reportes…",
           "Bootstrap 5.3.3 · Chart.js 4.4.3 · sin paso de compilación"],
          FRONT, size=8.4, title_size=10.6)
    d.box(870, 146, 870, 96, "Navegador del usuario",
          ["Consume /api/* y recibe JSON o archivos PDF/XLSX.",
           "No ejecuta reglas normativas ni OCR: sólo presentación.",
           "Descarga con Blob; el token JWT se guarda en localStorage."],
          FRONT, size=8.4, title_size=10.6)

    d.box(60, 296, 1680, 94, "76 endpoints distribuidos en 10 routers · FastAPI + Pydantic",
          ["auth 5 · reports 6 · analyses 7 · normatives 13 · parameters 5 · dashboard 1 · exports 5 · settings 5 · ai 15 · training 14",
           "get_current_user (JWT) y require_admin protegen las rutas; schemas.py valida cada contrato de entrada y salida.",
           "Sirve el frontend estático, aplica fallback SPA y CORS; /api/health alimenta el healthcheck del contenedor."],
          API, size=8.4, title_size=10.6)

    services = [
        (60, "Motor de análisis IA", ["ai/pipeline.py orquesta", "document.py + ocr.py", "matching + validation", "llm / vision opcional", "learning de plantillas"], IA),
        (400, "Comparación\nnormativa", ["comparison.py: 864 líneas", "normalizer.py: 873 líneas", "límite, unidad y base", "4 estados + contadores"], CMP),
        (740, "Informes y\nexportación", ["reports.py (ReportLab)", "ai/reporting.py", "PDF A4 horizontal", "Excel (openpyxl)", "conclusiones automáticas"], REP),
        (1080, "Parsers y\nnormalización", ["PDF, XLSX y CSV", "catálogo de 180 parámetros", "146 alias normalizados", "unidades y bases"], DOC),
        (1420, "Seguridad y\nauditoría", ["bcrypt + JWT HS256", "roles admin / analyst", "audit_logs: acción y entidad", "validación de entrada"], EXT),
    ]
    for x, title, lines, color in services:
        d.box(x, 440, 320, 258, title, lines, color, size=8.8, title_size=11.2)

    d.box(60, 766, 520, 108, "SQLAlchemy ORM",
          ["13 tablas · sesión por petición", "create_all + migraciones ALTER", "relaciones y borrado en cascada"], DATA, size=8.4, title_size=10.4)
    d.box(600, 766, 520, 108, "Base de datos",
          ["SQLite en desarrollo", "PostgreSQL 16 en producción", "809 límites normativos cargados"], DATA, size=8.4, title_size=10.4)
    d.box(1140, 766, 600, 108, "Archivos y catálogo normativo",
          ["storage/uploads · storage/exports", "ds031.json (125 límites) · ds004.json (684)", "tessdata: spa, eng, osd"], DATA, size=8.4, title_size=10.4)

    d.arrow((900, 242), (900, 294), "HTTP/JSON · Bearer JWT", FRONT, 1.7, size=8.4, label_offset=(120, -2))
    d.arrow((900, 390), (900, 438), None, API, 1.6)
    d.text(914, 414, "llamadas Python en proceso", size=8.2, color=API)
    d.arrow((900, 698), (900, 764), None, DATA, 1.6)
    d.text(914, 704, "sesiones SQLAlchemy · archivos en disco", size=8.2, color=DATA)

    d.text(60, 906, "Privacidad: AI_ALLOW_EXTERNAL_DOCUMENTS=false por defecto; Tesseract corre local y el proveedor LLM es opcional (AI_LLM_ENABLED=false).", size=8.4, color=MUTED)
    d.legend(60, 946, [("Comunicación en proceso", GRAY, False), ("Persistencia / archivo", MUTED, True)], size=8.2, gap=300)
    return d.save(OUT, "B_arquitectura")


# ---------------------------------------------------------------------------
# C. Flujo general
# ---------------------------------------------------------------------------
def diagram_c():
    d = Diagram("C", "Flujo general del sistema", "Recorrido principal, decisiones y rutas alternativas", AMBER)
    heads = [
        (40, "1 · Entrada", FRONT), (396, "2 · Extracción IA", IA),
        (752, "3 · Revisión humana", DOC), (1108, "4 · Comparación", CMP),
        (1464, "5 · Resultados", REP),
    ]
    for x, label, color in heads:
        d.chip(x, 112, 300, 34, label, color, size=10.2)

    # Columna 1
    d.box(40, 170, 300, 40, "Inicio", [], FRONT, align="center", title_size=10.4)
    d.box(40, 220, 300, 70, "Acceso al sistema", ["POST /api/auth/login", "JWT 8 h · bcrypt"], FRONT, size=8.2, title_size=9.8)
    d.box(40, 298, 300, 70, "Panel principal", ["rol · normativas", "análisis recientes"], FRONT, size=8.2, title_size=9.8)
    d.diamond(190, 410, 250, 64, "¿Qué módulo?", AMBER, 9.4)
    d.box(40, 500, 300, 390, "Regla transversal de trazabilidad",
          ["Cada ejecución conserva su diagnóstico: método (texto, tabla, malla, OCR), páginas, tablas, ítems, errores y tiempo.",
           "Un parámetro ausente no se completa con supuestos: se marca «NO SE ENCUENTRA EN EL INFORME».",
           "La comparación normativa es determinística; la IA sólo estructura filas y metadatos.",
           "La vista previa siempre exige confirmación humana antes de persistir."],
          NAVY, size=8.6, title_size=10.4)
    d.arrow((190, 210), (190, 218))
    d.arrow((190, 290), (190, 296))
    d.arrow((190, 368), (190, 376))

    # Columna 2
    d.box(396, 170, 300, 76, "Validar y guardar archivo", ["extensión · tamaño ≤ 20 MB", "archivo no vacío → uploads/"], IA, size=8.2, title_size=9.6)
    d.box(396, 258, 300, 84, "extract_document()", ["texto digital · tablas", "malla de palabras por bbox"], DOC, size=8.2, title_size=9.8)
    d.diamond(546, 420, 250, 64, "¿Se obtuvieron\nresultados?", AMBER, 8.8)
    d.box(396, 480, 300, 96, "OCR adaptativo", ["render a DPI nativo/300", "sombras · Otsu/Sauvola", "PSM 4 / 3 / 6 · matriz"], DOC, size=8.2, title_size=9.6)
    d.box(396, 596, 300, 80, "Salida de error controlada", ["415 · 413 · 422 · 503", "diagnóstico visible"], RED, size=8.2, title_size=9.4, dashed=True)
    d.arrow((546, 342), (546, 386), None, IA, 1.5)
    d.arrow((546, 452), (546, 478), "no", RED, 1.4, size=8.2, label_offset=(-26, 0))

    # Columna 3
    d.box(752, 170, 300, 84, "Estandarizar y validar", ["matching · unidades · valores", "conflictos y duplicados"], DOC, size=8.2, title_size=9.6)
    d.box(752, 266, 300, 84, "Vista previa editable", ["confianza · alertas", "revisión humana obligatoria"], DOC, size=8.2, title_size=9.6)
    d.box(752, 362, 300, 84, "Confirmar extracción", ["crea informe + resultados", "por cada muestra"], IA, size=8.2, title_size=9.6)
    d.box(752, 480, 300, 80, "Análisis manual", ["captura directa de muestra", "y resultados"], GRAY, size=8.2, title_size=9.6, dashed=True)
    d.arrow((902, 254), (902, 264))
    d.arrow((902, 350), (902, 360))

    # Columna 4
    d.box(1108, 170, 300, 84, "Seleccionar normativa", ["D.S. 031-2010-SA (consumo)", "D.S. 004-2017-MINAM (ECA)"], CMP, size=8.2, title_size=9.6)
    d.diamond(1258, 300, 250, 64, "¿D.S. 004?", CMP, 9.2)
    d.box(1108, 352, 300, 84, "Subcategoría obligatoria", ["A1 … E3: el ECA depende", "del cuerpo de agua"], CMP, size=8.2, title_size=9.6)
    d.box(1108, 448, 300, 84, "run_comparison()", ["límite · condición", "unidad · base"], CMP, size=8.2, title_size=9.8)
    d.arrow((1258, 254), (1258, 266))
    d.arrow((1258, 332), (1258, 350), "sí", GREEN, 1.4, size=8.2, label_offset=(22, 0))
    d.arrow((1258, 436), (1258, 446))

    # Columna 5
    d.box(1464, 170, 300, 84, "Guardar Analysis", ["contadores y porcentaje", "trazabilidad"], DATA, size=8.2, title_size=9.6)
    d.box(1464, 266, 300, 84, "Consultar en pantalla", ["tabla por parámetro", "y estado"], REP, size=8.2, title_size=9.6)
    d.box(1464, 362, 300, 84, "Exportar PDF / Excel", ["análisis individual", "o consolidado"], REP, size=8.2, title_size=9.6)
    d.box(1464, 458, 300, 84, "Historial y auditoría", ["cada acción queda", "registrada"], EXT, size=8.2, title_size=9.6)
    d.box(1464, 560, 300, 40, "Fin", [], REP, align="center", title_size=10.2)
    d.arrow((1614, 254), (1614, 264))
    d.arrow((1614, 350), (1614, 360))
    d.arrow((1614, 446), (1614, 456))
    d.arrow((1614, 542), (1614, 558))

    # Conectores entre columnas
    d.elbow([(315, 410), (375, 410), (375, 208), (394, 208)], None, IA, 1.5)
    d.text(345, 394, "informe", size=8.0, color=IA)
    d.elbow([(190, 442), (190, 470), (360, 470), (360, 700), (900, 700), (900, 562)], "manual", GRAY, 1.3, dashed=True, label_at=(470, 700), size=8.2)
    d.elbow([(671, 420), (720, 420), (720, 214), (750, 214)], "sí", GREEN, 1.4, label_at=(720, 330), size=8.2)
    d.elbow([(696, 528), (736, 528), (736, 240), (750, 240)], "OCR", DOC, 1.2, dashed=True, label_at=(736, 470), size=8.0)
    d.elbow([(1052, 404), (1080, 404), (1080, 212), (1106, 212)], None, IA, 1.5)
    d.elbow([(1383, 300), (1420, 300), (1420, 470), (1408, 470)], "no", CMP, 1.3, label_at=(1420, 380), size=8.2)
    d.elbow([(1408, 510), (1448, 510), (1448, 212), (1462, 212)], None, CMP, 1.5)

    d.legend(396, 946, [("Flujo principal", GRAY, False), ("Reintento / ruta alternativa", RED, True)], size=8.2, gap=240)
    return d.save(OUT, "C_flujo_general")


# ---------------------------------------------------------------------------
# D. Clases UML
# ---------------------------------------------------------------------------
def diagram_d():
    d = Diagram("D", "Diagrama de clases del dominio", "13 tablas SQLAlchemy y sus relaciones reales", DATA)
    cols = [40, 470, 900, 1330]
    w, h = 350, 190
    rows = [120, 350, 580]

    def card(x, y, name, attrs, color, note=""):
        d.box(x, y, w, h, name, attrs, color, size=8.8, title_size=11.4)
        d.text(x + w - 12, y + 9, "«table»", size=7.2, color=MUTED, ha="right")
        if note:
            d.text(x + 12, y + h - 20, note, size=7.2, color=MUTED)

    card(cols[0], rows[0], "User", ["id · email (único)", "full_name", "hashed_password", "role · is_active", "created_at"], NAVY, "1 — N informes y extracciones")
    card(cols[1], rows[0], "LaboratoryReport", ["sample_code · report_name", "laboratory · sample_date", "file_type · status", "metadata_json", "owner_id (FK)"], FRONT, "1 — N resultados y análisis")
    card(cols[2], rows[0], "ReportResult", ["raw_parameter · parameter_key", "value_text · value_numeric", "unit · qualifier · basis", "parameter_id (FK)", "row_order"], DOC, "valor tal como lo reporta el laboratorio")
    card(cols[3], rows[0], "Parameter", ["canonical_name", "parameter_key", "category · default_unit", "aliases (JSON)", "description"], DOC, "catálogo: 180 parámetros")

    card(cols[0], rows[1], "AIExtraction", ["filename · status", "provider · confidence", "needs_review", "items_json · stats_json", "report_id / analysis_id"], IA, "trazabilidad de la extracción")
    card(cols[1], rows[1], "Analysis", ["normative_label", "subcategory_label", "total_* · found · not_found", "compliant · non_compliant", "compliance_percentage"], CMP, "una comparación por norma")
    card(cols[2], rows[1], "AnalysisResult", ["parameter_name", "result_value · unit", "norm_value_text", "status", "observation · row_order"], CMP, "una fila por parámetro evaluado")
    card(cols[3], rows[1], "AuditLog", ["action · entity", "entity_id", "detail", "user_id", "created_at"], EXT, "sin FK estricta: entidad + id")

    card(cols[0], rows[2], "Normative", ["code · short_name", "authority · version", "scope", "is_active", "source_url"], DATA, "D.S. 031 y D.S. 004")
    card(cols[1], rows[2], "NormCategory", ["code · name", "order", "description", "normative_id (FK)"], DATA, "anexos o categorías")
    card(cols[2], rows[2], "NormSubcategory", ["code · name", "order", "description", "category_id (FK)"], DATA, "A1…E3, anexos I–IV")
    card(cols[3], rows[2], "NormLimit", ["parameter_key · operator", "limit_min · limit_max", "unit · basis", "condition · special_rule", "subcategory_id / normative_id"], DATA, "809 límites cargados")

    def hrel(x1, x2, y, label):
        d.arrow((x1, y), (x2 - 2, y), None, GRAY, 1.3)
        d.text((x1 + x2) / 2, y - 18, label, size=7.2, color=MUTED, ha="center")

    hrel(cols[0] + w, cols[1], 215, "1 → 0..*")
    hrel(cols[1] + w, cols[2], 215, "1 → 0..*")
    hrel(cols[2] + w, cols[3], 215, "0..1 → 1")
    hrel(cols[0] + w, cols[1], 445, "0..1 → 1")
    hrel(cols[1] + w, cols[2], 445, "1 → 1..*")
    hrel(cols[0] + w, cols[1], 675, "1 → 1..*")
    hrel(cols[1] + w, cols[2], 675, "1 → 1..*")
    hrel(cols[2] + w, cols[3], 675, "1 → 0..*")

    d.arrow((620, rows[0] + h), (620, rows[1] - 2), None, GRAY, 1.3)
    d.text(634, rows[0] + h + 14, "1 → 0..*", size=7.2, color=MUTED)
    d.arrow((1060, rows[1]), (1060, rows[0] + h + 2), None, GRAY, 1.3, dashed=True)
    d.text(1074, rows[0] + h + 14, "0..1", size=7.2, color=MUTED)
    d.elbow([(200, rows[2] + h), (200, 792), (1470, 792), (1470, rows[2] + h + 2)],
            None, DATA, 1.2, dashed=True)
    d.text(820, 772, "Normative 1 → 0..* NormLimit · límites sin subcategoría (D.S. 031)", size=7.6, color=DATA, ha="center")

    d.box(40, 812, 1180, 118, "Lectura del modelo",
          ["Cada informe pertenece a un usuario y contiene resultados normalizados (ReportResult).",
           "Un informe puede compararse con varias normas o subcategorías: Analysis 1—N AnalysisResult.",
           "ReportResult 0..1—1 Parameter: si el nombre no se reconoce, la fila queda sin vínculo al catálogo.",
           "AIExtraction conserva la extracción original con SET NULL al borrar informe o análisis (trazabilidad)."],
          DATA, size=8.4, title_size=9.8)
    d.box(1240, 812, 470, 118, "Tabla 13 · AITrainingExample",
          ["kind · provider · created_at", "original_json y corrected_json separados", "aprende plantillas sin memorizar valores"],
          EXT, size=8.4, title_size=9.4)
    d.text(40, 946, "El comportamiento no vive en las entidades: comparison.py, reports.py y ai/* implementan la lógica sobre estas tablas.", size=8.2, color=MUTED)
    return d.save(OUT, "D_clases")


# ---------------------------------------------------------------------------
# E. Métodos y funciones
# ---------------------------------------------------------------------------
def diagram_e():
    d = Diagram("E", "Métodos y funciones principales", "Entradas, procesamiento y salidas por módulo", IA)
    cols = [
        (40, "API · routers", API, [
            ("extract_document_endpoint", "multipart + JWT", "AIExtractionOut"),
            ("confirm_extraction_endpoint", "items + normativa", "informes + análisis"),
            ("create_analysis", "report_id + normativa", "AnalysisOut"),
            ("create_manual_analysis", "muestra + resultados", "AnalysisOut"),
            ("export_analysis_pdf", "analysis_id", "FileResponse PDF"),
        ]),
        (328, "Pipeline IA", IA, [
            ("analyze_document", "archivo + catálogo", "ExtractionBundle"),
            ("standardize_items", "RawItem[]", "items + stats"),
            ("_build_suggestions", "metadatos + ítems", "alertas y normas"),
            ("_confidence", "cobertura + revisión", "score 0..1"),
            ("confirm_extraction", "vista previa validada", "informes + análisis"),
        ]),
        (616, "Documento · OCR", DOC, [
            ("extract_document", "PDF / XLSX / CSV / imagen", "DocumentContent"),
            ("_read_pdf · process_matrix", "páginas + tablas", "RawItem[]"),
            ("_words_to_matrix", "palabras con bbox", "matriz de celdas"),
            ("ocr_image_result", "PIL Image", "texto + matriz + psm"),
            ("preprocess_image", "mapa de bits", "imagen normalizada"),
        ]),
        (904, "Coincidencia", DOC, [
            ("normalize_parameter", "texto + alias", "clave canónica"),
            ("match_parameter", "nombre + unidad", "MatchResult"),
            ("names_conflict", "dos nombres", "True / False"),
            ("parse_value", "«<0.5», rango, ND", "ParsedValue"),
            ("convert_value", "valor + 2 unidades", "valor convertido"),
        ]),
        (1192, "Comparación", CMP, [
            ("run_comparison", "informe + subcategoría", "Analysis"),
            ("_find_limits", "ReportResult", "NormLimit[]"),
            ("_select_limits", "límites + condición", "límite aplicable"),
            ("evaluate_result", "resultado + límite", "Evaluation"),
            ("_numeric_status", "valor + operador", "CUMPLE / NO CUMPLE"),
        ]),
        (1480, "Informes", REP, [
            ("export_analysis_pdf", "Analysis", "PDF A4 horizontal"),
            ("export_analysis_excel", "Analysis", "XLSX de 3 hojas"),
            ("export_consolidated_pdf", "varios análisis", "PDF consolidado"),
            ("export_ai_pdf", "extracción + análisis", "PDF con trazabilidad"),
            ("export_ai_excel", "extracción + análisis", "XLSX multipágina"),
        ]),
    ]
    for x, title, color, chips in cols:
        d.chip(x, 112, 260, 40, title, color, size=9.6)
        y = 164
        for name, inp, out in chips:
            d.box(x, y, 260, 110, name + "()", [f"entrada: {inp}", f"salida: {out}"], color,
                  fill=WHITE, size=7.3, title_size=8.6)
            y += 118
    for i in range(len(cols) - 1):
        x = cols[i][0] + 260
        d.arrow((x + 3, 132), (x + 25, 132), None, GRAY, 1.2)

    d.box(40, 776, 1700, 96, "Dependencias entre módulos",
          ["La API valida el contrato y delega. analyze_document orquesta documento → OCR → coincidencia → validación y devuelve una vista previa.",
           "confirm_extraction persiste el informe, los resultados y llama a run_comparison. Los informes leen Analysis/AIExtraction y no recalculan estados.",
           "Ningún módulo de presentación implementa reglas normativas: todas viven en comparison.py y normalizer.py."],
          NAVY, size=8.6, title_size=9.8)
    d.legend(40, 946, [("Llamada directa entre módulos", GRAY, False)], size=8.2, gap=230)
    return d.save(OUT, "E_metodos")


# ---------------------------------------------------------------------------
# F. Secuencia
# ---------------------------------------------------------------------------
def diagram_f():
    d = Diagram("F", "Diagrama de secuencia", "Extracción con IA, confirmación y comparación normativa", IA)
    xs = [100, 328, 556, 784, 1012, 1240, 1468, 1696]
    names = ["Usuario", "SPA\n(navegador)", "API\n/api/*", "Pipeline\nIA", "Documento\n+ OCR",
             "BD\nSQLAlchemy", "ai.service", "Comparación"]
    colors = [NAVY, FRONT, API, IA, DOC, DATA, IA, CMP]
    for x, n, c in zip(xs, names, colors):
        d.box(x - 95, 118, 190, 58, n, [], c, size=8.4, align="center", title_size=9.4)
        d.ax.plot([x, x], [176, 926], color=LINE, lw=1.1, ls=(0, (5, 4)), zorder=1)

    msgs = [
        (0, 1, "sube el informe y elige la norma", False),
        (1, 2, "POST /ai/extract · multipart + JWT", False),
        (2, 3, "analyze_document(path)", False),
        (3, 4, "extract_document()", False),
        (4, 4, "texto → tablas → OCR automático", False),
        (4, 3, "items + metadatos + diagnóstico", True),
        (3, 3, "matching · normalización · validación", False),
        (3, 5, "load_catalog() · perfiles", False),
        (3, 2, "ExtractionBundle", True),
        (2, 1, "AIExtractionOut", True),
        (0, 1, "revisa y confirma", False),
        (1, 2, "POST /ai/{id}/confirm", False),
        (2, 6, "confirm_extraction()", False),
        (6, 5, "informe + ReportResult", False),
        (6, 7, "run_comparison()", False),
        (7, 5, "límites → estados → Analysis", False),
        (7, 6, "Analysis", True),
        (6, 2, "respuesta", True),
        (2, 1, "estados + exportación", True),
        (1, 0, "tabla por parámetro", True),
    ]
    ys = [208 + i * 36 for i in range(len(msgs))]
    spans: dict[int, list[int]] = {}
    for (src, dst, _label, _dashed), y in zip(msgs, ys):
        for idx in (src, dst):
            if idx not in spans:
                spans[idx] = [y, y]
            else:
                spans[idx] = [min(spans[idx][0], y), max(spans[idx][1], y)]
    for idx, (y0, y1) in spans.items():
        d.ax.add_patch(mpatches.Rectangle((xs[idx] - 4, y0 - 5), 8, y1 - y0 + 10,
                                         facecolor=tint(colors[idx], 0.78), edgecolor=colors[idx], lw=0.8, zorder=2))
    for i, (src, dst, label, dashed) in enumerate(msgs):
        if src == dst:
            x = xs[src]
            d.ax.plot([x, x + 34, x + 34, x + 6], [ys[i], ys[i], ys[i] + 16, ys[i] + 16],
                      color=colors[src], lw=1.2, zorder=3)
            d.ax.annotate("", xy=(x + 4, ys[i] + 16), xytext=(x + 18, ys[i] + 16),
                          arrowprops=dict(arrowstyle="-|>", color=colors[src], lw=1.1, mutation_scale=11), zorder=3)
            d.text(x + 42, ys[i] + 3, label, size=7.4, color=MUTED)
    for (src, dst, label, dashed), y in zip(msgs, ys):
        if src == dst:
            continue
        color = MUTED if dashed else colors[src]
        d.ax.add_patch(mpatches.FancyArrowPatch(
            (xs[src], y), (xs[dst], y), arrowstyle="-|>", mutation_scale=13, color=color, lw=1.4,
            linestyle=(0, (4, 3)) if dashed else "solid", shrinkA=1, shrinkB=1, zorder=4))
        d.text((xs[src] + xs[dst]) / 2, y - 14, label, size=7.5, color=color, ha="center",
               bbox=dict(boxstyle="round,pad=0.14", facecolor=WHITE, edgecolor="none"), zorder=5)

    d.legend(100, 946, [("Mensaje", GRAY, False), ("Retorno / respuesta", MUTED, True)], size=8.2, gap=210)
    d.text(1740, 946, "El orden refleja el código: la evaluación numérica ocurre sólo al confirmar.", size=8.0, color=MUTED, ha="right")
    return d.save(OUT, "F_secuencia")


# ---------------------------------------------------------------------------
# G. Componentes
# ---------------------------------------------------------------------------
def diagram_g():
    d = Diagram("G", "Diagrama de componentes", "Interfaces entre el cliente, los routers, los servicios y los datos", DOC)
    d.band(40, 110, 1720, 134, "Cliente · navegador", FRONT)
    d.band(40, 286, 1720, 184, "Servidor · API REST", API)
    d.band(40, 512, 1720, 218, "Servicios de dominio", CMP)
    d.band(40, 772, 1720, 128, "Datos y archivos", DATA)

    comp(d, 60, 148, 560, 86, "SPA · app.js", ["router por hash · 11 vistas", "Bootstrap 5.3.3 · Chart.js 4.4.3"], FRONT, size=8.4, title_size=10.2)
    comp(d, 650, 148, 470, 86, "api.js", ["fetch con Bearer JWT", "descarga Blob · manejo de errores"], FRONT, size=8.4, title_size=10.2)
    comp(d, 1150, 148, 590, 86, "Vistas del cliente", ["dashboard · IA · manual · comparación · historial", "reportes · normativa · ajustes · entrenamiento"], FRONT, size=8.4, title_size=10.2)

    comp(d, 60, 312, 780, 144, "routers/*.py · 76 endpoints",
         ["auth · reports · analyses · normatives · parameters", "dashboard · exports · settings · ai · training",
          "Pydantic valida; get_current_user y require_admin autorizan"], API, size=8.6, title_size=10.8)
    comp(d, 870, 312, 410, 144, "schemas.py", ["contratos de entrada y salida", "serialización y validación"], API, size=8.6, title_size=10.8)
    comp(d, 1310, 312, 430, 144, "deps.py · security.py", ["JWT HS256 · bcrypt", "roles admin / analyst"], EXT, size=8.6, title_size=10.8)

    comp(d, 60, 538, 390, 178, "ai/pipeline.py", ["analyze_document", "standardize_items", "confirm_extraction"], IA)
    comp(d, 480, 538, 390, 178, "ai/document.py\n+ ocr.py", ["lectura PDF/XLSX/CSV", "OCR Tesseract 5.4", "matriz por coordenadas"], DOC)
    comp(d, 900, 538, 390, 178, "ai/matching.py\n+ validation.py", ["alias y similitud", "unidades, bases, valores", "conflictos y alertas"], DOC)
    comp(d, 1320, 538, 420, 178, "comparison.py\n+ normalizer.py", ["run_comparison", "límites y condiciones", "4 estados + contadores"], CMP)

    comp(d, 60, 796, 520, 96, "models.py", ["13 tablas SQLAlchemy", "relaciones y cascadas"], DATA, size=8.6, title_size=10.2)
    comp(d, 610, 796, 470, 96, "SQLite / PostgreSQL 16", ["una sesión por petición", "809 límites normativos"], DATA, size=8.6, title_size=10.2)
    comp(d, 1110, 796, 630, 96, "storage/ + catálogo JSON", ["uploads · exports · tessdata", "ds031.json (125) · ds004.json (684)"], DATA, size=8.6, title_size=10.2)

    # Interfaces provistas (círculo) y dependencias
    d.arrow((900, 234), (900, 310), None, FRONT, 1.6)
    d.text(912, 264, "REST/JSON sobre HTTPS · Bearer JWT", size=8.2, color=FRONT)
    d.ax.add_patch(mpatches.Circle((900, 306), 6, facecolor=WHITE, edgecolor=FRONT, lw=1.2, zorder=6))

    d.arrow((450, 456), (450, 536), None, API, 1.5)
    d.text(462, 488, "llamadas Python en proceso", size=8.2, color=API)
    d.ax.add_patch(mpatches.Circle((450, 532), 6, facecolor=WHITE, edgecolor=API, lw=1.2, zorder=6))

    d.arrow((320, 716), (320, 794), None, DATA, 1.5)
    d.text(332, 748, "sesiones SQLAlchemy · archivos", size=8.2, color=DATA)
    d.ax.add_patch(mpatches.Circle((320, 790), 6, facecolor=WHITE, edgecolor=DATA, lw=1.2, zorder=6))

    d.arrow((1530, 716), (1530, 794), None, REP, 1.4, dashed=True)
    d.text(1542, 748, "escribe PDF / XLSX", size=8.2, color=REP)

    d.legend(60, 946, [("Dependencia", GRAY, False), ("Escritura de archivos", MUTED, True)], size=8.2, gap=220)
    return d.save(OUT, "G_componentes")


# ---------------------------------------------------------------------------
# H. Procesamiento de documentos
# ---------------------------------------------------------------------------
def diagram_h():
    d = Diagram("H", "Procesamiento de informes de laboratorio", "Del archivo original a la vista previa confirmada", DOC)
    d.band(40, 108, 500, 752, "1 · Lectura del archivo", DOC)
    d.band(600, 108, 500, 752, "2 · Estructuración", IA)
    d.band(1160, 108, 580, 752, "3 · Salida y control", REP)

    d.box(60, 164, 460, 76, "Recepción y validación", ["PDF · XLSX · CSV · PNG/JPG · ≤ 20 MB", "extensión, tamaño y archivo no vacío → 415 / 413"], FRONT, size=8.4)
    d.box(60, 258, 460, 84, "Lectura digital · PyMuPDF", ["texto por página y tablas detectadas", "bbox de palabras para reconstruir mallas"], DOC, size=8.4)
    d.box(60, 358, 460, 88, "Decisión de ruta", ["texto o tablas suficientes → estructurar", "insuficiente → OCR adaptativo"], AMBER, size=8.4)
    d.box(60, 462, 460, 126, "OCR adaptativo · Tesseract 5.4",
          ["render a DPI nativo o 300 · sombras y contraste", "orientación (osd) · deskew · Otsu / Sauvola",
           "PSM 4, 3 y 6: se elige la matriz con más ítems", "matriz por coordenadas + exponentes científicos"], DOC, size=8.2, title_size=9.8)
    d.box(60, 606, 460, 70, "Reintento controlado", ["texto → OCR → visual, a petición", "vuelve a extract_document con otro método"], RED, size=8.4, dashed=True)
    for a, b in ((240, 256), (342, 356), (446, 460)):
        d.arrow((290, a), (290, b), None, IA, 1.4)
    d.arrow((290, 588), (290, 604), "si falla", RED, 1.2, dashed=True, size=7.2, label_offset=(-35, 0))

    d.box(620, 164, 460, 84, "RawItem[]", ["raw_parameter · value_text · unit", "method · page · bbox · sample_code"], IA, size=8.4)
    d.box(620, 266, 460, 84, "Secciones y metadatos", ["título, laboratorio, fecha, código", "columnas por rol en tablas largas"], IA, size=8.4)
    d.box(620, 368, 460, 96, "Coincidencia de parámetros", ["exacto → alias verificados (146)", "similitud sólo en nombres largos y seguros", "protecciones: total/disuelto, libre/total"], DOC, size=8.2)
    d.box(620, 482, 460, 96, "Valores y unidades", ["parse_value: <, >, ≤, ≥, ND, rangos", "normalize_unit · convert_value", "base seca / húmeda y unidades compuestas"], DOC, size=8.2)
    d.box(620, 596, 460, 76, "Deduplicación y orden", ["misma fila repetida entre páginas o tablas", "orden estable por sección y página"], IA, size=8.4)
    for a, b in ((248, 264), (350, 366), (464, 480), (578, 594)):
        d.arrow((850, a), (850, b), None, IA, 1.4)
    d.arrow((850, 672), (850, 698), None, IA, 1.4)

    d.box(1180, 164, 540, 70, "Validación de la extracción", ["campos obligatorios · conflictos · valores atípicos", "no se corrige un valor en silencio"], REP, size=8.4)
    d.box(1180, 252, 540, 96, "Confianza y alertas", ["confianza = cobertura del catálogo y revisión necesaria", "needs_review cuando falta unidad, método o hay conflicto", "cada alerta queda asociada a su fila"], REP, size=8.2)
    d.box(1180, 366, 540, 84, "Vista previa editable", ["tabla por muestra · el analista corrige", "los valores originales se conservan"], REP, size=8.4)
    d.box(1180, 468, 540, 84, "Confirmación", ["se crean informe y resultados por muestra", "luego se ejecuta la comparación"], IA, size=8.4)
    d.box(1180, 570, 540, 110, "Traza de la ejecución",
          ["método (texto, tabla, malla, OCR) · psm usado", "páginas, tablas, ítems, errores y segundos", "base del informe de reconocimiento"],
          NAVY, size=8.4)
    for a, b in ((234, 250), (348, 364), (450, 466), (552, 568)):
        d.arrow((1450, a), (1450, b), None, REP, 1.4)
    d.arrow((1450, 680), (1450, 698), None, REP, 1.4)

    d.elbow([(520, 382), (572, 382), (572, 206), (618, 206)], None, IA, 1.4)
    d.text(564, 300, "DocumentContent", size=7.6, color=IA, rotation=90, ha="center", va="center")
    d.elbow([(1082, 620), (1132, 620), (1132, 190), (1158, 190)], None, REP, 1.4)
    d.text(1124, 420, "items + stats", size=7.6, color=REP, rotation=90, ha="center", va="center")

    d.box(60, 700, 460, 96, "Salida · DocumentContent",
          ["texto, tablas, ítems y diagnóstico", "páginas, método y errores por página"], DOC, fill=WHITE, size=8.4, title_size=9.4)
    d.box(620, 700, 460, 96, "Salida · ítems normalizados",
          ["RawItem[] con nombre, unidad y base resueltos", "más las estadísticas de la extracción"], IA, fill=WHITE, size=8.4, title_size=9.4)
    d.box(1180, 700, 540, 96, "Salida · AIExtraction",
          ["items_json y stats_json persistidos", "revisable, auditable y base de la comparación"], REP, fill=WHITE, size=8.4, title_size=9.4)
    d.text(40, 906, "El OCR sólo se activa cuando la lectura digital no produce resultados; el reintento es explícito y deja rastro.", size=8.2, color=MUTED)
    return d.save(OUT, "H_procesamiento_documentos")


# ---------------------------------------------------------------------------
# I. Algoritmo de comparación
# ---------------------------------------------------------------------------
def diagram_i():
    d = Diagram("I", "Algoritmo de comparación normativa", "Reglas determinísticas, estados y contadores", CMP)
    d.band(40, 108, 300, 812, "Entrada", CMP)
    d.band(360, 108, 640, 812, "Algoritmo por parámetro", CMP)
    d.band(1040, 108, 720, 812, "Clasificación y salida", REP)

    d.box(60, 164, 260, 100, "ReportResult[]", ["valor, unidad y base", "calificador y método", "una fila por parámetro"], DOC, size=8.4)
    d.box(60, 284, 260, 100, "Normativa", ["D.S. 031-2010-SA", "D.S. 004-2017-MINAM", "subcategoría / condición"], CMP, size=8.4)
    d.box(60, 404, 260, 100, "Catálogo", ["180 parámetros", "146 alias", "809 límites"], DATA, size=8.4)
    d.box(60, 524, 260, 150, "Sin IA en esta etapa",
          ["Toda la decisión es determinística y auditable: los mismos datos y la misma norma producen el mismo estado.",
           "La IA sólo estructuró las filas."],
          NAVY, size=8.2, title_size=9.6)

    d.box(420, 164, 520, 56, "Para cada resultado del informe", [], NAVY, align="center", title_size=10.2)
    d.box(420, 240, 520, 76, "_find_limits(result)", ["parameter_key → alias → condición de la subcategoría", "límite del D.S. 031 o del D.S. 004 según la norma elegida"], CMP, size=8.2, title_size=9.6)
    d.diamond(680, 360, 300, 64, "¿límite aplicable?", AMBER, 9.0)
    d.box(420, 410, 520, 76, "convert_value(result, límite)", ["unidad del informe → unidad del límite", "se conserva el valor original como texto"], CMP, size=8.2, title_size=9.6)
    d.diamond(680, 526, 300, 66, "¿unidad y base\ncompatibles?", AMBER, 8.8)
    d.box(420, 574, 520, 84, "Interpretar el valor", ["numérico · < · > · ausencia (ND) · rango", "el calificador cambia la comparación, no el número"], CMP, size=8.2, title_size=9.6)
    d.diamond(680, 706, 300, 66, "¿cumple el operador?", AMBER, 9.0)
    d.box(420, 754, 520, 56, "Registrar el estado y el límite aplicado", [], REP, align="center", title_size=9.4)

    d.arrow((680, 220), (680, 238), None, CMP, 1.4)
    d.arrow((680, 316), (680, 328), None, CMP, 1.4)
    d.arrow((680, 392), (680, 408), "sí", GREEN, 1.3, size=8.0, label_offset=(24, 0))
    d.arrow((680, 486), (680, 493), None, CMP, 1.4)
    d.arrow((680, 559), (680, 572), "sí", GREEN, 1.3, size=8.0, label_offset=(24, 0))
    d.arrow((680, 658), (680, 673), None, CMP, 1.4)
    d.arrow((680, 739), (680, 752), "sí", GREEN, 1.3, size=8.0, label_offset=(24, 0))

    d.box(1060, 164, 680, 346, "Estados resultantes", [], CMP, align="left", title_size=10.4)
    rows = [
        ("CUMPLE", "el valor respeta el límite del parámetro", GREEN, 30),
        ("NO CUMPLE", "excede el máximo o no alcanza el mínimo", RED, 30),
        ("NO EVALUABLE", "falta unidad, base o condición para evaluar", AMBER, 30),
        ("NO SE ENCUENTRA\nEN EL INFORME", "el parámetro no está en el documento", GRAY, 42),
    ]
    y = 212
    for name, desc, color, height in rows:
        d.chip(1080, y, 240, height, name, color, size=7.6)
        d.text(1332, y + 8, desc, size=7.3, color=INK)
        y += height + 22

    d.box(1060, 526, 680, 130, "Contadores del Analysis",
          ["found · not_found · compliant · non_compliant · not_evaluable",
           "compliance_percentage se calcula sobre los parámetros",
           "evaluables, no sobre el catálogo ni sobre los ausentes."],
          DATA, size=8.4, title_size=9.8)
    d.box(1060, 670, 680, 144, "Reglas especiales",
          ["Amonio en el D.S. 004: tabla de pH y temperatura (interpolación) para la condición de la subcategoría.",
           "El D.S. 031 usa límites por anexo (I–IV) sin subcategoría; el D.S. 004 exige A1…E3.",
           "Un parámetro ausente nunca se marca CUMPLE."],
          AMBER, size=8.4, title_size=9.8)

    # Colector de excepciones: cualquier «no» conduce a un estado no evaluable
    for y0, label in ((360, "no"), (526, "no"), (706, "no")):
        d.elbow([(830, y0), (1008, y0)], label, AMBER, 1.1, dashed=True, label_at=(900, y0 - 12), size=7.8)
    d.ax.plot([1008, 1008], [360, 706], color=AMBER, lw=1.1, ls=(0, (4, 3)), zorder=1)
    d.elbow([(1008, 472), (1058, 472)], None, AMBER, 1.3, dashed=True)
    d.ax.add_patch(mpatches.Circle((1008, 472), 4, facecolor=AMBER, edgecolor="none", zorder=5))
    d.text(1082, 460, "Las tres rutas «no» terminan en un estado no evaluable o no encontrado.", size=7.6, color=AMBER)

    d.elbow([(420, 782), (392, 782), (392, 192), (418, 192)], None, CMP, 1.1, dashed=True)
    d.text(386, 487, "siguiente parámetro", size=7.4, color=CMP, rotation=90, ha="center", va="center")
    d.legend(60, 946, [("Flujo de decisión", GRAY, False), ("Excepción / no evaluable", MUTED, True)], size=8.2, gap=240)
    return d.save(OUT, "I_comparacion_normativa")


# ---------------------------------------------------------------------------
# J. Despliegue
# ---------------------------------------------------------------------------
def diagram_j():
    d = Diagram("J", "Diagrama de despliegue", "Entorno real: contenedor, base de datos y servicios opcionales", EXT)
    d.ax.add_patch(mpatches.FancyBboxPatch((430, 108), 820, 590, boxstyle="round,pad=0,rounding_size=12",
                                           facecolor=tint(API, 0.95), edgecolor=API, lw=1.4, linestyle=(0, (6, 4))))
    d.text(446, 120, "HOST DOCKER · docker-compose.yml", size=9.6, color=API, weight="bold")

    d.box(40, 150, 310, 160, "Cliente · navegador",
          ["Chrome, Edge o Firefox", "http(s)://servidor:8000", "token JWT en localStorage"], FRONT, size=8.4, title_size=10.4)
    d.box(1330, 150, 430, 170, "PostgreSQL 16",
          ["imagen postgres:16-alpine", "puerto 5432 · volumen pgdata", "base aqua_norm", "13 tablas · 809 límites"], DATA, size=8.4, title_size=10.4)
    d.box(1330, 400, 430, 170, "LLM / visión (opcional)",
          ["OpenAI u Ollama por HTTPS", "AI_LLM_ENABLED=false por defecto", "sólo sugiere nombres", "de parámetros ambiguos"], EXT, size=8.4, title_size=10.4, dashed=True)
    d.box(40, 560, 310, 170, "Modo desarrollo · Windows",
          ["venv + uvicorn --reload", "SQLite backend/aqua_norm.db", "sin Docker ni PostgreSQL", "mismas pruebas: 109 ok"], FRONT, size=8.4, title_size=10.4, dashed=True, fill=WHITE)

    inner = [
        ("Contenedor app · python:3.12-slim", ["uvicorn app.main:app --host 0.0.0.0 --port 8000", "Tesseract instalado en la imagen · usuario no root 10001"], API),
        ("FastAPI + frontend estático", ["76 endpoints · fallback SPA · CORS · /api/health", "Pydantic valida cada contrato"], API),
        ("Tesseract OCR 5.4 · local", ["idiomas spa, eng, osd · tessdata en storage/", "se usa sólo si la lectura digital no basta"], DOC),
        ("Volumen storage/", ["uploads/ · exports/ · tessdata/", "los archivos sobreviven al contenedor"], DATA),
        ("Healthcheck y configuración", ["HEALTHCHECK /api/health cada 30 s", "DATABASE_URL · SECRET_KEY · AI_* por entorno"], EXT),
        ("Migraciones al iniciar", ["create_all + ALTER TABLE idempotente", "seed de normativas, parámetros y límites"], DATA),
    ]
    y = 158
    for title, lines, color in inner:
        d.box(460, y, 760, 78, title, lines, color, size=8.4, title_size=9.8)
        y += 88

    d.arrow((350, 232), (428, 232), "HTTP :8000", FRONT, 1.6, size=8.0, label_offset=(0, -16))
    d.arrow((1220, 200), (1328, 200), "TCP 5432", DATA, 1.6, size=8.0, label_offset=(0, -16))
    d.arrow((1250, 428), (1328, 428), "HTTPS", EXT, 1.3, dashed=True, size=8.0, label_offset=(0, -16))
    d.arrow((350, 640), (428, 640), "local", FRONT, 1.2, dashed=True, size=8.0, label_offset=(0, -16))

    d.text(40, 812, "La misma imagen sirve para desarrollo y producción; sólo cambian DATABASE_URL, las variables AI_* y el proxy TLS.", size=8.2, color=MUTED)
    d.text(40, 832, "El puerto 8000 se publica al host; PostgreSQL queda en la red interna de docker-compose salvo que se exponga.", size=8.2, color=MUTED)
    d.legend(40, 946, [("Despliegue principal", GRAY, False), ("Componente opcional o local", MUTED, True)], size=8.2, gap=250)
    return d.save(OUT, "J_despliegue")


if __name__ == "__main__":
    requested = set(sys.argv[1:]) or set("ABCDEFGHIJ")
    funcs = {
        "A": diagram_a, "B": diagram_b, "C": diagram_c, "D": diagram_d, "E": diagram_e,
        "F": diagram_f, "G": diagram_g, "H": diagram_h, "I": diagram_i, "J": diagram_j,
    }
    for key in sorted(requested):
        if key in funcs:
            print(funcs[key]())