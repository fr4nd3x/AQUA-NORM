import { api, download } from '../api.js';
import { state } from '../state.js';
import {
  confirmAction,
  debounce,
  emptyState,
  escapeHtml,
  formatDate,
  formatDateTime,
  formatNumber,
  navigate,
  setBusy,
  showModal,
  statusBadge,
  toast,
} from '../ui.js';

const PAGE_SIZE = 20;
let reportOffset = 0;
let reportSearch = '';
let reportTotal = 0;
let analysisOffset = 0;
let analysisSearch = '';
let analysisTotal = 0;

function pagination(total, limit, offset, kind) {
  const page = Math.floor(offset / limit) + 1;
  const pages = Math.max(1, Math.ceil(total / limit));
  if (pages <= 1) return '';
  return `
    <div class="d-flex justify-content-between align-items-center mt-3">
      <span class="small text-muted">Página ${page} de ${pages} · ${formatNumber(total)} registros</span>
      <div class="btn-group btn-group-sm">
        <button class="btn btn-outline-secondary" type="button" data-page="${kind}" data-offset="${Math.max(0, offset - limit)}" ${offset === 0 ? 'disabled' : ''}>
          <i class="bi bi-chevron-left"></i>
        </button>
        <button class="btn btn-outline-secondary" type="button" data-page="${kind}" data-offset="${offset + limit}" ${offset + limit >= total ? 'disabled' : ''}>
          <i class="bi bi-chevron-right"></i>
        </button>
      </div>
    </div>`;
}

function reportsTable(items) {
  if (!items.length) {
    return emptyState('bi-file-earmark-text', 'Sin informes registrados', 'Cargue un informe PDF, Excel, CSV o registre resultados manualmente.');
  }
  return `
    <div class="table-responsive scroll-x">
      <table class="table table-aqua align-middle">
        <thead>
          <tr>
            <th>Muestra</th>
            <th>Laboratorio</th>
            <th>Fecha</th>
            <th class="text-center">Resultados</th>
            <th class="text-center">Análisis</th>
            <th>Estado</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          ${items.map((report) => `
            <tr>
              <td>
                <div class="fw-bold">${escapeHtml(report.sample_code)}</div>
                <div class="list-sub">${escapeHtml(report.report_name)}</div>
              </td>
              <td class="small">${escapeHtml(report.laboratory || '—')}</td>
              <td class="small">${formatDate(report.sample_date || report.created_at)}</td>
              <td class="text-center">${formatNumber(report.results_count)}</td>
              <td class="text-center">${formatNumber(report.analyses_count)}</td>
              <td><span class="badge-status badge-neutral">${escapeHtml(report.status || '—')}</span></td>
              <td class="text-end text-nowrap">
                <button class="btn btn-sm btn-outline-primary" type="button" data-view-report="${report.id}"><i class="bi bi-eye"></i></button>
                <a class="btn btn-sm btn-outline-secondary" href="#/nuevo-analisis?report_id=${report.id}" title="Comparar"><i class="bi bi-columns-gap"></i></a>
                <button class="btn btn-sm btn-outline-success" type="button" data-export-report="${report.id}" title="Exportar Excel"><i class="bi bi-file-earmark-excel"></i></button>
                <button class="btn btn-sm btn-outline-danger" type="button" data-delete-report="${report.id}" title="Eliminar"><i class="bi bi-trash"></i></button>
              </td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

function analysesTable(items) {
  if (!items.length) {
    return emptyState('bi-columns-gap', 'Sin análisis registrados', 'Ejecute una comparación desde un informe para verla aquí.');
  }
  return `
    <div class="table-responsive scroll-x">
      <table class="table table-aqua align-middle">
        <thead>
          <tr>
            <th>Muestra</th>
            <th>Normativa</th>
            <th>Estado</th>
            <th class="text-end">Cumplimiento</th>
            <th>Fecha</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          ${items.map((analysis) => `
            <tr>
              <td>
                <div class="fw-bold">${escapeHtml(analysis.report?.sample_code || '—')}</div>
                <div class="list-sub">${escapeHtml(analysis.report?.report_name || '')}</div>
              </td>
              <td>
                <div class="fw-semibold">${escapeHtml(analysis.normative_label || '—')}</div>
                <div class="list-sub">${escapeHtml(analysis.subcategory_label || 'Toda la norma')}</div>
              </td>
              <td>${statusBadge(analysis.status)}</td>
              <td class="text-end fw-bold">${formatNumber(analysis.compliance_percentage, 1)}%</td>
              <td class="small text-muted">${formatDateTime(analysis.created_at)}</td>
              <td class="text-end text-nowrap">
                <a class="btn btn-sm btn-outline-primary" href="#/comparacion?id=${analysis.id}" title="Ver comparación"><i class="bi bi-eye"></i></a>
                <button class="btn btn-sm btn-outline-danger" type="button" data-export-analysis-pdf="${analysis.id}" title="PDF"><i class="bi bi-filetype-pdf"></i></button>
                <button class="btn btn-sm btn-outline-success" type="button" data-export-analysis-xlsx="${analysis.id}" title="Excel"><i class="bi bi-file-earmark-excel"></i></button>
                <button class="btn btn-sm btn-outline-danger" type="button" data-delete-analysis="${analysis.id}" title="Eliminar"><i class="bi bi-trash"></i></button>
              </td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

async function loadReports() {
  const box = document.getElementById('reports-table');
  if (!box) return;
  box.innerHTML = `<div class="text-center py-4 text-muted"><div class="spinner-border text-primary mb-2"></div><div class="small">Cargando informes…</div></div>`;
  const query = new URLSearchParams({ limit: PAGE_SIZE, offset: reportOffset });
  if (reportSearch) query.set('search', reportSearch);
  try {
    const data = await api(`/reports?${query.toString()}`);
    reportTotal = data.total || 0;
    box.innerHTML = reportsTable(data.items || []) + pagination(reportTotal, PAGE_SIZE, reportOffset, 'reports');
    state.reports = data.items || [];
    bindReportActions();
    bindPagination();
  } catch (error) {
    box.innerHTML = `<div class="alert alert-danger-soft mb-0">${escapeHtml(error.message)}</div>`;
  }
}

async function loadAnalyses() {
  const box = document.getElementById('analyses-table');
  if (!box) return;
  box.innerHTML = `<div class="text-center py-4 text-muted"><div class="spinner-border text-primary mb-2"></div><div class="small">Cargando análisis…</div></div>`;
  const query = new URLSearchParams({ limit: PAGE_SIZE, offset: analysisOffset });
  if (analysisSearch) query.set('search', analysisSearch);
  try {
    const data = await api(`/analyses?${query.toString()}`);
    analysisTotal = data.total || 0;
    box.innerHTML = analysesTable(data.items || []) + pagination(analysisTotal, PAGE_SIZE, analysisOffset, 'analyses');
    bindAnalysisActions();
    bindPagination();
  } catch (error) {
    box.innerHTML = `<div class="alert alert-danger-soft mb-0">${escapeHtml(error.message)}</div>`;
  }
}

function bindPagination() {
  document.querySelectorAll('[data-page]').forEach((button) => {
    button.onclick = () => {
      const offset = Number(button.dataset.offset);
      if (button.dataset.page === 'reports') {
        reportOffset = offset;
        loadReports();
      } else {
        analysisOffset = offset;
        loadAnalyses();
      }
    };
  });
}

function bindReportActions() {
  document.querySelectorAll('[data-view-report]').forEach((button) => {
    button.onclick = () => openReportDetail(Number(button.dataset.viewReport));
  });
  document.querySelectorAll('[data-export-report]').forEach((button) => {
    button.onclick = async () => {
      try {
        const name = await download(`/exports/reports/${button.dataset.exportReport}/xlsx`, 'informe.xlsx');
        toast(`Excel generado: ${name}`, 'success');
      } catch (error) {
        toast(error.message, 'danger');
      }
    };
  });
  document.querySelectorAll('[data-delete-report]').forEach((button) => {
    button.onclick = () => deleteReport(Number(button.dataset.deleteReport));
  });
}

function bindAnalysisActions() {
  document.querySelectorAll('[data-export-analysis-pdf]').forEach((button) => {
    button.onclick = async () => {
      try {
        const name = await download(`/exports/analyses/${button.dataset.exportAnalysisPdf}/pdf`, 'analisis.pdf');
        toast(`PDF generado: ${name}`, 'success');
      } catch (error) {
        toast(error.message, 'danger');
      }
    };
  });
  document.querySelectorAll('[data-export-analysis-xlsx]').forEach((button) => {
    button.onclick = async () => {
      try {
        const name = await download(`/exports/analyses/${button.dataset.exportAnalysisXlsx}/xlsx`, 'analisis.xlsx');
        toast(`Excel generado: ${name}`, 'success');
      } catch (error) {
        toast(error.message, 'danger');
      }
    };
  });
  document.querySelectorAll('[data-delete-analysis]').forEach((button) => {
    button.onclick = () => deleteAnalysis(Number(button.dataset.deleteAnalysis));
  });
}

async function openReportDetail(reportId) {
  try {
    const report = await api(`/reports/${reportId}`);
    const modal = showModal({
      title: `Informe · ${report.sample_code}`,
      size: 'modal-xl',
      body: `
        <div class="meta-grid mb-3">
          <div class="meta-item"><div class="k">Nombre</div><div class="v">${escapeHtml(report.report_name)}</div></div>
          <div class="meta-item"><div class="k">Laboratorio</div><div class="v">${escapeHtml(report.laboratory || '—')}</div></div>
          <div class="meta-item"><div class="k">Fecha de muestra</div><div class="v">${formatDate(report.sample_date || report.created_at)}</div></div>
          <div class="meta-item"><div class="k">Recepción</div><div class="v">${formatDate(report.received_date)}</div></div>
          <div class="meta-item"><div class="k">Archivo</div><div class="v text-truncate">${escapeHtml(report.source_file ? report.source_file.split(/[\\/]/).pop() : 'Manual')}</div></div>
          <div class="meta-item"><div class="k">Tipo</div><div class="v">${escapeHtml(report.file_type)}</div></div>
        </div>
        ${report.notes ? `<div class="alert alert-soft"><i class="bi bi-info-circle me-1"></i>${escapeHtml(report.notes)}</div>` : ''}
        <div class="table-responsive scroll-x">
          <table class="table table-aqua align-middle">
            <thead>
              <tr>
                <th>Parámetro en el informe</th>
                <th>Normalizado</th>
                <th>Valor</th>
                <th>Unidad</th>
                <th>Base</th>
                <th>Método</th>
                <th>Revisión</th>
              </tr>
            </thead>
            <tbody>
              ${report.results.map((result) => `
                <tr class="${result.review_required ? 'row-review' : ''}">
                  <td class="small">${escapeHtml(result.raw_parameter)}</td>
                  <td class="fw-semibold">${escapeHtml(result.parameter_name)}</td>
                  <td>${escapeHtml(result.value_text ?? '—')}</td>
                  <td class="small">${escapeHtml(result.unit || '—')}</td>
                  <td class="small">${escapeHtml(result.basis || '—')}</td>
                  <td class="small">${escapeHtml(result.method || '—')}</td>
                  <td>${result.review_required
                    ? '<span class="review-flag" title="Requiere revisión"><i class="bi bi-exclamation-triangle-fill"></i></span>'
                    : '<i class="bi bi-check-circle-fill text-success"></i>'}</td>
                </tr>`).join('')}
            </tbody>
          </table>
        </div>`,
      footer: `
        <button class="btn btn-light" type="button" data-bs-dismiss="modal">Cerrar</button>
        <button class="btn btn-outline-secondary" type="button" id="detail-edit"><i class="bi bi-pencil me-1"></i>Editar datos</button>
        <button class="btn btn-outline-success" type="button" id="detail-export"><i class="bi bi-file-earmark-excel me-1"></i>Excel</button>
        <a class="btn btn-primary" href="#/nuevo-analisis?report_id=${report.id}" data-bs-dismiss="modal"><i class="bi bi-columns-gap me-1"></i>Comparar</a>`,
    });
    modal.element.querySelector('#detail-export')?.addEventListener('click', async () => {
      try {
        const name = await download(`/exports/reports/${report.id}/xlsx`, 'informe.xlsx');
        toast(`Excel generado: ${name}`, 'success');
      } catch (error) {
        toast(error.message, 'danger');
      }
    });
    modal.element.querySelector('#detail-edit')?.addEventListener('click', () => {
      modal.close();
      openReportEdit(report);
    });
  } catch (error) {
    toast(error.message, 'danger');
  }
}

function openReportEdit(report) {
  const modal = showModal({
    title: `Editar informe · ${report.sample_code}`,
    size: 'modal-lg',
    body: `
      <form id="report-edit-form" novalidate>
        <div class="row g-3">
          <div class="col-md-4">
            <label class="form-label">Código de muestra *</label>
            <input class="form-control" name="sample_code" required value="${escapeHtml(report.sample_code)}">
          </div>
          <div class="col-md-8">
            <label class="form-label">Nombre del informe *</label>
            <input class="form-control" name="report_name" required value="${escapeHtml(report.report_name)}">
          </div>
          <div class="col-md-6">
            <label class="form-label">Laboratorio</label>
            <input class="form-control" name="laboratory" value="${escapeHtml(report.laboratory || '')}">
          </div>
          <div class="col-md-3">
            <label class="form-label">Fecha de muestreo</label>
            <input class="form-control" type="date" name="sample_date" value="${escapeHtml(String(report.sample_date || '').slice(0, 10))}">
          </div>
          <div class="col-md-3">
            <label class="form-label">Fecha de recepción</label>
            <input class="form-control" type="date" name="received_date" value="${escapeHtml(String(report.received_date || '').slice(0, 10))}">
          </div>
          <div class="col-12">
            <label class="form-label">Notas</label>
            <textarea class="form-control" name="notes" rows="2">${escapeHtml(report.notes || '')}</textarea>
          </div>
        </div>
        <div class="alert alert-warn-soft mt-3 mb-0">
          <i class="bi bi-info-circle me-1"></i>Esta edición modifica solo los datos generales. Para corregir resultados,
          cargue nuevamente el informe.
        </div>
        <div id="report-edit-error" class="alert alert-danger-soft d-none mt-3 mb-0"></div>
        <div class="d-flex justify-content-end gap-2 mt-4">
          <button class="btn btn-light" type="button" data-bs-dismiss="modal">Cancelar</button>
          <button class="btn btn-primary" type="submit">Guardar cambios</button>
        </div>
      </form>`,
  });
  const form = modal.element.querySelector('#report-edit-form');
  const errorBox = modal.element.querySelector('#report-edit-error');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    const raw = Object.fromEntries(new FormData(form).entries());
    setBusy(button, true, 'Guardando…');
    try {
      await api(`/reports/${report.id}`, {
        method: 'PUT',
        body: {
          sample_code: raw.sample_code.trim(),
          report_name: raw.report_name.trim(),
          laboratory: raw.laboratory.trim() || null,
          sample_date: raw.sample_date || null,
          received_date: raw.received_date || null,
          notes: raw.notes.trim() || null,
        },
      });
      toast('Informe actualizado.', 'success');
      modal.close();
      await loadReports();
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.classList.remove('d-none');
    } finally {
      setBusy(button, false);
    }
  });
}

async function deleteReport(reportId) {
  const ok = await confirmAction(
    'Se eliminará el informe, todos sus resultados y los análisis derivados. Esta acción no se puede deshacer.',
    { title: 'Eliminar informe', confirmText: 'Eliminar' },
  );
  if (!ok) return;
  try {
    await api(`/reports/${reportId}`, { method: 'DELETE' });
    toast('Informe eliminado.', 'success');
    state.reports = [];
    await loadReports();
  } catch (error) {
    toast(error.message, 'danger');
  }
}

async function deleteAnalysis(analysisId) {
  const ok = await confirmAction(
    'Se eliminará el análisis seleccionado. Esta acción no se puede deshacer.',
    { title: 'Eliminar análisis', confirmText: 'Eliminar' },
  );
  if (!ok) return;
  try {
    await api(`/analyses/${analysisId}`, { method: 'DELETE' });
    toast('Análisis eliminado.', 'success');
    await loadAnalyses();
  } catch (error) {
    toast(error.message, 'danger');
  }
}

export async function renderHistory(container) {
  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Historial</h1>
        <p>Consulte informes cargados y comparaciones ejecutadas, con acceso a sus exportaciones.</p>
      </div>
      <div class="actions">
        <a class="btn btn-outline-primary btn-sm" href="#/analisis-manual"><i class="bi bi-pencil-square me-1"></i>Análisis manual</a>
        <a class="btn btn-primary btn-sm" href="#/analisis-ia"><i class="bi bi-stars me-1"></i>Análisis con IA</a>
      </div>
    </div>

    <ul class="nav nav-tabs tabs-aqua mb-3" role="tablist">
      <li class="nav-item" role="presentation">
        <button class="nav-link active" id="tab-reports" data-bs-toggle="tab" data-bs-target="#pane-reports" type="button" role="tab">
          <i class="bi bi-file-earmark-text me-1"></i>Informes
        </button>
      </li>
      <li class="nav-item" role="presentation">
        <button class="nav-link" id="tab-analyses" data-bs-toggle="tab" data-bs-target="#pane-analyses" type="button" role="tab">
          <i class="bi bi-columns-gap me-1"></i>Análisis
        </button>
      </li>
    </ul>

    <div class="tab-content">
      <div class="tab-pane fade show active" id="pane-reports" role="tabpanel">
        <div class="card-soft">
          <div class="card-body">
            <div class="row g-2 mb-3">
              <div class="col-md-5">
                <div class="input-group input-group-sm">
                  <span class="input-group-text bg-white"><i class="bi bi-search"></i></span>
                  <input class="form-control" id="report-search" placeholder="Buscar por muestra, informe o laboratorio">
                </div>
              </div>
            </div>
            <div id="reports-table"></div>
          </div>
        </div>
      </div>
      <div class="tab-pane fade" id="pane-analyses" role="tabpanel">
        <div class="card-soft">
          <div class="card-body">
            <div class="row g-2 mb-3">
              <div class="col-md-5">
                <div class="input-group input-group-sm">
                  <span class="input-group-text bg-white"><i class="bi bi-search"></i></span>
                  <input class="form-control" id="analysis-history-search" placeholder="Buscar por muestra o normativa">
                </div>
              </div>
            </div>
            <div id="analyses-table"></div>
          </div>
        </div>
      </div>
    </div>`;

  await loadReports();

  let analysesLoaded = false;

  document.getElementById('report-search')?.addEventListener('input', debounce((event) => {
    reportSearch = event.target.value;
    reportOffset = 0;
    loadReports();
  }, 280));
  document.getElementById('analysis-history-search')?.addEventListener('input', debounce((event) => {
    analysisSearch = event.target.value;
    analysisOffset = 0;
    loadAnalyses();
  }, 280));

  const analysisTab = document.getElementById('tab-analyses');
  analysisTab?.addEventListener('shown.bs.tab', () => {
    if (!analysesLoaded) {
      analysesLoaded = true;
      loadAnalyses();
    }
  });
}
