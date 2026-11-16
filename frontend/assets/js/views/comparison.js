import { api, download } from '../api.js';
import {
  confirmAction,
  debounce,
  emptyState,
  escapeHtml,
  formatDateTime,
  formatNumber,
  navigate,
  setBusy,
  statusBadge,
  toast,
} from '../ui.js';

let analysesCache = [];
let activeAnalysis = null;
let listStatus = '';
let listSearch = '';
let resultStatus = '';
let resultSearch = '';

function analysisListItem(analysis, selected) {
  return `
    <button type="button" class="norm-sub-item w-100 border-0 text-start ${selected ? 'active' : ''}" data-analysis-id="${analysis.id}">
      <span class="min-w-0">
        <span class="d-block fw-bold text-truncate">${escapeHtml(analysis.report?.sample_code || `Análisis #${analysis.id}`)}</span>
        <span class="d-block list-sub text-truncate">${escapeHtml(analysis.normative_label || '')}${analysis.subcategory_label ? ` · ${escapeHtml(analysis.subcategory_label)}` : ''}</span>
        <span class="d-block list-sub">${formatDateTime(analysis.created_at)}</span>
      </span>
      <span class="text-end">
        ${statusBadge(analysis.status)}
        <span class="d-block small fw-bold mt-1">${formatNumber(analysis.compliance_percentage, 1)}%</span>
      </span>
    </button>`;
}

function filteredAnalyses() {
  const needle = listSearch.trim().toLowerCase();
  return analysesCache.filter((analysis) => {
    if (listStatus && analysis.status !== listStatus) return false;
    if (!needle) return true;
    const haystack = [
      analysis.report?.sample_code,
      analysis.report?.report_name,
      analysis.normative_label,
      analysis.subcategory_label,
      analysis.condition,
    ].filter(Boolean).join(' ').toLowerCase();
    return haystack.includes(needle);
  });
}

function renderList() {
  const box = document.getElementById('analysis-list');
  if (!box) return;
  const items = filteredAnalyses();
  if (!items.length) {
    box.innerHTML = `<div class="text-muted small py-3 text-center">No hay análisis que coincidan con el filtro.</div>`;
    return;
  }
  box.innerHTML = items.map((analysis) => analysisListItem(analysis, activeAnalysis && analysis.id === activeAnalysis.id)).join('');
  box.querySelectorAll('[data-analysis-id]').forEach((button) => {
    button.addEventListener('click', () => selectAnalysis(Number(button.dataset.analysisId)));
  });
}

function resultsTable(results, filterStatus, search) {
  const needle = search.trim().toLowerCase();
  const filtered = results.filter((result) => {
    if (filterStatus && result.status !== filterStatus) return false;
    if (!needle) return true;
    return [result.parameter_name, result.norm_reference, result.observation, result.norm_value_text]
      .filter(Boolean).join(' ').toLowerCase().includes(needle);
  });
  if (!filtered.length) {
    return `<div class="text-muted small py-4 text-center">No hay resultados que coincidan con el filtro.</div>`;
  }
  return `
    <div class="table-responsive scroll-x">
      <table class="table table-aqua align-middle">
        <thead>
          <tr>
            <th>Parámetro</th>
            <th>Resultado</th>
            <th>Límite normativo</th>
            <th>Estado</th>
            <th style="min-width:260px;">Observación</th>
          </tr>
        </thead>
        <tbody>
          ${filtered.map((result) => `
            <tr class="${result.status === 'NO CUMPLE' ? 'row-review' : ''}">
              <td>
                <div class="fw-semibold">${escapeHtml(result.parameter_name)}</div>
                <div class="list-sub">${escapeHtml(result.norm_reference || '')}</div>
              </td>
              <td>
                <div class="fw-semibold">${escapeHtml(result.result_text ?? formatNumber(result.result_value))}</div>
                <div class="list-sub">${escapeHtml(result.unit || 'sin unidad')}</div>
                ${result.converted_value !== null && result.converted_value !== undefined && result.converted_unit
                  ? `<div class="list-sub">Convertido: ${formatNumber(result.converted_value)} ${escapeHtml(result.converted_unit)}</div>` : ''}
              </td>
              <td class="fw-semibold">${escapeHtml(result.norm_value_text || '—')}</td>
              <td>${statusBadge(result.status)}</td>
              <td class="small text-muted">${escapeHtml(result.observation || '—')}</td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

function renderDetail(analysis) {
  const box = document.getElementById('analysis-detail');
  if (!box) return;
  const results = [...(analysis.results || [])].sort((a, b) => a.row_order - b.row_order);
  box.innerHTML = `
    <div class="card-soft">
      <div class="card-header d-flex flex-wrap justify-content-between align-items-start gap-2">
        <div>
          <h2 class="section-title">${escapeHtml(analysis.report?.sample_code || `Análisis #${analysis.id}`)}</h2>
          <p class="section-sub">
            ${escapeHtml(analysis.report?.report_name || '')}<br>
            ${escapeHtml(analysis.normative_label || '')}
            ${analysis.subcategory_label ? ` · ${escapeHtml(analysis.subcategory_label)}` : ''}
            ${analysis.condition ? ` · Condición: ${escapeHtml(analysis.condition)}` : ''}
            · ${formatDateTime(analysis.created_at)}
          </p>
        </div>
        <div class="d-flex flex-column align-items-end gap-2">
          ${statusBadge(analysis.status)}
          <span class="small text-muted">Versión ${escapeHtml(analysis.standard_version || '—')}</span>
        </div>
      </div>
      <div class="card-body">
        <div class="result-summary mb-3">
          <div class="result-metric"><div class="value">${formatNumber(analysis.total_evaluated)}</div><div class="label">Evaluados</div></div>
          <div class="result-metric"><div class="value text-success">${formatNumber(analysis.compliant)}</div><div class="label">Cumple</div></div>
          <div class="result-metric"><div class="value text-danger">${formatNumber(analysis.non_compliant)}</div><div class="label">No cumple</div></div>
          <div class="result-metric"><div class="value text-warning">${formatNumber(analysis.not_evaluable)}</div><div class="label">No evaluable</div></div>
          <div class="result-metric"><div class="value">${formatNumber(analysis.compliance_percentage, 1)}%</div><div class="label">Cumplimiento</div></div>
        </div>

        ${analysis.notes ? `<div class="alert alert-warn-soft"><i class="bi bi-info-circle me-1"></i>${escapeHtml(analysis.notes)}</div>` : ''}

        <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2">
          <div class="filter-pills" id="result-filters">
            ${['', 'CUMPLE', 'NO CUMPLE', 'NO EVALUABLE'].map((status) => `
              <button type="button" class="filter-pill ${status === resultStatus ? 'active' : ''}" data-status="${status}">
                ${status || 'Todos'}
              </button>`).join('')}
          </div>
          <div class="input-group input-group-sm" style="max-width:280px;">
            <span class="input-group-text bg-white"><i class="bi bi-search"></i></span>
            <input class="form-control" id="result-search" placeholder="Buscar parámetro u observación" value="${escapeHtml(resultSearch)}">
          </div>
        </div>
        <div id="result-table-wrap">${resultsTable(results, resultStatus, resultSearch)}</div>

        <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mt-3">
          <div class="small text-muted">
            <i class="bi bi-clock-history me-1"></i>Trazabilidad: ${escapeHtml(analysis.normative_label || '')} · versión ${escapeHtml(analysis.standard_version || '—')}
          </div>
          <div class="actions">
            <button class="btn btn-sm btn-outline-secondary" type="button" id="recalculate"><i class="bi bi-arrow-repeat me-1"></i>Recalcular</button>
            <button class="btn btn-sm btn-outline-danger" type="button" id="delete-analysis"><i class="bi bi-trash me-1"></i>Eliminar</button>
            <button class="btn btn-sm btn-outline-danger" type="button" id="download-pdf"><i class="bi bi-filetype-pdf me-1"></i>PDF</button>
            <button class="btn btn-sm btn-outline-success" type="button" id="download-xlsx"><i class="bi bi-file-earmark-excel me-1"></i>Excel</button>
          </div>
        </div>
      </div>
    </div>`;

  const redraw = () => {
    document.getElementById('result-table-wrap').innerHTML = resultsTable(results, resultStatus, resultSearch);
  };

  box.querySelectorAll('#result-filters [data-status]').forEach((button) => {
    button.addEventListener('click', () => {
      resultStatus = button.dataset.status;
      box.querySelectorAll('#result-filters [data-status]').forEach((item) => item.classList.toggle('active', item === button));
      redraw();
    });
  });
  document.getElementById('result-search')?.addEventListener('input', debounce((event) => {
    resultSearch = event.target.value;
    redraw();
  }, 200));

  document.getElementById('download-pdf')?.addEventListener('click', async () => {
    try {
      const name = await download(`/exports/analyses/${analysis.id}/pdf`, 'analisis.pdf');
      toast(`PDF generado: ${name}`, 'success');
    } catch (error) {
      toast(error.message, 'danger');
    }
  });
  document.getElementById('download-xlsx')?.addEventListener('click', async () => {
    try {
      const name = await download(`/exports/analyses/${analysis.id}/xlsx`, 'analisis.xlsx');
      toast(`Excel generado: ${name}`, 'success');
    } catch (error) {
      toast(error.message, 'danger');
    }
  });
  document.getElementById('recalculate')?.addEventListener('click', async (event) => {
    const button = event.currentTarget;
    setBusy(button, true, 'Recalculando…');
    try {
      const newAnalysis = await api(`/analyses/${analysis.id}/recalculate`, { method: 'POST' });
      toast(`Análisis recalculado (#${newAnalysis.id}).`, 'success');
      navigate('comparacion', { id: newAnalysis.id });
    } catch (error) {
      toast(error.message, 'danger');
    } finally {
      setBusy(button, false);
    }
  });
  document.getElementById('delete-analysis')?.addEventListener('click', async () => {
    const ok = await confirmAction(
      `Se eliminará el análisis #${analysis.id} de ${analysis.report?.sample_code || 'la muestra'}. Esta acción no se puede deshacer.`,
      { title: 'Eliminar análisis', confirmText: 'Eliminar' },
    );
    if (!ok) return;
    try {
      await api(`/analyses/${analysis.id}`, { method: 'DELETE' });
      toast('Análisis eliminado.', 'success');
      navigate('comparacion');
    } catch (error) {
      toast(error.message, 'danger');
    }
  });
}

async function selectAnalysis(id) {
  const listBox = document.getElementById('analysis-list');
  listBox?.querySelectorAll('[data-analysis-id]').forEach((button) => {
    button.classList.toggle('active', Number(button.dataset.analysisId) === Number(id));
  });
  const detail = document.getElementById('analysis-detail');
  if (detail) {
    detail.innerHTML = `<div class="card-soft"><div class="card-body text-center py-5 text-muted"><div class="spinner-border text-primary mb-3"></div><div class="small">Cargando análisis…</div></div></div>`;
  }
  try {
    activeAnalysis = await api(`/analyses/${id}`);
    resultStatus = '';
    resultSearch = '';
    history.replaceState(null, '', `#/comparacion?id=${activeAnalysis.id}`);
    renderDetail(activeAnalysis);
  } catch (error) {
    if (detail) {
      detail.innerHTML = `<div class="alert alert-danger-soft mb-0">${escapeHtml(error.message)}</div>`;
    }
  }
}

export async function renderComparison(container, params) {
  const data = await api('/analyses?limit=200');
  analysesCache = data.items || [];
  const requested = params.get('id');

  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Comparación normativa</h1>
        <p>Consulte la tabla comparativa, filtre por estado y exporte resultados con trazabilidad.</p>
      </div>
      <div class="actions">
        <a class="btn btn-outline-primary btn-sm" href="#/analisis-manual"><i class="bi bi-pencil-square me-1"></i>Análisis manual</a>
        <a class="btn btn-primary btn-sm" href="#/analisis-ia"><i class="bi bi-stars me-1"></i>Análisis con IA</a>
      </div>
    </div>
    <div class="row g-3">
      <div class="col-xl-4">
        <div class="card-soft">
          <div class="card-header">
            <h2 class="section-title">Análisis registrados</h2>
            <p class="section-sub">${formatNumber(data.total || analysesCache.length)} en total</p>
          </div>
          <div class="card-body pb-2">
            <div class="input-group input-group-sm mb-2">
              <span class="input-group-text bg-white"><i class="bi bi-search"></i></span>
              <input class="form-control" id="analysis-search" placeholder="Buscar por muestra o normativa">
            </div>
            <div class="filter-pills mb-2" id="analysis-filters">
              ${['', 'CUMPLE', 'NO CUMPLE', 'NO EVALUABLE'].map((status) => `
                <button type="button" class="filter-pill ${status === listStatus ? 'active' : ''}" data-status="${status}">
                  ${status || 'Todos'}
                </button>`).join('')}
            </div>
          </div>
          <div class="px-2 pb-2" id="analysis-list" style="max-height:640px;overflow-y:auto;"></div>
        </div>
      </div>
      <div class="col-xl-8">
        <div id="analysis-detail"></div>
      </div>
    </div>`;

  renderList();

  document.getElementById('analysis-search')?.addEventListener('input', debounce((event) => {
    listSearch = event.target.value;
    renderList();
  }, 200));
  document.querySelectorAll('#analysis-filters [data-status]').forEach((button) => {
    button.addEventListener('click', () => {
      listStatus = button.dataset.status;
      document.querySelectorAll('#analysis-filters [data-status]').forEach((item) => item.classList.toggle('active', item === button));
      renderList();
    });
  });

  if (!analysesCache.length) {
    document.getElementById('analysis-detail').innerHTML = `
      <div class="card-soft"><div class="card-body">
        ${emptyState(
          'bi-columns-gap',
          'Todavía no hay comparaciones',
          'Registre resultados manualmente o analice un informe con IA para comparar contra el D.S. 031 o el D.S. 004.',
          '<a class="btn btn-primary btn-sm" href="#/analisis-manual"><i class="bi bi-pencil-square me-1"></i>Análisis manual</a> <a class="btn btn-outline-primary btn-sm" href="#/analisis-ia"><i class="bi bi-stars me-1"></i>Análisis con IA</a>',
        )}
      </div></div>`;
    return;
  }

  const target = requested && analysesCache.some((item) => Number(item.id) === Number(requested))
    ? requested
    : analysesCache[0].id;
  await selectAnalysis(target);
}
