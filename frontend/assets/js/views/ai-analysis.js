import { api, download } from '../api.js';
import { ensureNormatives, state } from '../state.js';
import {
  confirmAction,
  emptyState,
  escapeHtml,
  formatDate,
  formatDateTime,
  formatNumber,
  navigate,
  setBusy,
  statusBadge,
  toast,
} from '../ui.js';

const PAGE_SIZE = 40;

const STATUS_FILTERS = [
  { value: 'all', label: 'Todos' },
  { value: 'review', label: 'Requieren revisión' },
  { value: 'recognized', label: 'Reconocidos' },
  { value: 'unrecognized', label: 'Sin clasificar' },
];

function isDs004(normative) {
  return String(normative?.code || '').toUpperCase().startsWith('DS004');
}

function parameterDatalist() {
  const names = (state.parameters || [])
    .map((parameter) => parameter.canonical_name)
    .filter(Boolean)
    .slice(0, 800);
  return `<datalist id="ai-parameter-options">${names.map((name) => `<option value="${escapeHtml(name)}"></option>`).join('')}</datalist>`;
}

function confidenceBadge(value) {
  const number = Number(value || 0);
  const cls = number >= 0.8 ? 'badge-cumple' : number >= 0.55 ? 'badge-no-evaluable' : 'badge-no-cumple';
  return `<span class="badge-status ${cls}">${formatNumber(number * 100, 0)}%</span>`;
}

function matchBadge(item) {
  if (item.matched) return '<span class="badge-status badge-cumple"><i class="bi bi-check2"></i> Reconocido</span>';
  return '<span class="badge-status badge-neutral"><i class="bi bi-question-lg"></i> Sin clasificar</span>';
}

function extractionStatusBadge(status) {
  const classes = {
    confirmado: 'badge-cumple',
    revision: 'badge-no-evaluable',
    extraido: 'badge-neutral',
    procesando: 'badge-no-evaluable',
    pendiente: 'badge-neutral',
    error: 'badge-no-cumple',
  };
  return `<span class="badge-status ${classes[status] || 'badge-neutral'}">${escapeHtml(status || '—')}</span>`;
}

function batchPanel(batch) {
  const items = batch.items || [];
  const finished = Number(batch.completed || 0) + Number(batch.failed || 0);
  const running = Number(batch.pending || 0) + Number(batch.processing || 0) > 0;
  const percent = batch.total ? Math.round((finished / batch.total) * 100) : 0;
  return `
    <div class="card-soft mb-3" id="ai-batch-panel">
      <div class="card-header d-flex flex-wrap justify-content-between align-items-start gap-2">
        <div>
          <h2 class="section-title">Lote de ${formatNumber(batch.total)} documento(s)</h2>
          <p class="section-sub">Cada archivo se procesa por separado. Las muestras no se mezclan entre documentos.</p>
        </div>
        <div class="d-flex flex-wrap gap-2">
          <button class="btn btn-sm btn-outline-primary" type="button" data-batch-export="pdf" ${finished ? '' : 'disabled'}>
            <i class="bi bi-filetype-pdf me-1"></i>PDF consolidado
          </button>
          <button class="btn btn-sm btn-outline-success" type="button" data-batch-export="xlsx" ${finished ? '' : 'disabled'}>
            <i class="bi bi-file-earmark-excel me-1"></i>Excel consolidado
          </button>
        </div>
      </div>
      <div class="card-body">
        <div class="d-flex flex-wrap gap-2 mb-2">
          <span class="badge-status badge-neutral">${formatNumber(batch.completed)} completados</span>
          <span class="badge-status badge-no-evaluable">${formatNumber(batch.processing)} procesando</span>
          <span class="badge-status badge-neutral">${formatNumber(batch.pending)} pendientes</span>
          <span class="badge-status badge-no-cumple">${formatNumber(batch.failed)} con error</span>
        </div>
        <div class="progress mb-3" style="height:7px;">
          <div class="progress-bar ${running ? 'progress-bar-striped progress-bar-animated' : 'bg-success'}" style="width:${percent}%"></div>
        </div>
        <div class="table-responsive scroll-x">
          <table class="table table-aqua align-middle">
            <thead><tr><th>Documento</th><th>Estado</th><th>Confianza</th><th>Resultados</th><th>Muestras</th><th class="text-end">Acciones</th></tr></thead>
            <tbody>
              ${items.map((item) => `
                <tr>
                  <td><div class="fw-semibold text-truncate" style="max-width:280px;">${escapeHtml(item.filename)}</div>
                    <div class="list-sub">${escapeHtml((item.file_type || '').toUpperCase())}</div></td>
                  <td>${extractionStatusBadge(item.status)}</td>
                  <td>${confidenceBadge(item.confidence)}</td>
                  <td>${formatNumber(item.stats?.total_items || 0)}</td>
                  <td class="small text-muted">${escapeHtml((item.stats?.samples || []).slice(0, 3).join(', ') || '—')}</td>
                  <td class="text-end">
                    <a class="btn btn-sm btn-outline-primary ${item.status === 'pendiente' || item.status === 'procesando' ? 'disabled' : ''}" href="#/analisis-ia?id=${item.id}">
                      <i class="bi bi-box-arrow-in-right"></i>
                    </a>
                  </td>
                </tr>`).join('')}
            </tbody>
          </table>
        </div>
        ${running ? '<div class="form-text mt-2">Procesando documentos. Puede abrir un archivo terminado mientras los demás continúan.</div>' : ''}
        ${batch.failed ? '<div class="alert alert-warn-soft mt-3 mb-0">Algunos documentos no se pudieron procesar. Abra el detalle para revisar la advertencia; el resto del lote no se vio afectado.</div>' : ''}
      </div>
    </div>`;
}

function capabilityPills(caps) {
  const formats = (caps.supported_formats || []).map((format) => format.replace('.', '').toUpperCase());
  return `
    <div class="d-flex flex-wrap gap-2 align-items-center">
      <span class="badge-status badge-neutral"><i class="bi bi-file-earmark-text"></i> ${escapeHtml(formats.join(' · ') || 'PDF · XLSX · CSV')}</span>
      <span class="badge-status ${caps.ocr_available ? (caps.ocr?.status === 'parcial' ? 'badge-no-evaluable' : 'badge-cumple') : 'badge-neutral'}">
        <i class="bi bi-eye"></i> OCR ${caps.ocr_available ? (caps.ocr?.status === 'parcial' ? 'con limitaciones' : 'disponible') : 'no disponible'}
      </span>
      <span class="badge-status ${caps.llm_available ? 'badge-cumple' : 'badge-neutral'}">
        <i class="bi bi-stars"></i> LLM ${caps.llm_available ? escapeHtml(caps.llm_provider || 'activo') : 'desactivado'}
      </span>
      <span class="badge-status ${caps.vision_available ? 'badge-cumple' : 'badge-neutral'}">
        <i class="bi bi-image"></i> IA visual ${caps.vision_available ? escapeHtml(caps.vision_model || 'activa') : 'desactivada'}
      </span>
      <span class="badge-status ${caps.external_allowed ? 'badge-no-evaluable' : 'badge-neutral'}">
        <i class="bi bi-shield-lock"></i> ${caps.external_allowed ? 'Envío externo autorizado' : 'Solo procesamiento local'}
      </span>
    </div>`;
}

function ocrStatusIcon(status) {
  if (status === 'ok') return 'bi-check-circle text-success';
  if (status === 'parcial') return 'bi-exclamation-triangle text-warning';
  return 'bi-x-circle text-danger';
}

function ocrDiagnosticsHtml(info) {
  if (!info) return '';
  const components = info.components || [];
  const rows = components.map((component) => `
    <div class="d-flex justify-content-between align-items-start gap-2 py-1 border-bottom">
      <span class="small"><i class="bi ${ocrStatusIcon(component.status)} me-1"></i>${escapeHtml(component.label || component.name)}</span>
      <span class="small text-muted text-end" style="max-width:62%;">${escapeHtml(component.detail || '')}</span>
    </div>`).join('');
  const test = info.test ? `
    <div class="small mt-2 ${info.test.ok ? 'text-success' : 'text-warning'}">
      <i class="bi ${info.test.ok ? 'bi-check2-circle' : 'bi-exclamation-triangle'} me-1"></i>
      Prueba de OCR: ${info.test.ok ? 'correcta' : 'no concluyente'}
      ${info.test.seconds ? ` · ${formatNumber(info.test.seconds, 2)} s` : ''}
      ${info.test.text ? ` · «${escapeHtml(info.test.text.split('\n')[0])}»` : ''}
    </div>` : '';
  return `${rows}${test}`;
}

function ocrStatusPanel(caps) {
  const info = caps?.ocr;
  return `
    <div class="card border mt-3" id="ai-ocr-panel">
      <div class="card-body py-3">
        <div class="d-flex justify-content-between align-items-start gap-2">
          <div class="fw-bold small"><i class="bi bi-activity me-1"></i>Diagnóstico de OCR</div>
          <button class="btn btn-sm btn-outline-secondary" type="button" id="ai-ocr-check">
            <i class="bi bi-arrow-clockwise me-1"></i>Comprobar
          </button>
        </div>
        <div class="small mt-1 ${info?.available ? 'text-muted' : 'text-warning'}" id="ai-ocr-message">
          ${escapeHtml(info?.message || 'Compruebe Tesseract, los idiomas y PyMuPDF antes de cargar documentos escaneados.')}
        </div>
        <div class="mt-2" id="ai-ocr-components">${ocrDiagnosticsHtml(info)}</div>
      </div>
    </div>`;
}

function homeView(caps, extractions) {
  const recent = extractions.items || [];
  return `
    <div class="page-head">
      <div>
        <h1>Análisis inteligente con IA</h1>
        <p>Lea informes en PDF, Excel, CSV o imágenes, revise la extracción y compare con la normativa usando el motor determinístico.</p>
      </div>
      <div class="actions">
        <a class="btn btn-outline-primary btn-sm" href="#/historial"><i class="bi bi-clock-history me-1"></i>Historial</a>
      </div>
    </div>

    <div class="card-soft mb-3">
      <div class="card-body">
        <div class="row g-4">
          <div class="col-lg-7">
            <div class="dropzone" id="ai-dropzone" role="button" tabindex="0">
              <div class="dz-icon"><i class="bi bi-stars"></i></div>
              <h3>Arrastre uno o varios informes aquí o haga clic para seleccionar</h3>
              <p>PDF, Excel, CSV o imagen escaneada · Sin límite arbitrario de archivos · Máximo ${formatNumber(caps.max_upload_mb || 20)} MB por archivo</p>
              <input type="file" id="ai-file-input" class="d-none" multiple accept=".pdf,.xlsx,.xlsm,.csv,.png,.jpg,.jpeg,.tif,.tiff,.bmp,.webp">
            </div>
            <div id="ai-upload-error" class="alert alert-danger-soft d-none mt-3 mb-0"></div>
            <div id="ai-upload-progress" class="ai-progress mt-3 d-none">
              <div class="d-flex justify-content-between small text-muted mb-1">
                <span id="ai-upload-stage">Preparando documentos…</span>
                <span id="ai-upload-filename"></span>
              </div>
              <div class="progress" style="height:7px;">
                <div class="progress-bar progress-bar-striped progress-bar-animated" style="width:100%"></div>
              </div>
              <div class="form-text mt-2">Cada documento se procesa por separado. Los informes extensos pueden tardar; no cierre la ventana.</div>
            </div>
            <div id="ai-batch-slot" class="mt-3"></div>
          </div>
          <div class="col-lg-5">
            <div class="alert alert-soft mb-3">
              <div class="fw-bold mb-1"><i class="bi bi-info-circle me-1"></i>Extracción asistida y auditable</div>
              La IA sólo estructura y estandariza la información. Los valores originales se conservan y los
              casos ambiguos se marcan para revisión. La evaluación numérica siempre la realiza el motor
              normativo determinístico.
            </div>
            ${capabilityPills(caps)}
            ${ocrStatusPanel(caps)}
            <ul class="list-clean small text-muted mt-3">
              <li><i class="bi bi-check2 text-success me-2"></i>Reconoce tablas anchas y largas, metadatos y muestras QC.</li>
              <li><i class="bi bi-check2 text-success me-2"></i>Normaliza nombres y unidades sin inventar equivalencias.</li>
              <li><i class="bi bi-check2 text-success me-2"></i>Conserva página, tabla, fila y columna de cada resultado.</li>
              <li><i class="bi bi-check2 text-success me-2"></i>Permite corregir y confirmar antes de comparar.</li>
            </ul>
          </div>
        </div>
      </div>
    </div>

    <div class="card-soft">
      <div class="card-header d-flex justify-content-between align-items-center">
        <div>
          <h2 class="section-title">Análisis recientes</h2>
          <p class="section-sub">Retome una extracción en revisión o consulte un análisis confirmado.</p>
        </div>
        <span class="badge-status badge-neutral">${formatNumber(extractions.total || recent.length)} registros</span>
      </div>
      <div class="card-body">
        ${recent.length ? `
          <div class="table-responsive scroll-x">
            <table class="table table-aqua align-middle">
              <thead>
                <tr>
                  <th>Archivo</th>
                  <th>Estado</th>
                  <th>Confianza</th>
                  <th>Resultados</th>
                  <th>Muestras</th>
                  <th>Fecha</th>
                  <th class="text-end">Acciones</th>
                </tr>
              </thead>
              <tbody>
                ${recent.map((item) => `
                  <tr>
                    <td>
                      <div class="fw-semibold text-truncate" style="max-width:280px;">${escapeHtml(item.filename)}</div>
                      <div class="list-sub">${escapeHtml((item.file_type || '').toUpperCase())} · ${escapeHtml(item.provider || '')}</div>
                      ${['parcial', 'sin_resultados', 'error'].includes(item.stats?.document_status)
                        ? `<div class="list-sub text-warning"><i class="bi bi-exclamation-triangle me-1"></i>${escapeHtml(item.stats?.document_status === 'parcial' ? 'Reconocimiento parcial' : item.stats?.document_status === 'sin_resultados' ? 'Sin resultados reconocidos' : 'Error de lectura')}</div>`
                        : ''}
                    </td>
                    <td>${extractionStatusBadge(item.status)}</td>
                    <td>${confidenceBadge(item.confidence)}</td>
                    <td>${formatNumber(item.stats?.total_items || 0)}</td>
                    <td class="small text-muted">${escapeHtml((item.stats?.samples || []).slice(0, 3).join(', ') || '—')}</td>
                    <td class="small text-muted">${formatDateTime(item.created_at)}</td>
                    <td class="text-end">
                      <div class="d-inline-flex gap-1">
                        <a class="btn btn-sm btn-outline-primary" href="#/analisis-ia?id=${item.id}"><i class="bi bi-box-arrow-in-right"></i></a>
                        <button class="btn btn-sm btn-outline-danger" type="button" data-delete-extraction="${item.id}" title="Eliminar"><i class="bi bi-trash"></i></button>
                      </div>
                    </td>
                  </tr>`).join('')}
              </tbody>
            </table>
          </div>` : emptyState(
            'bi-stars',
            'Aún no hay análisis inteligentes',
            'Cargue un informe de laboratorio para obtener una vista previa editable con trazabilidad.',
          )}
      </div>
    </div>`;
}

function summaryMetrics(extraction) {
  const stats = extraction.stats || {};
  return `
    <div class="result-summary ai-summary mb-3">
      <div class="result-metric"><div class="value">${formatNumber(stats.total_items || extraction.items?.length || 0)}</div><div class="label">Resultados</div></div>
      <div class="result-metric"><div class="value text-success">${formatNumber(stats.recognized || 0)}</div><div class="label">Reconocidos</div></div>
      <div class="result-metric"><div class="value text-warning">${formatNumber(stats.unrecognized || 0)}</div><div class="label">Sin clasificar</div></div>
      <div class="result-metric"><div class="value text-warning">${formatNumber(stats.needs_review || 0)}</div><div class="label">Por revisar</div></div>
      <div class="result-metric"><div class="value">${formatNumber((extraction.confidence || 0) * 100, 0)}%</div><div class="label">Confianza</div></div>
      <div class="result-metric"><div class="value">${formatNumber((stats.samples || []).length)}</div><div class="label">Muestras</div></div>
    </div>`;
}

function metadataForm(metadata, disabled) {
  const dis = disabled ? 'disabled' : '';
  return `
    <form id="ai-metadata-form" class="row g-3" novalidate>
      <div class="col-md-6">
        <label class="form-label" for="ai-meta-sample">Código de muestra *</label>
        <input class="form-control" id="ai-meta-sample" data-meta="sample_code" required ${dis} value="${escapeHtml(metadata.sample_code || '')}">
      </div>
      <div class="col-md-6">
        <label class="form-label" for="ai-meta-name">Nombre del informe *</label>
        <input class="form-control" id="ai-meta-name" data-meta="report_name" required ${dis} value="${escapeHtml(metadata.report_name || '')}">
      </div>
      <div class="col-md-4">
        <label class="form-label" for="ai-meta-number">Número de informe</label>
        <input class="form-control" id="ai-meta-number" data-meta="report_number" ${dis} value="${escapeHtml(metadata.report_number || '')}">
      </div>
      <div class="col-md-8">
        <label class="form-label" for="ai-meta-lab">Laboratorio</label>
        <input class="form-control" id="ai-meta-lab" data-meta="laboratory" ${dis} value="${escapeHtml(metadata.laboratory || '')}">
      </div>
      <div class="col-md-6">
        <label class="form-label" for="ai-meta-applicant">Solicitante</label>
        <input class="form-control" id="ai-meta-applicant" data-meta="applicant" ${dis} value="${escapeHtml(metadata.applicant || '')}">
      </div>
      <div class="col-md-6">
        <label class="form-label" for="ai-meta-project">Proyecto</label>
        <input class="form-control" id="ai-meta-project" data-meta="project" ${dis} value="${escapeHtml(metadata.project || '')}">
      </div>
      <div class="col-md-6">
        <label class="form-label" for="ai-meta-stype">Tipo de muestra</label>
        <input class="form-control" id="ai-meta-stype" data-meta="sample_type" ${dis} value="${escapeHtml(metadata.sample_type || '')}">
      </div>
      <div class="col-md-6">
        <label class="form-label" for="ai-meta-origin">Procedencia</label>
        <input class="form-control" id="ai-meta-origin" data-meta="sample_origin" ${dis} value="${escapeHtml(metadata.sample_origin || '')}">
      </div>
      <div class="col-md-6">
        <label class="form-label" for="ai-meta-matrix">Matriz</label>
        <input class="form-control" id="ai-meta-matrix" data-meta="matrix" ${dis} value="${escapeHtml(metadata.matrix || '')}" placeholder="Agua de consumo humano, río, efluente…">
      </div>
      <div class="col-md-3">
        <label class="form-label" for="ai-meta-stime">Hora de muestreo</label>
        <input class="form-control" id="ai-meta-stime" data-meta="sampling_time" ${dis} value="${escapeHtml(metadata.sampling_time || '')}" placeholder="5:50 p.m.">
      </div>
      <div class="col-md-3">
        <label class="form-label" for="ai-meta-sdate">Fecha de muestreo</label>
        <input class="form-control" type="date" id="ai-meta-sdate" data-meta="sample_date" ${dis} value="${escapeHtml(String(metadata.sample_date || '').slice(0, 10))}">
      </div>
      <div class="col-md-3">
        <label class="form-label" for="ai-meta-rdate">Fecha de recepción</label>
        <input class="form-control" type="date" id="ai-meta-rdate" data-meta="received_date" ${dis} value="${escapeHtml(String(metadata.received_date || '').slice(0, 10))}">
      </div>
      <div class="col-md-3">
        <label class="form-label" for="ai-meta-adate">Fecha de análisis</label>
        <input class="form-control" type="date" id="ai-meta-adate" data-meta="analysis_date" ${dis} value="${escapeHtml(String(metadata.analysis_date || '').slice(0, 10))}">
      </div>
      <div class="col-md-3">
        <label class="form-label" for="ai-meta-pdate">Fecha de informe</label>
        <input class="form-control" type="date" id="ai-meta-pdate" data-meta="report_date" ${dis} value="${escapeHtml(String(metadata.report_date || '').slice(0, 10))}">
      </div>
      <div class="col-md-3">
        <label class="form-label" for="ai-meta-responsible">Responsable</label>
        <input class="form-control" id="ai-meta-responsible" data-meta="responsible" ${dis} value="${escapeHtml(metadata.responsible || '')}">
      </div>
      <div class="col-12">
        <label class="form-label" for="ai-meta-reference">Documento de consulta</label>
        <textarea class="form-control" id="ai-meta-reference" data-meta="reference_document" rows="2" ${dis}>${escapeHtml(metadata.reference_document || '')}</textarea>
      </div>
      <div class="col-12">
        <label class="form-label" for="ai-meta-notes">Notas de la extracción</label>
        <textarea class="form-control" id="ai-meta-notes" data-meta="notes" rows="2" ${dis}>${escapeHtml(metadata.notes || '')}</textarea>
      </div>
    </form>`;
}

function normativeCards(normatives, selectedId) {
  return normatives.map((normative) => `
    <label class="standard-card d-block ${Number(normative.id) === Number(selectedId) ? 'border-primary' : ''}" style="cursor:pointer;">
      <input class="form-check-input d-none" type="radio" name="ai_normative_id" value="${normative.id}" ${Number(normative.id) === Number(selectedId) ? 'checked' : ''}>
      <div class="d-flex justify-content-between align-items-start gap-2">
        <div>
          <div class="code">${escapeHtml(normative.code)}</div>
          <h4>${escapeHtml(normative.short_name)}</h4>
          <p>${escapeHtml(normative.scope)}</p>
        </div>
        <span class="badge-status badge-neutral">${formatNumber(normative.limits_count)} límites</span>
      </div>
    </label>`).join('');
}

function subcategoryOptions(normative, selectedId) {
  if (!normative) return '';
  const options = [];
  (normative.categories || []).forEach((category) => {
    (category.subcategories || []).forEach((subcategory) => {
      options.push(`<option value="${subcategory.id}" ${Number(subcategory.id) === Number(selectedId) ? 'selected' : ''}>
        ${escapeHtml(subcategory.code)} · ${escapeHtml(subcategory.name)}
      </option>`);
    });
  });
  return options.join('');
}

function itemsTable(items, filtered, page, disabled) {
  const start = (page - 1) * PAGE_SIZE;
  const visible = filtered.slice(start, start + PAGE_SIZE);
  const dis = disabled ? 'disabled' : '';
  if (!visible.length) {
    return `<div class="text-center py-4 text-muted small">No hay resultados que coincidan con los filtros seleccionados.</div>`;
  }
  return `
    <div class="table-responsive scroll-x">
      <table class="table table-aqua align-middle ai-items-table">
        <thead>
          <tr>
            <th style="width:34px;">#</th>
            <th style="min-width:240px;">Parámetro</th>
            <th style="min-width:120px;">Resultado</th>
            <th style="min-width:100px;">Unidad</th>
            <th style="min-width:140px;">Muestra</th>
            <th>Confianza</th>
            <th>Trazabilidad</th>
            <th class="text-center">Revisión</th>
            ${dis ? '' : '<th class="text-center">Quitar</th>'}
          </tr>
        </thead>
        <tbody>
          ${visible.map(({ item, index }) => `
            <tr class="${item.review_required ? 'row-review' : ''}">
              <td class="text-muted small">${index + 1}</td>
              <td>
                <input class="form-control form-control-sm table-input" list="ai-parameter-options"
                  data-item-index="${index}" data-field="parameter_name" ${dis}
                  value="${escapeHtml(item.parameter_name || item.raw_parameter || '')}" placeholder="Nombre del parámetro">
                <div class="list-sub mt-1">
                  Original: ${escapeHtml(item.raw_parameter || '—')}
                  ${item.matched ? '' : ' · <span class="review-flag">sin coincidencia segura</span>'}
                </div>
                ${item.parameter_code || item.section ? `<div class="list-sub">
                  ${item.parameter_code ? `Cód. ${escapeHtml(item.parameter_code)}` : ''}
                  ${item.parameter_code && item.section ? ' · ' : ''}
                  ${item.section ? escapeHtml(item.section) : ''}
                </div>` : ''}
                ${item.issues && item.issues.length ? `<div class="ai-issue">${escapeHtml(item.issues[0])}</div>` : ''}
              </td>
              <td>
                <input class="form-control form-control-sm table-input-sm" data-item-index="${index}" data-field="value_text" ${dis}
                  value="${escapeHtml(item.value_text || '')}" placeholder="Valor">
                ${item.raw_value && item.raw_value !== item.value_text ? `<div class="list-sub">Original: ${escapeHtml(item.raw_value)}</div>` : ''}
                ${item.detection_limit ? `<div class="list-sub">LD: ${escapeHtml(item.detection_limit)}</div>` : ''}
                ${item.qualifier ? `<div class="list-sub">Cualificador: ${escapeHtml(item.qualifier)}</div>` : ''}
              </td>
              <td>
                <input class="form-control form-control-sm table-input-sm" data-item-index="${index}" data-field="unit" ${dis}
                  value="${escapeHtml(item.unit || '')}" placeholder="Unidad">
                ${item.unit_raw && item.unit_raw !== item.unit ? `<div class="list-sub">Original: ${escapeHtml(item.unit_raw)}</div>` : ''}
              </td>
              <td>
                <input class="form-control form-control-sm table-input-sm" data-item-index="${index}" data-field="sample_code" ${dis}
                  value="${escapeHtml(item.sample_code || '')}" placeholder="Muestra">
                <div class="list-sub">${escapeHtml(item.sample_type || 'muestra')}</div>
              </td>
              <td>
                ${confidenceBadge(item.confidence)}
                <div class="mt-1">${matchBadge(item)}</div>
              </td>
              <td class="small text-muted">
                ${item.page ? `Pág. ${escapeHtml(item.page)}` : '—'}
                ${item.location ? `<div class="list-sub">${escapeHtml(item.location)}</div>` : ''}
              </td>
              <td class="text-center">
                <input class="form-check-input" type="checkbox" data-item-index="${index}" data-field="review_required" ${dis} ${item.review_required ? 'checked' : ''} title="Marcar para revisión">
              </td>
              ${dis ? '' : `<td class="text-center"><button class="btn btn-sm btn-outline-danger" type="button" data-ai-remove="${index}" title="Quitar esta fila de la vista previa"><i class="bi bi-trash"></i></button></td>`}
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

function pagination(filteredCount, page) {
  const totalPages = Math.max(1, Math.ceil(filteredCount / PAGE_SIZE));
  const buttons = [];
  const start = Math.max(1, page - 2);
  const end = Math.min(totalPages, start + 4);
  for (let number = start; number <= end; number += 1) {
    buttons.push(`<button class="btn btn-sm ${number === page ? 'btn-primary' : 'btn-outline-primary'}" type="button" data-ai-page="${number}">${number}</button>`);
  }
  return `
    <div class="ai-pagination d-flex flex-wrap justify-content-between align-items-center gap-2 mt-3">
      <div class="small text-muted">Mostrando ${filteredCount ? ((page - 1) * PAGE_SIZE) + 1 : 0}–${Math.min(page * PAGE_SIZE, filteredCount)} de ${formatNumber(filteredCount)} resultados</div>
      <div class="d-flex align-items-center gap-1">
        <button class="btn btn-sm btn-outline-primary" type="button" data-ai-page="${page - 1}" ${page <= 1 ? 'disabled' : ''}><i class="bi bi-chevron-left"></i></button>
        ${buttons.join('')}
        <button class="btn btn-sm btn-outline-primary" type="button" data-ai-page="${page + 1}" ${page >= totalPages ? 'disabled' : ''}><i class="bi bi-chevron-right"></i></button>
      </div>
    </div>`;
}

function confirmationBox(result) {
  const reports = result.reports || (result.report ? [result.report] : []);
  const analyses = result.analyses || (result.analysis ? [result.analysis] : []);
  if (!reports.length) return '';
  return `
    <div class="alert alert-soft mb-3">
      <div class="d-flex gap-3 align-items-start">
        <i class="bi bi-check-circle-fill text-success fs-4"></i>
        <div class="flex-grow-1">
          <div class="fw-bold">Extracción confirmada. Se crearon ${reports.length} informe(s) y ${analyses.length} análisis normativo(s).</div>
          <div class="small mt-1">Los resultados de control/QC se excluyeron según la selección. La evaluación numérica se ejecutó con el motor determinístico.</div>
          <div class="d-flex flex-wrap gap-2 mt-2">
            ${reports.map((report) => `<span class="badge-status badge-neutral"><i class="bi bi-file-earmark-medical"></i> ${escapeHtml(report.sample_code)} · ${formatNumber(report.results_count)} resultados</span>`).join('')}
          </div>
          ${analyses.length ? `
            <div class="table-responsive mt-3">
              <table class="table table-aqua align-middle">
                <thead><tr><th>Muestra</th><th>Normativa</th><th>Cumple</th><th>No cumple</th><th>No evaluable</th><th>% Cumplimiento</th><th></th></tr></thead>
                <tbody>
                  ${analyses.map((analysis) => `
                    <tr>
                      <td class="fw-semibold">${escapeHtml(analysis.report?.sample_code || '—')}</td>
                      <td>${escapeHtml(analysis.normative_label || '')}${analysis.subcategory_label ? `<div class="list-sub">${escapeHtml(analysis.subcategory_label)}</div>` : ''}</td>
                      <td class="text-success fw-semibold">${formatNumber(analysis.compliant)}</td>
                      <td class="text-danger fw-semibold">${formatNumber(analysis.non_compliant)}</td>
                      <td class="text-warning fw-semibold">${formatNumber(analysis.not_evaluable)}</td>
                      <td class="fw-semibold">${formatNumber(analysis.compliance_percentage, 1)}%</td>
                      <td class="text-end"><a class="btn btn-sm btn-outline-primary" href="#/comparacion?id=${analysis.id}">Abrir comparación</a></td>
                    </tr>`).join('')}
                </tbody>
              </table>
            </div>` : ''}
        </div>
      </div>
    </div>`;
}

export async function renderAiAnalysis(container, params) {
  const [caps, normatives, extractions] = await Promise.all([
    api('/ai/capabilities').catch(() => ({
      enabled: false,
      ocr_available: false,
      llm_available: false,
      llm_provider: 'none',
      vision_available: false,
      vision_model: null,
      external_allowed: false,
      supported_formats: ['.pdf', '.xlsx', '.xlsm', '.csv'],
      max_upload_mb: 20,
    })),
    ensureNormatives().catch(() => []),
    api('/ai?limit=8').catch(() => ({ items: [], total: 0 })),
  ]);

  if (!caps.enabled) {
    container.innerHTML = `
      <div class="page-head"><div><h1>Análisis inteligente con IA</h1><p>Módulo de extracción asistida.</p></div></div>
      <div class="card-soft"><div class="card-body">
        <div class="alert alert-warn-soft mb-0">
          <div class="fw-bold mb-1"><i class="bi bi-exclamation-triangle me-1"></i>Módulo desactivado</div>
          El análisis inteligente está desactivado en la configuración del servidor (<code>AI_ENABLED=false</code>).
          Un administrador puede habilitarlo sin afectar las funciones existentes.
        </div>
      </div></div>`;
    return;
  }

  const requestedId = params.get('id');
  if (requestedId) {
    try {
      const extraction = await api(`/ai/${requestedId}`);
      renderWorkspace(container, extraction, caps, normatives);
      return;
    } catch (error) {
      toast(error.message, 'danger');
    }
  }

  container.innerHTML = homeView(caps, extractions);
  bindHome(container, caps, normatives);
}

function bindHome(container, caps, normatives) {
  const dropzone = document.getElementById('ai-dropzone');
  const input = document.getElementById('ai-file-input');
  const errorBox = document.getElementById('ai-upload-error');
  const progress = document.getElementById('ai-upload-progress');
  const batchSlot = document.getElementById('ai-batch-slot');
  let pollTimer = null;

  const ocrCheck = document.getElementById('ai-ocr-check');
  if (ocrCheck) {
    ocrCheck.addEventListener('click', async () => {
      const components = document.getElementById('ai-ocr-components');
      const message = document.getElementById('ai-ocr-message');
      ocrCheck.disabled = true;
      components.innerHTML = '<div class="small text-muted"><span class="spinner-border spinner-border-sm me-1"></span>Ejecutando prueba de OCR…</div>';
      try {
        const info = await api('/ai/diagnostics');
        components.innerHTML = ocrDiagnosticsHtml(info);
        if (message) {
          message.textContent = info.message || '';
          message.className = `small mt-1 ${info.available ? 'text-muted' : 'text-warning'}`;
        }
      } catch (error) {
        components.innerHTML = `<div class="small text-danger">${escapeHtml(error.message)}</div>`;
      } finally {
        ocrCheck.disabled = false;
      }
    });
  }

  const bindBatchActions = (batch) => {
    batchSlot?.querySelectorAll('[data-batch-export]').forEach((button) => {
      button.addEventListener('click', async (event) => {
        const format = button.dataset.batchExport;
        setBusy(button, true, 'Generando…');
        try {
          const name = await download(
            `/ai/batches/${batch.batch_id}/${format}`,
            `lote_ia.${format === 'pdf' ? 'pdf' : 'xlsx'}`,
          );
          toast(`Reporte consolidado generado: ${name}`, 'success');
        } catch (error) {
          toast(error.message, 'danger');
        } finally {
          setBusy(button, false);
        }
      });
    });
  };

  const renderBatch = (batch) => {
    if (!batchSlot) return;
    batchSlot.innerHTML = batchPanel(batch);
    bindBatchActions(batch);
  };

  const pollBatch = async (batchId) => {
    try {
      const batch = await api(`/ai/batches/${batchId}`);
      renderBatch(batch);
      if (Number(batch.pending || 0) + Number(batch.processing || 0) > 0) {
        pollTimer = window.setTimeout(() => pollBatch(batchId), 1200);
      } else {
        progress.classList.add('d-none');
        toast(
          `Lote procesado: ${batch.completed} documento(s) listos${batch.failed ? `, ${batch.failed} con error` : ''}.`,
          batch.failed ? 'warning' : 'success',
        );
      }
    } catch (error) {
      toast(error.message, 'danger');
    }
  };

  const upload = async (fileList) => {
    const files = Array.from(fileList || []);
    if (!files.length) return;
    if (pollTimer) window.clearTimeout(pollTimer);
    errorBox.classList.add('d-none');
    document.getElementById('ai-upload-filename').textContent =
      files.length === 1 ? files[0].name : `${files.length} documentos`;
    document.getElementById('ai-upload-stage').textContent = `Cargando ${files.length} documento(s)…`;
    progress.classList.remove('d-none');
    const formData = new FormData();
    files.forEach((file) => formData.append('files', file));
    try {
      const batch = await api('/ai/extract-batch', { method: 'POST', body: formData });
      document.getElementById('ai-upload-stage').textContent = 'Procesando documentos por separado…';
      renderBatch(batch);
      pollBatch(batch.batch_id);
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.classList.remove('d-none');
      progress.classList.add('d-none');
    } finally {
      input.value = '';
    }
  };

  dropzone?.addEventListener('click', () => input?.click());
  dropzone?.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      input?.click();
    }
  });
  input?.addEventListener('change', () => upload(input.files));
  ['dragenter', 'dragover'].forEach((name) => {
    dropzone?.addEventListener(name, (event) => {
      event.preventDefault();
      dropzone.classList.add('dragover');
    });
  });
  ['dragleave', 'drop'].forEach((name) => {
    dropzone?.addEventListener(name, (event) => {
      event.preventDefault();
      dropzone.classList.remove('dragover');
    });
  });
  dropzone?.addEventListener('drop', (event) => upload(event.dataTransfer?.files));

  container.querySelectorAll('[data-delete-extraction]').forEach((button) => {
    button.addEventListener('click', async () => {
      const id = button.dataset.deleteExtraction;
      const confirmed = await confirmAction('Se eliminará esta extracción y su vista previa. Los informes confirmados no se eliminan.', {
        title: 'Eliminar extracción',
        confirmText: 'Eliminar',
      });
      if (!confirmed) return;
      try {
        await api(`/ai/${id}`, { method: 'DELETE' });
        toast('Extracción eliminada.', 'success');
        await renderAiAnalysis(container, new URLSearchParams());
      } catch (error) {
        toast(error.message, 'danger');
      }
    });
  });

  // Mantiene las tarjetas normativas listas para cuando el usuario confirme.
  void normatives;
  void caps;
}

function documentStatusBadge(document) {
  const status = document?.status || 'ok';
  const map = {
    ok: { label: 'Reconocido', cls: 'badge-cumple' },
    parcial: { label: 'Reconocimiento parcial', cls: 'badge-no-evaluable' },
    sin_resultados: { label: 'Sin resultados', cls: 'badge-no-cumple' },
    error: { label: 'Error de lectura', cls: 'badge-no-cumple' },
  };
  const info = map[status] || { label: status, cls: 'badge-neutral' };
  return `<span class="badge-status ${info.cls}">${escapeHtml(info.label)}</span>`;
}

const RETRY_METHODS = [
  { method: 'auto', label: 'Automático', icon: 'bi-arrow-repeat', hint: 'Texto digital, reconstrucción de tablas y OCR si hace falta.' },
  { method: 'texto', label: 'Sólo texto', icon: 'bi-fonts', hint: 'PDF con texto seleccionable; no aplica OCR.' },
  { method: 'ocr', label: 'Forzar OCR', icon: 'bi-eye', hint: 'Documento escaneado o fotografía; requiere Tesseract.' },
  { method: 'visual', label: 'Reconocimiento visual', icon: 'bi-grid-3x3-gap', hint: 'Reconstruye la tabla por coordenadas de palabras.' },
];

function diagnosticsPanel(extraction, caps, confirmed) {
  const document = extraction.document || {};
  const pages = document.diagnostics || [];
  const methods = (document.methods || []).join(', ') || '—';
  const reports = document.reports || [];
  const failure = document.failure_reason ? `
    <div class="alert alert-danger-soft mt-2 mb-0">
      <div class="fw-bold mb-1"><i class="bi bi-exclamation-triangle me-1"></i>Motivo del fallo</div>
      <div class="small">${escapeHtml(document.failure_reason)}</div>
    </div>` : '';
  const retry = confirmed ? '' : `
    <div class="mt-3">
      <div class="fw-bold small mb-2">Reintentar con otro método</div>
      <div class="d-flex flex-wrap gap-2">
        ${RETRY_METHODS.map((option) => {
          const needsOcr = option.method === 'ocr' && !caps?.ocr_available;
          return `<button class="btn btn-sm btn-outline-secondary" type="button"
            data-ai-retry="${option.method}" title="${escapeHtml(option.hint)}"
            ${needsOcr ? 'data-ocr-unavailable="1"' : ''}>
            <i class="bi ${option.icon} me-1"></i>${escapeHtml(option.label)}
          </button>`;
        }).join('')}
      </div>
      ${caps?.ocr_available ? '' : `<div class="form-text">${escapeHtml(caps?.ocr?.message || 'El OCR no está disponible en este servidor: los botones «Forzar OCR» e imágenes escaneadas fallarán hasta instalar Tesseract.')}</div>`}
    </div>`;
  return `
    <div class="card-soft mb-3">
      <div class="card-header d-flex flex-wrap justify-content-between align-items-start gap-2">
        <div>
          <h2 class="section-title">Diagnóstico del documento</h2>
          <p class="section-sub mb-0">Qué se procesó, con qué método y por qué no se reconocieron resultados.</p>
        </div>
        ${documentStatusBadge(document)}
      </div>
      <div class="card-body">
        <div class="meta-grid ai-meta-grid mb-2">
          <div class="meta-item"><div class="k">Páginas procesadas</div><div class="v">${formatNumber(document.pages_processed || 0)} / ${formatNumber(document.pages || 0)}</div></div>
          <div class="meta-item"><div class="k">Métodos</div><div class="v">${escapeHtml(methods)}</div></div>
          <div class="meta-item"><div class="k">Caracteres</div><div class="v">${formatNumber(document.text_chars || 0)}</div></div>
          <div class="meta-item"><div class="k">Parámetros</div><div class="v">${formatNumber(document.parameters_found || 0)}</div></div>
          <div class="meta-item"><div class="k">Tiempo</div><div class="v">${(document.extraction_seconds || 0).toFixed(2)} s</div></div>
          <div class="meta-item"><div class="k">Informes</div><div class="v">${formatNumber(reports.length)}</div></div>
        </div>
        ${failure}
        ${reports.length > 1 ? `<div class="alert alert-soft mt-2 mb-0"><div class="fw-bold mb-1">Informes separados detectados</div><ul class="mb-0 ps-3 small">${reports.map((report) => `<li>${escapeHtml(report.number || report.title || 'Informe')} · páginas ${(report.pages || []).join(', ')}</li>`).join('')}</ul></div>` : ''}
        ${pages.length ? `
          <details class="mt-2">
            <summary class="small fw-bold">Detalle por página (${pages.length})</summary>
            <div class="table-responsive mt-2">
              <table class="table table-sm align-middle mb-0">
                <thead><tr><th>Página</th><th>Método</th><th>Texto</th><th>Tablas</th><th>Resultados</th><th>OCR</th></tr></thead>
                <tbody>
                  ${pages.map((row) => `
                    <tr>
                      <td>${formatNumber(row.page || 0)}</td>
                      <td class="small">${escapeHtml(row.method || '—')}</td>
                      <td>${formatNumber(row.text_chars || 0)}</td>
                      <td>${formatNumber(row.tables || 0)}</td>
                      <td>${formatNumber(row.items || 0)}</td>
                      <td>${row.ocr ? 'sí' : 'no'}</td>
                    </tr>
                    ${(row.errors || []).length || (row.notes || []).length ? `<tr><td></td><td colspan="5" class="small text-warning">${escapeHtml([...(row.errors || []), ...(row.notes || [])].join(' · '))}</td></tr>` : ''}`).join('')}
                </tbody>
              </table>
            </div>
          </details>` : ''}
        ${retry}
      </div>
    </div>`;
}

function renderWorkspace(container, extraction, caps, normatives, confirmation = null) {
  const confirmed = extraction.status === 'confirmado';
  const metadata = { ...(extraction.metadata || {}) };
  let items = (extraction.items || []).map((item) => ({ ...item }));
  let page = 1;
  let filters = { search: '', sample: '', status: 'all' };
  let selectedNormativeId = '';

  const recommendedCode = extraction.suggestions?.recommended_normative_code;
  const recommended = (normatives || []).find((item) => item.code === recommendedCode);
  selectedNormativeId = recommended?.id || normatives?.[0]?.id || '';

  const controlSamples = extraction.suggestions?.control_samples || extraction.stats?.control_samples || [];
  const environmentalSamples = extraction.suggestions?.environmental_samples || extraction.stats?.environmental_samples || [];
  const notes = extraction.suggestions?.notes || [];

  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Análisis inteligente con IA</h1>
        <p class="mb-1"><i class="bi bi-file-earmark-text me-1"></i>${escapeHtml(extraction.filename)}
          · ${escapeHtml((extraction.document?.layout || 'estructura no determinada'))}
          · ${formatDateTime(extraction.created_at)}
        </p>
        <div class="d-flex flex-wrap gap-2 align-items-center">
          <span class="badge-status ${confirmed ? 'badge-cumple' : extraction.needs_review ? 'badge-no-evaluable' : 'badge-neutral'}">
            ${escapeHtml(extraction.status)}
          </span>
          ${capabilityPills(caps)}
        </div>
      </div>
      <div class="actions">
        <button class="btn btn-outline-primary btn-sm" type="button" id="ai-new"><i class="bi bi-plus-lg me-1"></i>Nuevo documento</button>
        <button class="btn btn-outline-danger btn-sm" type="button" id="ai-export-pdf"><i class="bi bi-filetype-pdf me-1"></i>PDF</button>
        <button class="btn btn-outline-success btn-sm" type="button" id="ai-export-xlsx"><i class="bi bi-file-earmark-excel me-1"></i>Excel</button>
      </div>
    </div>

    <div id="ai-confirmation-box">${confirmation ? confirmationBox(confirmation) : ''}</div>

    <div class="card-soft mb-3">
      <div class="card-body">
        ${summaryMetrics(extraction)}
        <div class="row g-2 align-items-center">
          <div class="col-lg-8">
            ${notes.length ? `<div class="alert alert-warn-soft mb-0"><div class="fw-bold mb-1"><i class="bi bi-info-circle me-1"></i>Observaciones del análisis</div><ul class="mb-0 ps-3">${notes.map((note) => `<li>${escapeHtml(note)}</li>`).join('')}</ul></div>` : ''}
          </div>
          <div class="col-lg-4">
            <div class="meta-grid ai-meta-grid">
              <div class="meta-item"><div class="k">Formato</div><div class="v">${escapeHtml((extraction.document?.file_type || extraction.file_type || '').toUpperCase())}</div></div>
              <div class="meta-item"><div class="k">Páginas</div><div class="v">${formatNumber(extraction.document?.pages || 0)}</div></div>
              <div class="meta-item"><div class="k">Tablas</div><div class="v">${formatNumber(extraction.document?.tables || 0)}</div></div>
              <div class="meta-item"><div class="k">OCR</div><div class="v">${extraction.document?.ocr_used ? escapeHtml(extraction.document?.ocr_engine || 'sí') : 'no'}</div></div>
              <div class="meta-item"><div class="k">Proveedor</div><div class="v">${escapeHtml(extraction.provider || 'determinístico')}</div></div>
              <div class="meta-item"><div class="k">Ambientales</div><div class="v">${formatNumber(environmentalSamples.length)}</div></div>
            </div>
          </div>
        </div>
      </div>
    </div>

    ${diagnosticsPanel(extraction, caps, confirmed)}

    <div class="row g-3">
      <div class="col-xl-4">
        <div class="card-soft mb-3">
          <div class="card-header">
            <h2 class="section-title">1. Datos del informe</h2>
            <p class="section-sub">Corrija los metadatos detectados antes de confirmar.</p>
          </div>
          <div class="card-body">${metadataForm(metadata, confirmed)}</div>
        </div>

        <div class="card-soft">
          <div class="card-header">
            <h2 class="section-title">2. Normativa y confirmación</h2>
            <p class="section-sub">La comparación se ejecuta con el motor determinístico verificado.</p>
          </div>
          <div class="card-body">
            <div class="d-grid gap-2" id="ai-normative-cards">${normativeCards(normatives || [], selectedNormativeId)}</div>

            <div class="mt-3 d-none" id="ai-subcategory-wrap">
              <label class="form-label" for="ai-subcategory">Subcategoría / ECA aplicable *</label>
              <select class="form-select" id="ai-subcategory" ${confirmed ? 'disabled' : ''}></select>
              <div class="form-text">El D.S. 004-2017-MINAM exige seleccionar el tipo de cuerpo de agua.</div>
            </div>

            <div class="mt-3">
              <label class="form-label" for="ai-condition">Condición normativa</label>
              <select class="form-select" id="ai-condition" ${confirmed ? 'disabled' : ''}><option value="">Automática / no aplica</option></select>
            </div>

            <div class="form-check mt-3">
              <input class="form-check-input" type="checkbox" id="ai-run-comparison" ${confirmed ? 'disabled' : ''} checked>
              <label class="form-check-label small" for="ai-run-comparison">Ejecutar comparación normativa al confirmar</label>
            </div>

            <div class="form-check">
              <input class="form-check-input" type="checkbox" id="ai-include-controls" ${confirmed ? 'disabled' : ''}>
              <label class="form-check-label small" for="ai-include-controls">
                Incluir muestras de control/QC
                <span class="list-sub d-block">${controlSamples.length ? `${controlSamples.length} detectada(s): ${escapeHtml(controlSamples.slice(0, 4).join(', '))}${controlSamples.length > 4 ? '…' : ''}` : 'No se detectaron muestras de control.'}</span>
              </label>
            </div>

            <div class="mt-3">
              <label class="form-label" for="ai-notes">Notas del análisis</label>
              <textarea class="form-control" id="ai-notes" rows="2" ${confirmed ? 'disabled' : ''} placeholder="Opcional"></textarea>
            </div>

            <div id="ai-confirm-error" class="alert alert-danger-soft d-none mt-3 mb-0"></div>

            ${confirmed ? `
              <div class="alert alert-soft mt-3 mb-0">
                <div class="fw-bold"><i class="bi bi-check-circle text-success me-1"></i>Extracción confirmada</div>
                <div class="small mt-1">Los informes y análisis creados están disponibles en el historial y en la comparación normativa.</div>
              </div>` : `
              <button class="btn btn-primary w-100 mt-3" type="button" id="ai-confirm">
                <i class="bi bi-check2-circle me-1"></i>Confirmar y comparar
              </button>`}
          </div>
        </div>
      </div>

      <div class="col-xl-8">
        <div class="card-soft">
          <div class="card-header d-flex flex-wrap justify-content-between align-items-start gap-2">
            <div>
              <h2 class="section-title">3. Vista previa editable</h2>
              <p class="section-sub">Los valores originales se conservan. Corrija nombres, valores, unidades o muestras antes de confirmar.</p>
            </div>
            <div class="d-flex gap-2">
              ${confirmed ? '' : '<button class="btn btn-sm btn-outline-secondary" type="button" id="ai-add-row"><i class="bi bi-plus-lg me-1"></i>Agregar fila</button>'}
              ${confirmed ? '' : '<button class="btn btn-sm btn-outline-primary" type="button" id="ai-save"><i class="bi bi-save me-1"></i>Guardar correcciones</button>'}
            </div>
          </div>
          <div class="card-body">
            ${parameterDatalist()}
            <div class="row g-2 mb-3 align-items-end">
              <div class="col-md-5">
                <label class="form-label" for="ai-search">Buscar parámetro</label>
                <input class="form-control form-control-sm" id="ai-search" placeholder="pH, plomo, turbiedad…">
              </div>
              <div class="col-md-4">
                <label class="form-label" for="ai-sample-filter">Muestra</label>
                <select class="form-select form-select-sm" id="ai-sample-filter">
                  <option value="">Todas las muestras</option>
                  ${(extraction.stats?.samples || []).map((sample) => `<option value="${escapeHtml(sample)}">${escapeHtml(sample)}</option>`).join('')}
                </select>
              </div>
              <div class="col-md-3">
                <label class="form-label">Estado</label>
                <select class="form-select form-select-sm" id="ai-status-filter">
                  ${STATUS_FILTERS.map((option) => `<option value="${option.value}">${option.label}</option>`).join('')}
                </select>
              </div>
            </div>
            <div class="filter-pills mb-3" id="ai-status-pills">
              ${STATUS_FILTERS.map((option, index) => `<button class="filter-pill ${index === 0 ? 'active' : ''}" type="button" data-ai-status="${option.value}">${option.label}</button>`).join('')}
            </div>
            <div id="ai-items-container"></div>
          </div>
        </div>
      </div>
    </div>`;

  function readMetadata() {
    const data = { ...metadata };
    container.querySelectorAll('[data-meta]').forEach((field) => {
      data[field.dataset.meta] = String(field.value || '').trim();
    });
    const optional = (value) => (value ? value : null);
    return {
      sample_code: data.sample_code || '',
      report_name: data.report_name || '',
      laboratory: optional(data.laboratory),
      report_number: optional(data.report_number),
      sample_type: optional(data.sample_type),
      sample_origin: optional(data.sample_origin),
      applicant: optional(data.applicant),
      project: optional(data.project),
      sampling_time: optional(data.sampling_time),
      sample_date: optional(data.sample_date),
      received_date: optional(data.received_date),
      analysis_date: optional(data.analysis_date),
      report_date: optional(data.report_date),
      reference_document: optional(data.reference_document),
      responsible: optional(data.responsible),
      matrix: optional(data.matrix),
      notes: optional(data.notes),
    };
  }

  function itemPayload(item) {
    return {
      id: item.id,
      raw_parameter: item.raw_parameter || item.parameter_name || 'Parámetro sin nombre',
      parameter_name: item.parameter_name || null,
      parameter_key: item.parameter_key || null,
      matched: item.matched,
      match_method: item.match_method || null,
      confidence: item.confidence ?? null,
      value_text: item.value_text || null,
      value_numeric: item.value_numeric ?? null,
      raw_value: item.raw_value || null,
      qualifier: item.qualifier || null,
      unit: item.unit || null,
      unit_raw: item.unit_raw || null,
      unit_compatible: item.unit_compatible ?? null,
      unit_detected_from_value: Boolean(item.unit_detected_from_value),
      basis: item.basis || null,
      method: item.method || null,
      page: item.page ?? null,
      location: item.location || null,
      table_index: item.table_index ?? null,
      row_index: item.row_index ?? null,
      column_index: item.column_index ?? null,
      sample_code: item.sample_code || null,
      sample_type: item.sample_type || null,
      parameter_code: item.parameter_code || null,
      section: item.section || null,
      column_header: item.column_header || null,
      column_headers: item.column_headers || {},
      review_required: Boolean(item.review_required),
      issues: item.issues || [],
      notes: item.notes || null,
      detection_limit: item.detection_limit || null,
      alternatives: item.alternatives || [],
    };
  }

  function currentNormative() {
    return (normatives || []).find((item) => Number(item.id) === Number(selectedNormativeId));
  }

  function filteredItems() {
    const search = filters.search.toLowerCase();
    return items
      .map((item, index) => ({ item, index }))
      .filter(({ item }) => {
        if (filters.sample && item.sample_code !== filters.sample) return false;
        if (filters.status === 'review' && !item.review_required) return false;
        if (filters.status === 'recognized' && !item.matched) return false;
        if (filters.status === 'unrecognized' && item.matched) return false;
        if (!search) return true;
        return `${item.parameter_name || ''} ${item.raw_parameter || ''} ${item.value_text || ''} ${item.unit || ''}`
          .toLowerCase().includes(search);
      });
  }

  function renderItems() {
    const box = document.getElementById('ai-items-container');
    if (!box) return;
    const filtered = filteredItems();
    const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
    if (page > totalPages) page = totalPages;
    box.innerHTML = `${itemsTable(items, filtered, page, confirmed)}${pagination(filtered.length, page)}`;
  }

  async function loadConditions() {
    const normative = currentNormative();
    const select = document.getElementById('ai-condition');
    if (!select || !normative) return;
    const subcategoryId = document.getElementById('ai-subcategory')?.value || '';
    const query = subcategoryId ? `?subcategory_id=${encodeURIComponent(subcategoryId)}` : '';
    try {
      const data = await api(`/normatives/${normative.id}/conditions${query}`);
      select.innerHTML = `<option value="">Automática / no aplica</option>${(data.conditions || []).map((condition) => `
        <option value="${escapeHtml(condition)}">${escapeHtml(condition)}</option>`).join('')}`;
    } catch {
      select.innerHTML = '<option value="">Automática / no aplica</option>';
    }
  }

  function applyNormative(normativeId) {
    selectedNormativeId = normativeId;
    const normative = currentNormative();
    container.querySelectorAll('#ai-normative-cards .standard-card').forEach((card) => {
      const radio = card.querySelector('input[name="ai_normative_id"]');
      card.classList.toggle('border-primary', radio.checked);
    });
    const wrap = document.getElementById('ai-subcategory-wrap');
    const select = document.getElementById('ai-subcategory');
    if (isDs004(normative)) {
      wrap.classList.remove('d-none');
      select.innerHTML = `<option value="">Seleccione una subcategoría…</option>${subcategoryOptions(normative)}`;
    } else {
      wrap.classList.add('d-none');
      select.innerHTML = `<option value="">Toda la norma</option>${subcategoryOptions(normative)}`;
    }
    loadConditions();
  }

  renderItems();
  applyNormative(selectedNormativeId);

  // Eventos de la cabecera y acciones generales.
  document.getElementById('ai-new')?.addEventListener('click', () => {
    navigate('analisis-ia');
    window.dispatchEvent(new HashChangeEvent('hashchange'));
  });

  document.getElementById('ai-export-pdf')?.addEventListener('click', async (event) => {
    setBusy(event.currentTarget, true, 'Generando…');
    try {
      const name = await download(`/ai/${extraction.id}/pdf`, 'analisis_ia.pdf');
      toast(`PDF generado: ${name}`, 'success');
    } catch (error) {
      toast(error.message, 'danger');
    } finally {
      setBusy(event.currentTarget, false);
    }
  });

  document.getElementById('ai-export-xlsx')?.addEventListener('click', async (event) => {
    setBusy(event.currentTarget, true, 'Generando…');
    try {
      const name = await download(`/ai/${extraction.id}/xlsx`, 'analisis_ia.xlsx');
      toast(`Excel generado: ${name}`, 'success');
    } catch (error) {
      toast(error.message, 'danger');
    } finally {
      setBusy(event.currentTarget, false);
    }
  });

  container.querySelectorAll('input[name="ai_normative_id"]').forEach((radio) => {
    radio.addEventListener('change', () => applyNormative(radio.value));
  });
  document.getElementById('ai-subcategory')?.addEventListener('change', loadConditions);

  // Edición de la tabla (delegación para sobrevivir a los re-render).
  const itemsBox = document.getElementById('ai-items-container');
  itemsBox?.addEventListener('input', (event) => {
    const target = event.target;
    if (!target.dataset || target.dataset.itemIndex === undefined) return;
    const index = Number(target.dataset.itemIndex);
    const field = target.dataset.field;
    if (!items[index] || !field) return;
    items[index][field] = field === 'review_required' ? Boolean(target.checked) : target.value;
  });
  itemsBox?.addEventListener('change', (event) => {
    const target = event.target;
    if (target.dataset?.field === 'review_required') {
      const index = Number(target.dataset.itemIndex);
      if (items[index]) items[index].review_required = Boolean(target.checked);
      target.closest('tr')?.classList.toggle('row-review', target.checked);
    }
  });
  itemsBox?.addEventListener('click', async (event) => {
    const removeButton = event.target.closest('[data-ai-remove]');
    if (removeButton) {
      const index = Number(removeButton.dataset.aiRemove);
      if (!items[index]) return;
      const label = items[index].parameter_name || items[index].raw_parameter || 'esta fila';
      const ok = await confirmAction(
        `¿Quitar «${label}» de la vista previa? El dato seguirá en el documento original, pero no se incluirá al confirmar.`,
        { title: 'Quitar fila', confirmText: 'Quitar' },
      );
      if (!ok) return;
      items.splice(index, 1);
      renderItems();
      toast('Fila quitada de la vista previa.', 'info');
      return;
    }
    const button = event.target.closest('[data-ai-page]');
    if (!button) return;
    page = Number(button.dataset.aiPage);
    renderItems();
  });

  document.getElementById('ai-add-row')?.addEventListener('click', () => {
    const sample = filters.sample || document.getElementById('ai-sample-filter')?.value || '';
    items.push({
      id: null,
      raw_parameter: 'Parámetro sin nombre',
      parameter_name: '',
      parameter_key: null,
      matched: false,
      match_method: null,
      confidence: 0,
      value_text: '',
      value_numeric: null,
      raw_value: null,
      qualifier: null,
      unit: '',
      unit_raw: null,
      unit_compatible: null,
      unit_detected_from_value: false,
      basis: null,
      method: null,
      page: null,
      location: 'agregado manualmente por el usuario',
      sample_code: sample || null,
      sample_type: 'muestra',
      review_required: true,
      issues: ['Fila agregada manualmente; complete el nombre, el valor y la unidad, y verifique la fuente.'],
      notes: null,
      detection_limit: null,
      alternatives: [],
    });
    filters.status = 'all';
    filters.search = '';
    const search = document.getElementById('ai-search');
    if (search) search.value = '';
    const statusSelect = document.getElementById('ai-status-filter');
    if (statusSelect) statusSelect.value = 'all';
    container.querySelectorAll('[data-ai-status]').forEach((pill) => {
      pill.classList.toggle('active', pill.dataset.aiStatus === 'all');
    });
    const pageSize = PAGE_SIZE;
    page = Math.max(1, Math.ceil(items.length / pageSize));
    renderItems();
    toast('Fila agregada. Complete los datos y guárdela antes de confirmar.', 'info');
  });

  document.getElementById('ai-search')?.addEventListener('input', (event) => {
    filters.search = event.target.value.trim();
    page = 1;
    renderItems();
  });
  document.getElementById('ai-sample-filter')?.addEventListener('change', (event) => {
    filters.sample = event.target.value;
    page = 1;
    renderItems();
  });
  document.getElementById('ai-status-filter')?.addEventListener('change', (event) => {
    filters.status = event.target.value;
    page = 1;
    container.querySelectorAll('[data-ai-status]').forEach((pill) => {
      pill.classList.toggle('active', pill.dataset.aiStatus === filters.status);
    });
    renderItems();
  });
  container.querySelectorAll('[data-ai-status]').forEach((pill) => {
    pill.addEventListener('click', () => {
      filters.status = pill.dataset.aiStatus;
      page = 1;
      container.querySelectorAll('[data-ai-status]').forEach((item) => item.classList.toggle('active', item === pill));
      const select = document.getElementById('ai-status-filter');
      if (select) select.value = filters.status;
      renderItems();
    });
  });

  container.querySelectorAll('[data-ai-retry]').forEach((button) => {
    button.addEventListener('click', async () => {
      const method = button.dataset.aiRetry;
      const option = RETRY_METHODS.find((entry) => entry.method === method) || { label: method };
      const warning = button.dataset.ocrUnavailable
        ? ' El OCR no está disponible en este servidor; si el documento es escaneado, el intento puede no reconocer resultados.'
        : '';
      const ok = await confirmAction(
        `Se volverá a procesar «${extraction.filename}» con el método «${option.label}».${warning} Las correcciones no guardadas se reemplazarán por el nuevo resultado.`,
        { title: 'Reintentar extracción', confirmText: 'Reintentar', danger: false },
      );
      if (!ok) return;
      setBusy(button, true, 'Procesando…');
      try {
        const updated = await api(`/ai/${extraction.id}/retry?method=${encodeURIComponent(method)}`, {
          method: 'POST',
        });
        const count = (updated.items || []).length;
        toast(
          count
            ? `Reconocidos ${count} resultado(s) con «${option.label}».`
            : `El método «${option.label}» no reconoció resultados. Revise el diagnóstico y pruebe otro método.`,
          count ? 'success' : 'warning',
        );
        renderWorkspace(container, updated, caps, normatives);
      } catch (error) {
        toast(error.message, 'danger');
      } finally {
        setBusy(button, false);
      }
    });
  });

  document.getElementById('ai-save')?.addEventListener('click', async (event) => {
    const button = event.currentTarget;
    const errorBox = document.getElementById('ai-confirm-error');
    errorBox.classList.add('d-none');
    setBusy(button, true, 'Guardando…');
    try {
      const updated = await api(`/ai/${extraction.id}`, {
        method: 'PUT',
        body: { metadata: readMetadata(), items: items.map(itemPayload) },
      });
      items = (updated.items || []).map((item) => ({ ...item }));
      renderItems();
      toast('Correcciones guardadas. La vista previa fue revalidada.', 'success');
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.classList.remove('d-none');
    } finally {
      setBusy(button, false);
    }
  });

  document.getElementById('ai-confirm')?.addEventListener('click', async (event) => {
    const button = event.currentTarget;
    const errorBox = document.getElementById('ai-confirm-error');
    errorBox.classList.add('d-none');
    const meta = readMetadata();
    if (!meta.sample_code) {
      errorBox.textContent = 'Ingrese el código de muestra.';
      errorBox.classList.remove('d-none');
      return;
    }
    if (!meta.report_name) {
      errorBox.textContent = 'Ingrese el nombre del informe.';
      errorBox.classList.remove('d-none');
      return;
    }
    const normative = currentNormative();
    const runComparison = document.getElementById('ai-run-comparison')?.checked ?? true;
    const subcategoryId = document.getElementById('ai-subcategory')?.value || '';
    if (runComparison && normative && isDs004(normative) && !subcategoryId) {
      errorBox.textContent = 'Para el D.S. 004-2017-MINAM debe seleccionar una subcategoría (A1, A2, A3, B1, B2, C1-C4, D1, D2 o E1-E3).';
      errorBox.classList.remove('d-none');
      return;
    }
    const reviewCount = items.filter((item) => item.review_required).length;
    const unmatchedCount = items.filter((item) => !item.matched).length;
    if (reviewCount || unmatchedCount) {
      const parts = [];
      if (reviewCount) parts.push(`${reviewCount} fila(s) marcadas para revisión humana`);
      if (unmatchedCount) parts.push(`${unmatchedCount} fila(s) sin parámetro reconocido`);
      const ok = await confirmAction(
        `La extracción tiene ${parts.join(' y ')}. Los valores se conservarán tal como fueron extraídos y las filas dudosas no se completarán. ¿Desea confirmar y continuar con la comparación?`,
        { title: 'Datos que requieren validación', confirmText: 'Continuar', danger: false },
      );
      if (!ok) return;
    }
    setBusy(button, true, 'Confirmando…');
    try {
      const result = await api(`/ai/${extraction.id}/confirm`, {
        method: 'POST',
        body: {
          metadata: meta,
          items: items.map(itemPayload),
          normative_id: runComparison && normative ? Number(normative.id) : null,
          subcategory_id: runComparison && subcategoryId ? Number(subcategoryId) : null,
          condition: document.getElementById('ai-condition')?.value || null,
          context: {},
          notes: document.getElementById('ai-notes')?.value.trim() || null,
          run_comparison: Boolean(runComparison && normative),
          include_control_samples: Boolean(document.getElementById('ai-include-controls')?.checked),
        },
      });
      toast('Extracción confirmada y comparación ejecutada.', 'success');
      renderWorkspace(container, result.extraction, caps, normatives, result);
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.classList.remove('d-none');
    } finally {
      setBusy(button, false);
    }
  });
}
