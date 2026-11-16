import { api } from '../api.js';
import { state } from '../state.js';
import {
  escapeHtml,
  formatNumber,
  navigate,
  setBusy,
  showModal,
  toast,
} from '../ui.js';

const BASIS_OPTIONS = [
  { value: '', label: 'Sin base' },
  { value: 'ion', label: 'Como ion' },
  { value: 'n', label: 'Como N' },
  { value: 'nh3', label: 'Como NH3' },
  { value: 'no3', label: 'Como NO3' },
  { value: 'no2', label: 'Como NO2' },
  { value: 'p', label: 'Como P' },
];

function parameterDatalist() {
  const names = (state.parameters || [])
    .map((parameter) => parameter.canonical_name)
    .filter(Boolean)
    .slice(0, 800);
  return `<datalist id="parameter-options">${names.map((name) => `<option value="${escapeHtml(name)}"></option>`).join('')}</datalist>`;
}

function basisOptions(selected) {
  return BASIS_OPTIONS.map((option) => `
    <option value="${option.value}" ${option.value === (selected || '') ? 'selected' : ''}>${option.label}</option>`).join('');
}

function resultRow(result = {}, index = 0) {
  const review = Boolean(result.review_required);
  return `
    <tr class="${review ? 'row-review' : ''}" data-index="${index}">
      <td>
        <input class="form-control form-control-sm table-input" data-field="raw_parameter" value="${escapeHtml(result.raw_parameter || '')}" placeholder="Nombre en el informe">
      </td>
      <td>
        <input class="form-control form-control-sm table-input" data-field="parameter_name" list="parameter-options" value="${escapeHtml(result.parameter_name || '')}" placeholder="Parámetro normalizado">
      </td>
      <td>
        <input class="form-control form-control-sm table-input-sm" data-field="value_text" value="${escapeHtml(result.value_text ?? '')}" placeholder="Valor">
      </td>
      <td>
        <input class="form-control form-control-sm table-input-sm" data-field="unit" value="${escapeHtml(result.unit || '')}" placeholder="Unidad">
      </td>
      <td>
        <select class="form-select form-select-sm table-input-sm" data-field="basis">${basisOptions(result.basis)}</select>
      </td>
      <td>
        <input class="form-control form-control-sm table-input" data-field="method" value="${escapeHtml(result.method || '')}" placeholder="Método">
      </td>
      <td class="text-center">
        <input class="form-check-input" type="checkbox" data-field="review_required" ${review ? 'checked' : ''} title="Marcar para revisión">
      </td>
      <td class="text-center">
        <button class="btn btn-sm btn-link text-danger p-0" type="button" data-remove-row title="Quitar fila"><i class="bi bi-trash"></i></button>
      </td>
    </tr>`;
}

function resultsTable(results = []) {
  const rows = results.length ? results : [{}];
  return `
    <div class="table-responsive scroll-x">
      <table class="table table-aqua align-middle" id="results-table">
        <thead>
          <tr>
            <th style="min-width:160px;">Parámetro en el informe</th>
            <th style="min-width:170px;">Parámetro normalizado</th>
            <th style="min-width:100px;">Valor</th>
            <th style="min-width:90px;">Unidad</th>
            <th style="min-width:100px;">Base</th>
            <th style="min-width:140px;">Método</th>
            <th class="text-center" title="Requiere revisión">Rev.</th>
            <th></th>
          </tr>
        </thead>
        <tbody>${rows.map((result, index) => resultRow(result, index)).join('')}</tbody>
      </table>
    </div>`;
}

function collectResults(tableSelector = '#results-table') {
  const table = document.querySelector(tableSelector);
  if (!table) return [];
  return Array.from(table.querySelectorAll('tbody tr'))
    .map((row) => {
      const get = (field) => row.querySelector(`[data-field="${field}"]`);
      const raw = get('raw_parameter')?.value.trim() || '';
      if (!raw) return null;
      const valueText = get('value_text')?.value.trim() || null;
      return {
        raw_parameter: raw,
        parameter_name: get('parameter_name')?.value.trim() || null,
        value_text: valueText,
        unit: get('unit')?.value.trim() || null,
        basis: get('basis')?.value || null,
        method: get('method')?.value.trim() || null,
        review_required: Boolean(get('review_required')?.checked),
      };
    })
    .filter(Boolean);
}

function bindResultsTable(tableSelector = '#results-table') {
  const table = document.querySelector(tableSelector);
  if (!table) return;
  table.addEventListener('click', (event) => {
    const button = event.target.closest('[data-remove-row]');
    if (!button) return;
    const rows = table.querySelectorAll('tbody tr');
    if (rows.length === 1) {
      rows[0].querySelectorAll('input').forEach((input) => {
        if (input.type === 'checkbox') input.checked = false;
        else input.value = '';
      });
      return;
    }
    button.closest('tr').remove();
  });
  table.addEventListener('change', (event) => {
    if (event.target.matches('[data-field="review_required"]')) {
      event.target.closest('tr').classList.toggle('row-review', event.target.checked);
    }
  });
}

function metadataFields(data = {}) {
  return `
    <div class="row g-3">
      <div class="col-md-4">
        <label class="form-label">Código de muestra *</label>
        <input class="form-control" name="sample_code" required value="${escapeHtml(data.sample_code || '')}" placeholder="Ej. AG-2026-001">
      </div>
      <div class="col-md-4">
        <label class="form-label">Nombre del informe *</label>
        <input class="form-control" name="report_name" required value="${escapeHtml(data.report_name || '')}" placeholder="Ej. Agua de red – sede central">
      </div>
      <div class="col-md-4">
        <label class="form-label">Laboratorio</label>
        <input class="form-control" name="laboratory" value="${escapeHtml(data.laboratory || '')}" placeholder="Nombre del laboratorio">
      </div>
      <div class="col-md-3">
        <label class="form-label">Fecha de muestreo</label>
        <input class="form-control" type="date" name="sample_date" value="${escapeHtml(String(data.sample_date || '').slice(0, 10))}">
      </div>
      <div class="col-md-3">
        <label class="form-label">Fecha de recepción</label>
        <input class="form-control" type="date" name="received_date" value="${escapeHtml(String(data.received_date || '').slice(0, 10))}">
      </div>
      <div class="col-md-6">
        <label class="form-label">Notas</label>
        <input class="form-control" name="notes" value="${escapeHtml(data.notes || '')}" placeholder="Observaciones del informe">
      </div>
    </div>`;
}

function readMetadata(form) {
  const data = Object.fromEntries(new FormData(form).entries());
  return {
    sample_code: (data.sample_code || '').trim(),
    report_name: (data.report_name || '').trim(),
    laboratory: (data.laboratory || '').trim() || null,
    sample_date: data.sample_date || null,
    received_date: data.received_date || null,
    notes: (data.notes || '').trim() || null,
  };
}

function showSavedReport(report) {
  const box = document.getElementById('upload-saved');
  if (!box) return;
  box.innerHTML = `
    <div class="alert alert-soft d-flex flex-column flex-md-row justify-content-between align-items-md-center gap-3 mb-0">
      <div class="d-flex gap-3 align-items-start">
        <i class="bi bi-check-circle-fill text-success fs-4"></i>
        <div>
          <div class="fw-bold">Informe guardado correctamente.</div>
          <div class="small">${escapeHtml(report.sample_code)} · ${report.results_count} resultados registrados.</div>
        </div>
      </div>
      <div class="actions">
        <button class="btn btn-sm btn-outline-primary" type="button" id="upload-again"><i class="bi bi-plus-lg me-1"></i>Otro informe</button>
        <a class="btn btn-sm btn-primary" href="#/nuevo-analisis?report_id=${report.id}"><i class="bi bi-columns-gap me-1"></i>Comparar ahora</a>
      </div>
    </div>`;
  box.classList.remove('d-none');
  document.getElementById('upload-again')?.addEventListener('click', () => {
    navigate('cargar-informe');
    window.dispatchEvent(new HashChangeEvent('hashchange'));
  });
}

async function saveReport(payload, button) {
  setBusy(button, true, 'Guardando…');
  try {
    const report = await api('/reports', { method: 'POST', body: payload });
    state.reports = [];
    toast('Informe registrado correctamente.', 'success');
    showSavedReport(report);
    document.getElementById('upload-workspace')?.classList.add('d-none');
    return report;
  } catch (error) {
    toast(error.message, 'danger');
    return null;
  } finally {
    setBusy(button, false);
  }
}

function filePane() {
  return `
    <div class="card-soft">
      <div class="card-body">
        <div class="row g-4">
          <div class="col-lg-7">
            <div class="dropzone" id="dropzone" role="button" tabindex="0">
              <div class="dz-icon"><i class="bi bi-cloud-arrow-up"></i></div>
              <h3>Arrastre su informe aquí o haga clic para seleccionar</h3>
              <p>Formatos admitidos: PDF, XLSX, XLSM y CSV · Tamaño máximo 20 MB</p>
              <input type="file" id="file-input" class="d-none" accept=".pdf,.xlsx,.xlsm,.csv">
            </div>
            <div id="upload-error" class="alert alert-danger-soft d-none mt-3 mb-0"></div>
            <div id="upload-progress" class="mt-3 d-none">
              <div class="d-flex justify-content-between small text-muted mb-1"><span>Procesando archivo…</span><span id="upload-filename"></span></div>
              <div class="progress" style="height:7px;"><div class="progress-bar progress-bar-striped progress-bar-animated" style="width:100%"></div></div>
            </div>
          </div>
          <div class="col-lg-5">
            <div class="alert alert-soft mb-3">
              <div class="fw-bold mb-1"><i class="bi bi-info-circle me-1"></i>Extracción asistida</div>
              AQUA NORM intenta reconocer encabezados, unidades y valores. Los datos ambiguos se marcan
              automáticamente para revisión: nunca se inventan resultados ni unidades.
            </div>
            <ul class="list-clean small text-muted">
              <li><i class="bi bi-check2 text-success me-2"></i>Detecta metadatos de muestra y laboratorio.</li>
              <li><i class="bi bi-check2 text-success me-2"></i>Normaliza nombres y unidades contra el catálogo.</li>
              <li><i class="bi bi-check2 text-success me-2"></i>Conserva el nombre original de cada parámetro.</li>
              <li><i class="bi bi-check2 text-success me-2"></i>Permite corregir todo antes de guardar.</li>
            </ul>
          </div>
        </div>
        <div id="upload-workspace" class="d-none mt-4"></div>
        <div id="upload-saved" class="mt-4 d-none"></div>
      </div>
    </div>`;
}

function manualPane() {
  return `
    <div class="card-soft">
      <div class="card-body">
        <form id="manual-form" novalidate>
          <div class="mb-4">
            <h2 class="section-title mb-3">Datos del informe</h2>
            ${metadataFields()}
          </div>
          <div class="d-flex justify-content-between align-items-center mb-2">
            <div>
              <h2 class="section-title">Resultados</h2>
              <p class="section-sub">Ingrese el valor tal como aparece en el informe. Use &lt;, ≤, &gt; o ≥ cuando corresponda.</p>
            </div>
            <button class="btn btn-sm btn-outline-primary" type="button" id="add-manual-row"><i class="bi bi-plus-lg me-1"></i>Agregar fila</button>
          </div>
          ${parameterDatalist()}
          <div id="manual-results">${resultsTable([{}, {}, {}])}</div>
          <div id="manual-error" class="alert alert-danger-soft d-none mt-3 mb-0"></div>
          <div class="sticky-actions d-flex justify-content-end gap-2 mt-3">
            <a class="btn btn-light" href="#/dashboard">Cancelar</a>
            <button class="btn btn-primary" type="submit" id="manual-save"><i class="bi bi-save me-1"></i>Guardar informe</button>
          </div>
        </form>
      </div>
    </div>`;
}

export async function renderUpload(container) {
  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Cargar informe de laboratorio</h1>
        <p>Importe un archivo o registre los resultados manualmente. Todo queda sujeto a revisión antes de comparar.</p>
      </div>
      <div class="actions">
        <a class="btn btn-outline-primary btn-sm" href="#/historial"><i class="bi bi-clock-history me-1"></i>Historial</a>
      </div>
    </div>

    <ul class="nav nav-tabs tabs-aqua mb-3" role="tablist">
      <li class="nav-item" role="presentation">
        <button class="nav-link active" id="tab-file" data-bs-toggle="tab" data-bs-target="#pane-file" type="button" role="tab">
          <i class="bi bi-file-earmark-arrow-up me-1"></i>Archivo PDF / Excel / CSV
        </button>
      </li>
      <li class="nav-item" role="presentation">
        <button class="nav-link" id="tab-manual" data-bs-toggle="tab" data-bs-target="#pane-manual" type="button" role="tab">
          <i class="bi bi-pencil-square me-1"></i>Ingreso manual
        </button>
      </li>
    </ul>

    <div class="tab-content">
      <div class="tab-pane fade show active" id="pane-file" role="tabpanel">${filePane()}</div>
      <div class="tab-pane fade" id="pane-manual" role="tabpanel">${manualPane()}</div>
    </div>`;

  bindFilePane();
  bindManualPane();
}

function bindFilePane() {
  const dropzone = document.getElementById('dropzone');
  const input = document.getElementById('file-input');
  const errorBox = document.getElementById('upload-error');

  const handleFile = async (file) => {
    if (!file) return;
    errorBox.classList.add('d-none');
    const progress = document.getElementById('upload-progress');
    document.getElementById('upload-filename').textContent = file.name;
    progress.classList.remove('d-none');
    const formData = new FormData();
    formData.append('file', file);
    try {
      const parsed = await api('/reports/upload', { method: 'POST', body: formData });
      renderParsedPreview(parsed);
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.classList.remove('d-none');
    } finally {
      progress.classList.add('d-none');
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
  input?.addEventListener('change', () => handleFile(input.files?.[0]));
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
  dropzone?.addEventListener('drop', (event) => {
    const file = event.dataTransfer?.files?.[0];
    handleFile(file);
  });
}

function renderParsedPreview(parsed) {
  const workspace = document.getElementById('upload-workspace');
  if (!workspace) return;
  const warnings = parsed.warnings || [];
  workspace.innerHTML = `
    <div class="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-3">
      <div>
        <h2 class="section-title">Revisión de la extracción</h2>
        <p class="section-sub">${escapeHtml(parsed.filename)} · ${escapeHtml(parsed.file_type.toUpperCase())} · ${parsed.results.length} resultados detectados</p>
      </div>
      <span class="badge-status ${parsed.needs_review ? 'badge-no-evaluable' : 'badge-cumple'}">
        <i class="bi ${parsed.needs_review ? 'bi-exclamation-triangle-fill' : 'bi-check-circle-fill'}"></i>
        ${parsed.needs_review ? 'Requiere revisión' : 'Extracción limpia'}
      </span>
    </div>
    ${warnings.length ? `
      <div class="alert alert-warn-soft">
        <div class="fw-bold mb-1"><i class="bi bi-exclamation-triangle me-1"></i>Advertencias de extracción</div>
        <ul class="mb-0 ps-3">${warnings.map((warning) => `<li>${escapeHtml(warning)}</li>`).join('')}</ul>
      </div>` : ''}
    <form id="upload-form" novalidate>
      ${metadataFields({
        sample_code: parsed.sample_code,
        report_name: parsed.report_name,
        laboratory: parsed.laboratory,
        sample_date: parsed.sample_date,
      })}
      <div class="d-flex justify-content-between align-items-center mt-4 mb-2">
        <div>
          <h3 class="section-title">Resultados detectados</h3>
          <p class="section-sub">Corrija cualquier valor, unidad o nombre antes de guardar. Las filas resaltadas requieren revisión.</p>
        </div>
        <button class="btn btn-sm btn-outline-primary" type="button" id="add-parsed-row"><i class="bi bi-plus-lg me-1"></i>Agregar fila</button>
      </div>
      ${parameterDatalist()}
      ${resultsTable(parsed.results)}
      <div id="upload-form-error" class="alert alert-danger-soft d-none mt-3 mb-0"></div>
      <div class="sticky-actions d-flex justify-content-end gap-2 mt-3">
        <button class="btn btn-light" type="button" id="cancel-upload">Descartar</button>
        <button class="btn btn-primary" type="submit" id="save-upload"><i class="bi bi-save me-1"></i>Guardar informe</button>
      </div>
    </form>`;
  workspace.classList.remove('d-none');
  bindResultsTable('#results-table');

  document.getElementById('add-parsed-row')?.addEventListener('click', () => {
    const tbody = document.querySelector('#results-table tbody');
    if (!tbody) return;
    tbody.insertAdjacentHTML('beforeend', resultRow({}, tbody.children.length));
  });
  document.getElementById('cancel-upload')?.addEventListener('click', () => {
    workspace.classList.add('d-none');
    workspace.innerHTML = '';
  });

  const form = document.getElementById('upload-form');
  form?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const errorBox = document.getElementById('upload-form-error');
    errorBox.classList.add('d-none');
    const metadata = readMetadata(form);
    const results = collectResults('#results-table');
    if (!metadata.sample_code || !metadata.report_name) {
      errorBox.textContent = 'Complete el código de muestra y el nombre del informe.';
      errorBox.classList.remove('d-none');
      return;
    }
    if (!results.length) {
      errorBox.textContent = 'Debe existir al menos un resultado con nombre de parámetro.';
      errorBox.classList.remove('d-none');
      return;
    }
    await saveReport({
      ...metadata,
      source_filename: parsed.filename,
      file_token: parsed.file_token,
      file_type: parsed.file_type,
      results,
    }, document.getElementById('save-upload'));
  });
  workspace.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function bindManualPane() {
  bindResultsTable('#manual-results table');
  document.getElementById('add-manual-row')?.addEventListener('click', () => {
    const tbody = document.querySelector('#manual-results tbody');
    if (!tbody) return;
    tbody.insertAdjacentHTML('beforeend', resultRow({}, tbody.children.length));
  });

  const form = document.getElementById('manual-form');
  form?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const errorBox = document.getElementById('manual-error');
    errorBox.classList.add('d-none');
    const metadata = readMetadata(form);
    const results = collectResults('#manual-results table');
    if (!metadata.sample_code || !metadata.report_name) {
      errorBox.textContent = 'Complete el código de muestra y el nombre del informe.';
      errorBox.classList.remove('d-none');
      return;
    }
    if (!results.length) {
      errorBox.textContent = 'Ingrese al menos un resultado.';
      errorBox.classList.remove('d-none');
      return;
    }
    await saveReport({
      ...metadata,
      source_filename: null,
      file_type: 'manual',
      results,
    }, document.getElementById('manual-save')).then((report) => {
      if (!report) return;
      const modal = showModal({
        title: 'Informe guardado',
        size: 'modal-md',
        body: `
          <div class="d-flex gap-3 align-items-start">
            <i class="bi bi-check-circle-fill text-success fs-3"></i>
            <div>
              <div class="fw-bold">${escapeHtml(report.sample_code)}</div>
              <div class="small text-muted">${formatNumber(report.results_count)} resultados registrados correctamente.</div>
            </div>
          </div>`,
        footer: `
          <button class="btn btn-light" type="button" data-bs-dismiss="modal">Seguir aquí</button>
          <a class="btn btn-primary" href="#/nuevo-analisis?report_id=${report.id}" data-bs-dismiss="modal">
            <i class="bi bi-columns-gap me-1"></i>Comparar ahora
          </a>`,
      });
      modal.element.addEventListener('hidden.bs.modal', () => {
        if (window.location.hash.startsWith('#/cargar-informe')) {
          navigate('cargar-informe');
          window.dispatchEvent(new HashChangeEvent('hashchange'));
        }
      });
    });
  });
}
