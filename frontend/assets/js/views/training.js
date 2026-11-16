import { api, download } from '../api.js';
import { state } from '../state.js';
import {
  confirmAction,
  emptyState,
  escapeHtml,
  formatDateTime,
  loading,
  navigate,
  setBusy,
  toast,
} from '../ui.js';

const STATUS_LABELS = {
  pendiente: 'Pendiente de revisión',
  validado: 'Validado',
};

const STRUCTURE_OPTIONS = [
  'ancha',
  'larga',
  'texto',
  'ocr',
  'taxonomia',
  'desconocida',
];

function statusBadge(status, active) {
  const cls = status === 'validado' ? 'badge-cumple' : 'badge-no-evaluable';
  const label = STATUS_LABELS[status] || status;
  return `<span class="badge-status ${cls}">${escapeHtml(label)}</span>${active ? '' : ' <span class="badge-status badge-neutral">inactivo</span>'}`;
}

function fileIcon(fileType) {
  const value = String(fileType || '').toLowerCase();
  if (value === 'pdf') return 'bi-filetype-pdf';
  if (value === 'xlsx' || value === 'csv') return 'bi-file-earmark-spreadsheet';
  if (value === 'imagen') return 'bi-file-earmark-image';
  return 'bi-file-earmark-text';
}

function statsCards(stats) {
  const cards = [
    { label: 'Ejemplos', value: stats.total, icon: 'bi-collection', cls: 'text-primary' },
    { label: 'Pendientes', value: stats.pending, icon: 'bi-hourglass-split', cls: 'text-warning' },
    { label: 'Validados', value: stats.validated, icon: 'bi-check2-circle', cls: 'text-success' },
    { label: 'Inactivos', value: stats.inactive, icon: 'bi-pause-circle', cls: 'text-secondary' },
  ];
  return `<div class="training-stats">${cards.map((card) => `
    <div class="training-stat">
      <span class="training-stat-icon ${card.cls}"><i class="bi ${card.icon}"></i></span>
      <div><div class="training-stat-value">${escapeHtml(card.value ?? 0)}</div><div class="training-stat-label">${escapeHtml(card.label)}</div></div>
    </div>`).join('')}</div>`;
}

function rulesPanel(rules) {
  const aliases = Object.entries(rules.parameter_aliases || {});
  const units = Object.entries(rules.unit_aliases || {});
  const headers = Object.entries(rules.headers || {});
  const conflicts = rules.conflicts || [];
  return `
    <div class="card-soft mb-3">
      <div class="card-header">
        <h2 class="section-title">Reglas aprendidas activas</h2>
        <p class="section-sub">Sólo se aplican ejemplos validados y activos. Las reglas contradictorias se descartan.</p>
      </div>
      <div class="card-body">
        <div class="row g-3">
          <div class="col-lg-4">
            <div class="training-rule-block">
              <div class="k">Alias de parámetros <span class="badge text-bg-light">${aliases.length}</span></div>
              ${aliases.length ? `<ul class="list-unstyled mb-0 small">${aliases.slice(0, 8).map(([from, to]) => `<li><code>${escapeHtml(from)}</code> → ${escapeHtml(to)}</li>`).join('')}</ul>` : '<div class="text-muted small">Aún no hay alias aprendidos.</div>'}
            </div>
          </div>
          <div class="col-lg-4">
            <div class="training-rule-block">
              <div class="k">Alias de unidades <span class="badge text-bg-light">${units.length}</span></div>
              ${units.length ? `<ul class="list-unstyled mb-0 small">${units.slice(0, 8).map(([from, to]) => `<li><code>${escapeHtml(from)}</code> → ${escapeHtml(to)}</li>`).join('')}</ul>` : '<div class="text-muted small">Aún no hay unidades aprendidas.</div>'}
            </div>
          </div>
          <div class="col-lg-4">
            <div class="training-rule-block">
              <div class="k">Encabezados y columnas <span class="badge text-bg-light">${headers.length}</span></div>
              ${headers.length ? `<ul class="list-unstyled mb-0 small">${headers.map(([role, values]) => `<li><strong>${escapeHtml(role)}</strong>: ${escapeHtml((values || []).join(', '))}</li>`).join('')}</ul>` : '<div class="text-muted small">Aún no hay encabezados aprendidos.</div>'}
            </div>
          </div>
        </div>
        ${conflicts.length ? `<div class="alert alert-warn-soft mt-3 mb-0"><div class="fw-bold"><i class="bi bi-exclamation-triangle me-1"></i>Reglas descartadas por conflicto</div><ul class="mb-0 ps-3 small">${conflicts.slice(0, 12).map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul></div>` : ''}
      </div>
    </div>`;
}

function listTable(payload) {
  const items = payload.items || [];
  if (!items.length) {
    return emptyState(
      'bi-mortarboard',
      'Sin ejemplos de entrenamiento',
      'Cargue informes reales para revisar la extracción de la IA y guardar ejemplos validados.',
    );
  }
  return `
    <div class="table-responsive">
      <table class="table table-aqua align-middle">
        <thead>
          <tr>
            <th>Archivo</th>
            <th>Laboratorio</th>
            <th>Tipo</th>
            <th>Estructura</th>
            <th class="text-end">Resultados</th>
            <th>Estado</th>
            <th>Actualizado</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          ${items.map((item) => `
            <tr>
              <td>
                <div class="d-flex align-items-center gap-2">
                  <i class="bi ${fileIcon(item.file_type)} fs-5 text-primary"></i>
                  <div>
                    <div class="fw-semibold">${escapeHtml(item.original_filename)}</div>
                    <div class="list-sub">${escapeHtml(String(item.file_type || '').toUpperCase())}</div>
                  </div>
                </div>
              </td>
              <td>${escapeHtml(item.laboratory || '—')}</td>
              <td>${escapeHtml(item.report_type || '—')}</td>
              <td><span class="badge text-bg-light">${escapeHtml(item.structure || '—')}</span></td>
              <td class="text-end">${escapeHtml(item.corrected_item_count)} / ${escapeHtml(item.item_count)}</td>
              <td>${statusBadge(item.status, item.is_active)}</td>
              <td class="small text-muted">${formatDateTime(item.updated_at)}</td>
              <td class="text-end">
                <button class="btn btn-sm btn-outline-primary" type="button" data-open="${item.id}">
                  <i class="bi bi-pencil-square me-1"></i>Revisar
                </button>
              </td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>
    <div class="d-flex justify-content-between align-items-center mt-3 small text-muted">
      <span>${escapeHtml(payload.total)} ejemplo(s) en total</span>
      <span>Mostrando ${escapeHtml(items.length)}</span>
    </div>`;
}

function uploadCard(caps) {
  const formats = (caps.supported_formats || []).map((ext) => ext.replace('.', '').toUpperCase()).join(', ');
  return `
    <div class="card-soft mb-3" id="training-upload-card">
      <div class="card-header d-flex justify-content-between align-items-start gap-2">
        <div>
          <h2 class="section-title">Cargar ejemplos reales</h2>
          <p class="section-sub">PDF, Excel, CSV o imágenes. El archivo original se conserva con un identificador único.</p>
        </div>
        <span class="badge text-bg-light">Máx. ${escapeHtml(caps.max_upload_mb || 20)} MB</span>
      </div>
      <div class="card-body">
        <form id="training-upload-form" class="row g-3" novalidate>
          <div class="col-12">
            <label class="form-label" for="training-files">Archivos *</label>
            <input class="form-control" id="training-files" type="file" multiple accept="${escapeHtml((caps.supported_formats || []).join(','))}" required>
            <div class="form-text">${escapeHtml(formats || 'Formatos admitidos')}</div>
          </div>
          <div class="col-md-4">
            <label class="form-label" for="training-laboratory">Laboratorio</label>
            <input class="form-control" id="training-laboratory" placeholder="Laboratorio de ensayo">
          </div>
          <div class="col-md-4">
            <label class="form-label" for="training-report-type">Tipo de informe</label>
            <input class="form-control" id="training-report-type" placeholder="Informe de ensayo, control…">
          </div>
          <div class="col-md-4">
            <label class="form-label" for="training-structure">Estructura</label>
            <select class="form-select" id="training-structure">
              <option value="">Detectar automáticamente</option>
              ${STRUCTURE_OPTIONS.map((option) => `<option value="${option}">${option}</option>`).join('')}
            </select>
          </div>
          <div class="col-12">
            <label class="form-label" for="training-notes">Notas</label>
            <textarea class="form-control" id="training-notes" rows="2" placeholder="Observaciones para el revisor (opcional)"></textarea>
          </div>
          <div class="col-12 d-flex justify-content-end">
            <button class="btn btn-primary" type="submit" id="training-upload-submit">
              <i class="bi bi-cloud-arrow-up me-1"></i>Cargar y analizar
            </button>
          </div>
        </form>
        <div id="training-upload-result" class="mt-3"></div>
      </div>
    </div>`;
}

function metaField(label, key, value, type = 'text', options = {}) {
  const disabled = options.disabled ? 'disabled' : '';
  if (type === 'date') {
    const dateValue = value ? String(value).slice(0, 10) : '';
    return `<div class="col-md-6"><label class="form-label">${escapeHtml(label)}</label><input class="form-control" type="date" data-tmeta="${key}" value="${escapeHtml(dateValue)}" ${disabled}></div>`;
  }
  return `<div class="col-md-6"><label class="form-label">${escapeHtml(label)}</label><input class="form-control" data-tmeta="${key}" value="${escapeHtml(value || '')}" ${disabled}></div>`;
}

function metadataForm(metadata, disabled) {
  const dis = disabled ? 'disabled' : '';
  return `
    <div class="row g-2">
      ${metaField('Código de muestra', 'sample_code', metadata.sample_code, 'text', { disabled })}
      ${metaField('Nombre del informe', 'report_name', metadata.report_name, 'text', { disabled })}
      ${metaField('Laboratorio', 'laboratory', metadata.laboratory, 'text', { disabled })}
      ${metaField('Número de informe', 'report_number', metadata.report_number, 'text', { disabled })}
      ${metaField('Tipo de muestra', 'sample_type', metadata.sample_type, 'text', { disabled })}
      ${metaField('Procedencia', 'sample_origin', metadata.sample_origin, 'text', { disabled })}
      ${metaField('Matriz', 'matrix', metadata.matrix, 'text', { disabled })}
      ${metaField('Fecha de muestreo', 'sample_date', metadata.sample_date, 'date', { disabled })}
      ${metaField('Fecha de recepción', 'received_date', metadata.received_date, 'date', { disabled })}
      ${metaField('Fecha del informe', 'report_date', metadata.report_date, 'date', { disabled })}
      <div class="col-12">
        <label class="form-label">Notas</label>
        <textarea class="form-control" rows="2" data-tmeta="notes" ${dis}>${escapeHtml(metadata.notes || '')}</textarea>
      </div>
    </div>`;
}

function itemRow(item, index) {
  const id = escapeHtml(item.id || `manual-${index}`);
  return `
    <tr data-item-id="${id}">
      <td><input class="form-control form-control-sm" data-field="raw_parameter" value="${escapeHtml(item.raw_parameter || '')}" placeholder="Texto original"></td>
      <td><input class="form-control form-control-sm" data-field="parameter_name" value="${escapeHtml(item.parameter_name || '')}" placeholder="Parámetro reconocido"></td>
      <td><input class="form-control form-control-sm" data-field="parameter_code" value="${escapeHtml(item.parameter_code || '')}" placeholder="Código"></td>
      <td><input class="form-control form-control-sm" data-field="value_text" value="${escapeHtml(item.value_text || '')}"></td>
      <td><input class="form-control form-control-sm" data-field="unit" value="${escapeHtml(item.unit || '')}" placeholder="Unidad"></td>
      <td><input class="form-control form-control-sm" data-field="detection_limit" value="${escapeHtml(item.detection_limit || '')}" placeholder="LD"></td>
      <td><input class="form-control form-control-sm" data-field="method" value="${escapeHtml(item.method || '')}" placeholder="Método"></td>
      <td><input class="form-control form-control-sm" data-field="section" value="${escapeHtml(item.section || '')}" placeholder="Sección"></td>
      <td><input class="form-control form-control-sm" data-field="sample_code" value="${escapeHtml(item.sample_code || '')}"></td>
      <td class="text-end">
        <button class="btn btn-sm btn-outline-danger" type="button" data-remove-row="${id}" aria-label="Eliminar fila"><i class="bi bi-trash"></i></button>
      </td>
    </tr>`;
}

function itemsTable(items, disabled) {
  if (disabled) {
    return `<div class="table-responsive"><table class="table table-aqua align-middle">
      <thead><tr><th>Texto original</th><th>Parámetro</th><th>Código</th><th>Resultado</th><th>Unidad</th><th>LD</th><th>Método</th><th>Sección</th><th>Muestra</th></tr></thead>
      <tbody>${items.map((item) => `<tr>
        <td class="small">${escapeHtml(item.raw_parameter || '—')}</td>
        <td class="fw-semibold">${escapeHtml(item.parameter_name || '—')}</td>
        <td class="small">${escapeHtml(item.parameter_code || '—')}</td>
        <td>${escapeHtml(item.value_text || '—')}</td>
        <td>${escapeHtml(item.unit || '—')}</td>
        <td class="small">${escapeHtml(item.detection_limit || '—')}</td>
        <td class="small">${escapeHtml(item.method || '—')}</td>
        <td class="small">${escapeHtml(item.section || '—')}</td>
        <td class="small">${escapeHtml(item.sample_code || '—')}</td>
      </tr>`).join('')}</tbody>
    </table></div>`;
  }
  return `<div class="table-responsive">
    <table class="table table-aqua table-training align-middle" id="training-items">
      <thead><tr><th>Texto original</th><th>Parámetro</th><th>Código</th><th>Resultado</th><th>Unidad</th><th>LD</th><th>Método</th><th>Sección</th><th>Muestra</th><th></th></tr></thead>
      <tbody>${items.map((item, index) => itemRow(item, index)).join('')}</tbody>
    </table>
  </div>
  <button class="btn btn-sm btn-outline-secondary" type="button" id="training-add-row"><i class="bi bi-plus-lg me-1"></i>Agregar resultado</button>`;
}

function originalColumn(example) {
  const original = example.original || {};
  const metadata = original.metadata || {};
  const items = original.items || [];
  const stats = original.stats || {};
  return `
    <div class="card-soft training-column">
      <div class="card-header">
        <h2 class="section-title"><i class="bi bi-stars text-primary me-1"></i>Extracción original de la IA</h2>
        <p class="section-sub">Versión inmutable. No se sobrescribe al corregir.</p>
      </div>
      <div class="card-body">
        <div class="training-meta-readonly">
          <div><span class="k">Laboratorio</span><span class="v">${escapeHtml(metadata.laboratory || '—')}</span></div>
          <div><span class="k">Informe</span><span class="v">${escapeHtml(metadata.report_number || '—')}</span></div>
          <div><span class="k">Muestra</span><span class="v">${escapeHtml(metadata.sample_code || '—')}</span></div>
          <div><span class="k">Tipo</span><span class="v">${escapeHtml(metadata.sample_type || '—')}</span></div>
          <div><span class="k">Procedencia</span><span class="v">${escapeHtml(metadata.sample_origin || '—')}</span></div>
          <div><span class="k">Matriz</span><span class="v">${escapeHtml(metadata.matrix || '—')}</span></div>
          <div><span class="k">Fechas</span><span class="v">${escapeHtml([metadata.sample_date, metadata.received_date, metadata.report_date].filter(Boolean).join(' · ') || '—')}</span></div>
          <div><span class="k">Resultados</span><span class="v">${escapeHtml(items.length)} · ${escapeHtml(stats.recognized || 0)} reconocidos</span></div>
        </div>
        ${itemsTable(items, true)}
      </div>
    </div>`;
}

function correctedColumn(example) {
  const corrected = example.corrected || {};
  const metadata = corrected.metadata || {};
  const items = corrected.items || [];
  const disabled = false;
  return `
    <div class="card-soft training-column">
      <div class="card-header">
        <h2 class="section-title"><i class="bi bi-pencil-square text-success me-1"></i>Versión corregida y validada</h2>
        <p class="section-sub">Corrija nombres, valores, unidades, métodos, fechas y metadatos. Agregue o elimine resultados.</p>
      </div>
      <div class="card-body">
        <div class="row g-2 mb-3">
          <div class="col-md-4">
            <label class="form-label">Tipo de informe</label>
            <input class="form-control" id="training-report-type-edit" value="${escapeHtml(example.report_type || '')}">
          </div>
          <div class="col-md-4">
            <label class="form-label">Estructura</label>
            <input class="form-control" id="training-structure-edit" value="${escapeHtml(example.structure || '')}">
          </div>
          <div class="col-md-4">
            <label class="form-label">Notas del ejemplo</label>
            <input class="form-control" id="training-notes-edit" value="${escapeHtml(example.notes || '')}">
          </div>
        </div>
        ${metadataForm(metadata, disabled)}
        <hr class="my-3">
        ${itemsTable(items, disabled)}
      </div>
    </div>`;
}

function detailActions(example) {
  const validated = example.status === 'validado';
  return `
    <div class="actions flex-wrap">
      <a class="btn btn-outline-secondary btn-sm" href="#/entrenamiento-ia"><i class="bi bi-arrow-left me-1"></i>Volver</a>
      <button class="btn btn-outline-secondary btn-sm" type="button" id="training-download"><i class="bi bi-download me-1"></i>Archivo original</button>
      <button class="btn btn-outline-primary btn-sm" type="button" id="training-save"><i class="bi bi-save me-1"></i>Guardar correcciones</button>
      ${validated
        ? '<button class="btn btn-outline-warning btn-sm" type="button" id="training-revalidate"><i class="bi bi-arrow-repeat me-1"></i>Recalcular aprendizaje</button>'
        : '<button class="btn btn-success btn-sm" type="button" id="training-validate"><i class="bi bi-check2-circle me-1"></i>Guardar como ejemplo validado</button>'}
      <button class="btn btn-outline-secondary btn-sm" type="button" id="training-toggle-active">
        <i class="bi ${example.is_active ? 'bi-pause-circle' : 'bi-play-circle'} me-1"></i>${example.is_active ? 'Desactivar' : 'Activar'}
      </button>
      <button class="btn btn-outline-secondary btn-sm" type="button" id="training-reanalyze"><i class="bi bi-stars me-1"></i>Reanalizar</button>
      <button class="btn btn-outline-danger btn-sm" type="button" id="training-delete"><i class="bi bi-trash me-1"></i>Eliminar</button>
    </div>`;
}

async function renderDetail(container, exampleId) {
  loading(container, 'Cargando ejemplo…');
  const example = await api(`/training/${encodeURIComponent(exampleId)}`);
  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Entrenamiento y mejora de IA</h1>
        <p class="mb-1"><i class="bi bi-file-earmark-text me-1"></i>${escapeHtml(example.original_filename)}
          · ${escapeHtml(String(example.file_type || '').toUpperCase())}
          · ${formatDateTime(example.created_at)}
        </p>
        <div class="d-flex flex-wrap gap-2 align-items-center">
          ${statusBadge(example.status, example.is_active)}
          <span class="badge text-bg-light">${escapeHtml(example.laboratory || 'Laboratorio sin clasificar')}</span>
          <span class="badge text-bg-light">${escapeHtml(example.structure || 'estructura desconocida')}</span>
        </div>
      </div>
      ${detailActions(example)}
    </div>
    <div id="training-detail-error" class="alert alert-danger-soft d-none"></div>
    <div class="row g-3">
      <div class="col-xxl-6">${originalColumn(example)}</div>
      <div class="col-xxl-6">${correctedColumn(example)}</div>
    </div>
    <div class="card-soft mt-3">
      <div class="card-header"><h2 class="section-title">Perfil aprendido de este ejemplo</h2></div>
      <div class="card-body">
        <div class="d-flex flex-wrap gap-2 mb-2">
          ${Object.entries(example.profile_summary || {}).map(([key, value]) => `<span class="badge text-bg-light">${escapeHtml(key)}: ${escapeHtml(value)}</span>`).join('') || '<span class="text-muted small">Sin reglas derivadas todavía.</span>'}
        </div>
        <div class="small text-muted">El aprendizaje se aplica a informes similares; no memoriza valores ni modifica los límites normativos.</div>
      </div>
    </div>`;

  const errorBox = container.querySelector('#training-detail-error');
  const showError = (message) => {
    errorBox.textContent = message;
    errorBox.classList.remove('d-none');
    errorBox.scrollIntoView({ behavior: 'smooth', block: 'center' });
  };

  function readCorrected() {
    const metadata = { ...(example.corrected?.metadata || {}) };
    container.querySelectorAll('[data-tmeta]').forEach((field) => {
      metadata[field.dataset.tmeta] = String(field.value || '').trim();
    });
    const items = [];
    container.querySelectorAll('tr[data-item-id]').forEach((row) => {
      const item = { id: row.dataset.itemId };
      row.querySelectorAll('[data-field]').forEach((field) => {
        item[field.dataset.field] = String(field.value || '').trim();
      });
      if (!item.raw_parameter) item.raw_parameter = item.parameter_name || 'Parámetro sin nombre';
      items.push(item);
    });
    return {
      metadata,
      items,
      laboratory: metadata.laboratory || null,
      report_type: container.querySelector('#training-report-type-edit')?.value.trim() || null,
      structure: container.querySelector('#training-structure-edit')?.value.trim() || null,
      notes: container.querySelector('#training-notes-edit')?.value.trim() || null,
    };
  }

  async function save(button, label = 'Guardando…') {
    setBusy(button, true, label);
    try {
      const payload = readCorrected();
      const updated = await api(`/training/${example.id}`, { method: 'PUT', body: payload });
      toast('Correcciones guardadas.', 'success');
      return updated;
    } finally {
      setBusy(button, false);
    }
  }

  container.querySelector('#training-save')?.addEventListener('click', async (event) => {
    try {
      await save(event.currentTarget);
      await renderDetail(container, example.id);
    } catch (error) {
      showError(error.message);
    }
  });

  container.querySelector('#training-validate')?.addEventListener('click', async (event) => {
    const button = event.currentTarget;
    try {
      await save(button, 'Guardando…');
      setBusy(button, true, 'Validando…');
      await api(`/training/${example.id}/validate`, { method: 'POST' });
      toast('Ejemplo validado. El aprendizaje se aplicará a informes similares.', 'success');
      await renderDetail(container, example.id);
    } catch (error) {
      setBusy(button, false);
      showError(error.message);
    }
  });

  container.querySelector('#training-revalidate')?.addEventListener('click', async (event) => {
    const button = event.currentTarget;
    try {
      await save(button, 'Guardando…');
      setBusy(button, true, 'Recalculando…');
      await api(`/training/${example.id}/validate`, { method: 'POST' });
      toast('Aprendizaje recalculado con la versión corregida.', 'success');
      await renderDetail(container, example.id);
    } catch (error) {
      setBusy(button, false);
      showError(error.message);
    }
  });

  container.querySelector('#training-toggle-active')?.addEventListener('click', async (event) => {
    const button = event.currentTarget;
    const action = example.is_active ? 'deactivate' : 'activate';
    setBusy(button, true);
    try {
      await api(`/training/${example.id}/${action}`, { method: 'POST' });
      toast(example.is_active ? 'Ejemplo desactivado.' : 'Ejemplo activado.', 'success');
      await renderDetail(container, example.id);
    } catch (error) {
      setBusy(button, false);
      showError(error.message);
    }
  });

  container.querySelector('#training-download')?.addEventListener('click', async () => {
    try {
      await download(`/training/${example.id}/file`, example.original_filename);
    } catch (error) {
      showError(error.message);
    }
  });

  container.querySelector('#training-reanalyze')?.addEventListener('click', async (event) => {
    const ok = await confirmAction(
      'Se volverá a extraer el archivo original. La extracción anterior se archivará en el historial del ejemplo y la versión corregida se conservará.',
      { title: 'Reanalizar documento', confirmText: 'Reanalizar', danger: false },
    );
    if (!ok) return;
    const button = event.currentTarget;
    setBusy(button, true, 'Reanalizando…');
    try {
      await api(`/training/${example.id}/reanalyze`, { method: 'POST' });
      toast('Documento reanalizado; la versión anterior quedó archivada.', 'success');
      await renderDetail(container, example.id);
    } catch (error) {
      setBusy(button, false);
      showError(error.message);
    }
  });

  container.querySelector('#training-delete')?.addEventListener('click', async () => {
    const ok = await confirmAction(
      'Se eliminará el ejemplo y su archivo original. Esta acción no se puede deshacer.',
      { title: 'Eliminar ejemplo', confirmText: 'Eliminar' },
    );
    if (!ok) return;
    try {
      await api(`/training/${example.id}`, { method: 'DELETE' });
      toast('Ejemplo eliminado.', 'success');
      navigate('entrenamiento-ia');
    } catch (error) {
      showError(error.message);
    }
  });

  container.querySelector('#training-add-row')?.addEventListener('click', () => {
    const body = container.querySelector('#training-items tbody');
    if (!body) return;
    const id = `manual-${Date.now()}`;
    body.insertAdjacentHTML('beforeend', itemRow({ id, raw_parameter: '', value_text: '', unit: '' }, 0));
  });

  container.querySelectorAll('[data-remove-row]').forEach((button) => {
    button.addEventListener('click', () => {
      button.closest('tr')?.remove();
    });
  });
}

export async function renderTraining(container, params = new URLSearchParams()) {
  if (!state.user || state.user.role !== 'admin') {
    container.innerHTML = `
      <div class="card-soft"><div class="card-body">
        <div class="empty-state">
          <div class="icon"><i class="bi bi-shield-lock"></i></div>
          <h3>Acceso restringido</h3>
          <p>El módulo de entrenamiento y mejora de IA sólo está disponible para administradores.</p>
          <a class="btn btn-primary btn-sm mt-3" href="#/dashboard"><i class="bi bi-house-door me-1"></i>Volver al inicio</a>
        </div>
      </div></div>`;
    return;
  }

  const exampleId = params.get('id');
  if (exampleId) {
    await renderDetail(container, exampleId);
    return;
  }

  loading(container, 'Cargando entrenamiento…');
  const [caps, stats, rules, listing] = await Promise.all([
    api('/training/capabilities'),
    api('/training/stats'),
    api('/training/rules'),
    api('/training?limit=100'),
  ]);

  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Entrenamiento y mejora de IA</h1>
        <p class="mb-1">Cargue informes reales, valide la extracción y enseñe patrones reutilizables al motor.</p>
        <div class="d-flex flex-wrap gap-2 align-items-center">
          <span class="badge-status badge-neutral">Sólo administradores</span>
          <span class="badge text-bg-light">${escapeHtml(caps.validated_examples)} ejemplo(s) validado(s)</span>
        </div>
      </div>
      <div class="actions">
        <button class="btn btn-outline-success btn-sm" type="button" id="training-export"><i class="bi bi-file-earmark-arrow-down me-1"></i>Exportar conjunto</button>
      </div>
    </div>

    ${statsCards(stats)}
    ${uploadCard(caps)}
    ${rulesPanel(rules)}

    <div class="card-soft">
      <div class="card-header d-flex flex-wrap justify-content-between align-items-start gap-2">
        <div>
          <h2 class="section-title">Biblioteca de ejemplos</h2>
          <p class="section-sub">Los ejemplos validados y activos alimentan las reglas de reconocimiento.</p>
        </div>
        <div class="d-flex gap-2 flex-wrap">
          <input class="form-control form-control-sm" id="training-search" placeholder="Buscar archivo o laboratorio…" style="min-width:220px">
          <select class="form-select form-select-sm" id="training-status-filter" style="min-width:170px">
            <option value="">Todos los estados</option>
            <option value="pendiente">Pendientes</option>
            <option value="validado">Validados</option>
          </select>
          <select class="form-select form-select-sm" id="training-active-filter" style="min-width:150px">
            <option value="">Activos e inactivos</option>
            <option value="true">Sólo activos</option>
            <option value="false">Sólo inactivos</option>
          </select>
        </div>
      </div>
      <div class="card-body" id="training-list">${listTable(listing)}</div>
    </div>`;

  const listContainer = container.querySelector('#training-list');
  let currentListing = listing;

  function bindList() {
    listContainer.querySelectorAll('[data-open]').forEach((button) => {
      button.addEventListener('click', () => navigate('entrenamiento-ia', { id: button.dataset.open }));
    });
  }
  bindList();

  async function refreshList() {
    const search = container.querySelector('#training-search')?.value.trim() || '';
    const status = container.querySelector('#training-status-filter')?.value || '';
    const active = container.querySelector('#training-active-filter')?.value || '';
    const query = new URLSearchParams({ limit: '100' });
    if (search) query.set('search', search);
    if (status) query.set('status', status);
    if (active) query.set('active', active);
    listContainer.innerHTML = '<div class="text-center text-muted small py-3">Buscando…</div>';
    try {
      currentListing = await api(`/training?${query.toString()}`);
      listContainer.innerHTML = listTable(currentListing);
      bindList();
    } catch (error) {
      listContainer.innerHTML = `<div class="alert alert-danger-soft mb-0">${escapeHtml(error.message)}</div>`;
    }
  }

  let searchTimer = null;
  container.querySelector('#training-search')?.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(refreshList, 300);
  });
  container.querySelector('#training-status-filter')?.addEventListener('change', refreshList);
  container.querySelector('#training-active-filter')?.addEventListener('change', refreshList);

  container.querySelector('#training-export')?.addEventListener('click', async () => {
    try {
      await download('/training/export', 'aquanorm-entrenamiento.json');
    } catch (error) {
      toast(error.message, 'danger');
    }
  });

  const uploadForm = container.querySelector('#training-upload-form');
  uploadForm?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = container.querySelector('#training-upload-submit');
    const files = container.querySelector('#training-files')?.files;
    const resultBox = container.querySelector('#training-upload-result');
    if (!files || !files.length) {
      toast('Seleccione al menos un archivo.', 'warning');
      return;
    }
    const formData = new FormData();
    Array.from(files).forEach((file) => formData.append('files', file));
    const laboratory = container.querySelector('#training-laboratory')?.value.trim();
    const reportType = container.querySelector('#training-report-type')?.value.trim();
    const structure = container.querySelector('#training-structure')?.value;
    const notes = container.querySelector('#training-notes')?.value.trim();
    if (laboratory) formData.append('laboratory', laboratory);
    if (reportType) formData.append('report_type', reportType);
    if (structure) formData.append('structure', structure);
    if (notes) formData.append('notes', notes);

    setBusy(button, true, 'Analizando…');
    try {
      const batch = await api('/training/upload', { method: 'POST', body: formData });
      const errors = batch.errors || [];
      resultBox.innerHTML = `
        <div class="alert ${errors.length ? 'alert-warn-soft' : 'alert-soft'} mb-0">
          <div class="fw-bold">${batch.total} ejemplo(s) cargado(s).</div>
          ${errors.length ? `<ul class="mb-0 ps-3 small mt-1">${errors.map((error) => `<li>${escapeHtml(error)}</li>`).join('')}</ul>` : '<div class="small mt-1">Abra cada ejemplo para revisar y validar la extracción.</div>'}
        </div>`;
      if (batch.total) toast(`${batch.total} ejemplo(s) cargado(s) para revisión.`, 'success');
      await renderTraining(container, new URLSearchParams());
    } catch (error) {
      resultBox.innerHTML = `<div class="alert alert-danger-soft mb-0">${escapeHtml(error.message)}</div>`;
    } finally {
      setBusy(button, false);
    }
  });
}
