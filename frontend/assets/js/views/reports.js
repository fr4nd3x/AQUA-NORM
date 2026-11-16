import { api, download } from '../api.js';
import {
  debounce,
  emptyState,
  escapeHtml,
  formatDate,
  formatDateTime,
  formatNumber,
  statusBadge,
  toast,
} from '../ui.js';

const PAGE_SIZE = 25;
let analysisOffset = 0;
let analysisSearch = '';
let analysisStatus = '';
let reportOffset = 0;
let reportSearch = '';
const selectedAnalysisIds = new Set();

function pagination(total, offset, kind) {
  const page = Math.floor(offset / PAGE_SIZE) + 1;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  if (pages <= 1) return '';
  return `
    <div class="d-flex justify-content-between align-items-center mt-3">
      <span class="small text-muted">Página ${page} de ${pages} · ${formatNumber(total)} registros</span>
      <div class="btn-group btn-group-sm">
        <button class="btn btn-outline-secondary" type="button" data-page="${kind}" data-offset="${Math.max(0, offset - PAGE_SIZE)}" ${offset === 0 ? 'disabled' : ''}><i class="bi bi-chevron-left"></i></button>
        <button class="btn btn-outline-secondary" type="button" data-page="${kind}" data-offset="${offset + PAGE_SIZE}" ${offset + PAGE_SIZE >= total ? 'disabled' : ''}><i class="bi bi-chevron-right"></i></button>
      </div>
    </div>`;
}

function analysesRows(items) {
  if (!items.length) {
    return emptyState('bi-columns-gap', 'Sin análisis para exportar', 'Ejecute una comparación para generar reportes PDF o Excel.');
  }
  return `
    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2">
      <span class="small text-muted">Seleccione análisis para un reporte consolidado sin mezclar muestras.</span>
      <div class="d-flex flex-wrap gap-2">
        <span class="badge-status badge-neutral" id="selected-analysis-count">${selectedAnalysisIds.size} seleccionado(s)</span>
        <button class="btn btn-sm btn-outline-danger" type="button" id="consolidated-pdf"><i class="bi bi-filetype-pdf me-1"></i>PDF consolidado</button>
        <button class="btn btn-sm btn-outline-success" type="button" id="consolidated-xlsx"><i class="bi bi-file-earmark-excel me-1"></i>Excel consolidado</button>
      </div>
    </div>
    <div class="table-responsive scroll-x">
      <table class="table table-aqua align-middle">
        <thead>
          <tr>
            <th style="width:36px;"></th>
            <th>Muestra</th>
            <th>Normativa</th>
            <th>Estado</th>
            <th class="text-end">Cumplimiento</th>
            <th>Fecha</th>
            <th class="text-end">Exportar</th>
          </tr>
        </thead>
        <tbody>
          ${items.map((analysis) => `
            <tr>
              <td>
                <input class="form-check-input" type="checkbox" data-select-analysis="${analysis.id}" ${selectedAnalysisIds.has(analysis.id) ? 'checked' : ''}>
              </td>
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
                <button class="btn btn-sm btn-outline-danger" type="button" data-pdf="${analysis.id}"><i class="bi bi-filetype-pdf me-1"></i>PDF</button>
                <button class="btn btn-sm btn-outline-success" type="button" data-xlsx="${analysis.id}"><i class="bi bi-file-earmark-excel me-1"></i>Excel</button>
              </td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

function reportsRows(items) {
  if (!items.length) {
    return emptyState('bi-file-earmark-text', 'Sin informes para exportar', 'Cargue un informe para descargar sus resultados en Excel.');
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
            <th class="text-end">Exportar</th>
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
              <td class="text-end">
                <button class="btn btn-sm btn-outline-success" type="button" data-report-xlsx="${report.id}">
                  <i class="bi bi-file-earmark-excel me-1"></i>Resultados
                </button>
              </td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

async function loadAnalyses() {
  const box = document.getElementById('export-analyses');
  if (!box) return;
  box.innerHTML = `<div class="text-center py-4 text-muted"><div class="spinner-border text-primary mb-2"></div><div class="small">Cargando análisis…</div></div>`;
  const query = new URLSearchParams({ limit: PAGE_SIZE, offset: analysisOffset });
  if (analysisSearch) query.set('search', analysisSearch);
  if (analysisStatus) query.set('status', analysisStatus);
  try {
    const data = await api(`/analyses?${query.toString()}`);
    box.innerHTML = analysesRows(data.items || []) + pagination(data.total || 0, analysisOffset, 'analyses');
    bindAnalysisButtons();
  } catch (error) {
    box.innerHTML = `<div class="alert alert-danger-soft mb-0">${escapeHtml(error.message)}</div>`;
  }
}

async function loadReports() {
  const box = document.getElementById('export-reports');
  if (!box) return;
  box.innerHTML = `<div class="text-center py-4 text-muted"><div class="spinner-border text-primary mb-2"></div><div class="small">Cargando informes…</div></div>`;
  const query = new URLSearchParams({ limit: PAGE_SIZE, offset: reportOffset });
  if (reportSearch) query.set('search', reportSearch);
  try {
    const data = await api(`/reports?${query.toString()}`);
    box.innerHTML = reportsRows(data.items || []) + pagination(data.total || 0, reportOffset, 'reports');
    bindReportButtons();
  } catch (error) {
    box.innerHTML = `<div class="alert alert-danger-soft mb-0">${escapeHtml(error.message)}</div>`;
  }
}

function updateSelectedCount() {
  const badge = document.getElementById('selected-analysis-count');
  if (badge) badge.textContent = `${selectedAnalysisIds.size} seleccionado(s)`;
}

function bindAnalysisButtons() {
  document.querySelectorAll('[data-select-analysis]').forEach((checkbox) => {
    checkbox.onchange = () => {
      const id = Number(checkbox.dataset.selectAnalysis);
      if (checkbox.checked) selectedAnalysisIds.add(id);
      else selectedAnalysisIds.delete(id);
      updateSelectedCount();
    };
  });
  const consolidated = async (format) => {
    const ids = Array.from(selectedAnalysisIds);
    if (!ids.length) {
      toast('Seleccione al menos un análisis para el reporte consolidado.', 'warning');
      return;
    }
    try {
      const name = await download(
        `/exports/analyses/consolidated/${format}?ids=${ids.join(',')}`,
        `consolidado.${format === 'pdf' ? 'pdf' : 'xlsx'}`,
      );
      toast(`Reporte consolidado generado: ${name}`, 'success');
    } catch (error) {
      toast(error.message, 'danger');
    }
  };
  document.getElementById('consolidated-pdf')?.addEventListener('click', () => consolidated('pdf'));
  document.getElementById('consolidated-xlsx')?.addEventListener('click', () => consolidated('xlsx'));
  document.querySelectorAll('[data-pdf]').forEach((button) => {
    button.onclick = async () => {
      try {
        const name = await download(`/exports/analyses/${button.dataset.pdf}/pdf`, 'analisis.pdf');
        toast(`PDF generado: ${name}`, 'success');
      } catch (error) {
        toast(error.message, 'danger');
      }
    };
  });
  document.querySelectorAll('[data-xlsx]').forEach((button) => {
    button.onclick = async () => {
      try {
        const name = await download(`/exports/analyses/${button.dataset.xlsx}/xlsx`, 'analisis.xlsx');
        toast(`Excel generado: ${name}`, 'success');
      } catch (error) {
        toast(error.message, 'danger');
      }
    };
  });
  bindPagination();
}

function bindReportButtons() {
  document.querySelectorAll('[data-report-xlsx]').forEach((button) => {
    button.onclick = async () => {
      try {
        const name = await download(`/exports/reports/${button.dataset.reportXlsx}/xlsx`, 'informe.xlsx');
        toast(`Excel generado: ${name}`, 'success');
      } catch (error) {
        toast(error.message, 'danger');
      }
    };
  });
  bindPagination();
}

function bindPagination() {
  document.querySelectorAll('[data-page]').forEach((button) => {
    button.onclick = () => {
      const offset = Number(button.dataset.offset);
      if (button.dataset.page === 'analyses') {
        analysisOffset = offset;
        loadAnalyses();
      } else {
        reportOffset = offset;
        loadReports();
      }
    };
  });
}

export async function renderReports(container) {
  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Reportes y exportaciones</h1>
        <p>Genere documentos PDF con tabla comparativa y libros Excel con resultados y trazabilidad normativa.</p>
      </div>
    </div>

    <div class="card-soft mb-3">
      <div class="card-body">
        <div class="row g-3">
          <div class="col-md-4">
            <div class="d-flex gap-3">
              <div class="kpi-icon" style="--kpi-color:#dc3545;--kpi-tint:#fdecee;margin:0;"><i class="bi bi-filetype-pdf"></i></div>
              <div>
                <div class="fw-bold">Reporte PDF de análisis</div>
                <div class="small text-muted">Resumen, tabla comparativa, observaciones y trazabilidad de la norma.</div>
              </div>
            </div>
          </div>
          <div class="col-md-4">
            <div class="d-flex gap-3">
              <div class="kpi-icon" style="--kpi-color:#198754;--kpi-tint:#e4f5ea;margin:0;"><i class="bi bi-file-earmark-excel"></i></div>
              <div>
                <div class="fw-bold">Excel de análisis</div>
                <div class="small text-muted">Resultados, estados, unidades convertidas y hoja de trazabilidad.</div>
              </div>
            </div>
          </div>
          <div class="col-md-4">
            <div class="d-flex gap-3">
              <div class="kpi-icon" style="--kpi-color:#0b5ed7;--kpi-tint:#eaf2ff;margin:0;"><i class="bi bi-table"></i></div>
              <div>
                <div class="fw-bold">Excel de informe</div>
                <div class="small text-muted">Resultados originales normalizados, sin interpretación normativa.</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <ul class="nav nav-tabs tabs-aqua mb-3" role="tablist">
      <li class="nav-item" role="presentation">
        <button class="nav-link active" id="tab-export-analyses" data-bs-toggle="tab" data-bs-target="#pane-export-analyses" type="button" role="tab">
          <i class="bi bi-columns-gap me-1"></i>Reportes de análisis
        </button>
      </li>
      <li class="nav-item" role="presentation">
        <button class="nav-link" id="tab-export-reports" data-bs-toggle="tab" data-bs-target="#pane-export-reports" type="button" role="tab">
          <i class="bi bi-file-earmark-text me-1"></i>Resultados de informes
        </button>
      </li>
    </ul>

    <div class="tab-content">
      <div class="tab-pane fade show active" id="pane-export-analyses" role="tabpanel">
        <div class="card-soft">
          <div class="card-body">
            <div class="row g-2 mb-3">
              <div class="col-md-5">
                <div class="input-group input-group-sm">
                  <span class="input-group-text bg-white"><i class="bi bi-search"></i></span>
                  <input class="form-control" id="export-analysis-search" placeholder="Buscar por muestra, normativa o subcategoría">
                </div>
              </div>
              <div class="col-md-7">
                <div class="filter-pills" id="export-status-filters">
                  ${['', 'CUMPLE', 'NO CUMPLE', 'NO EVALUABLE'].map((status) => `
                    <button type="button" class="filter-pill ${status === analysisStatus ? 'active' : ''}" data-status="${status}">
                      ${status || 'Todos'}
                    </button>`).join('')}
                </div>
              </div>
            </div>
            <div id="export-analyses"></div>
          </div>
        </div>
      </div>
      <div class="tab-pane fade" id="pane-export-reports" role="tabpanel">
        <div class="card-soft">
          <div class="card-body">
            <div class="row g-2 mb-3">
              <div class="col-md-5">
                <div class="input-group input-group-sm">
                  <span class="input-group-text bg-white"><i class="bi bi-search"></i></span>
                  <input class="form-control" id="export-report-search" placeholder="Buscar por muestra, informe o laboratorio">
                </div>
              </div>
            </div>
            <div id="export-reports"></div>
          </div>
        </div>
      </div>
    </div>`;

  await loadAnalyses();

  document.getElementById('export-analysis-search')?.addEventListener('input', debounce((event) => {
    analysisSearch = event.target.value;
    analysisOffset = 0;
    loadAnalyses();
  }, 280));
  document.querySelectorAll('#export-status-filters [data-status]').forEach((button) => {
    button.addEventListener('click', () => {
      analysisStatus = button.dataset.status;
      analysisOffset = 0;
      document.querySelectorAll('#export-status-filters [data-status]').forEach((item) => item.classList.toggle('active', item === button));
      loadAnalyses();
    });
  });
  document.getElementById('export-report-search')?.addEventListener('input', debounce((event) => {
    reportSearch = event.target.value;
    reportOffset = 0;
    loadReports();
  }, 280));

  const reportTab = document.getElementById('tab-export-reports');
  let reportsLoaded = false;
  reportTab?.addEventListener('shown.bs.tab', () => {
    if (!reportsLoaded) {
      reportsLoaded = true;
      loadReports();
    }
  });
}
