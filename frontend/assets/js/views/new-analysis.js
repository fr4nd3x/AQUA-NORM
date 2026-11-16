import { api, download } from '../api.js';
import { ensureNormatives, ensureReports, state } from '../state.js';
import {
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

function isDs004(normative) {
  return String(normative?.code || '').toUpperCase().startsWith('DS004');
}

function reportOptions(reports, selectedId) {
  return reports.map((report) => `
    <option value="${report.id}" ${Number(report.id) === Number(selectedId) ? 'selected' : ''}>
      ${escapeHtml(report.sample_code)} · ${escapeHtml(report.report_name)}
    </option>`).join('');
}

function normativeCards(normatives, selectedId) {
  return normatives.map((normative) => `
    <label class="standard-card d-block ${Number(normative.id) === Number(selectedId) ? 'border-primary' : ''}" style="cursor:pointer;">
      <input class="form-check-input d-none" type="radio" name="normative_id" value="${normative.id}" ${Number(normative.id) === Number(selectedId) ? 'checked' : ''}>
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

function summaryMetrics(analysis) {
  return `
    <div class="result-summary mb-3">
      <div class="result-metric"><div class="value">${formatNumber(analysis.total_evaluated)}</div><div class="label">Evaluados</div></div>
      <div class="result-metric"><div class="value text-success">${formatNumber(analysis.compliant)}</div><div class="label">Cumple</div></div>
      <div class="result-metric"><div class="value text-danger">${formatNumber(analysis.non_compliant)}</div><div class="label">No cumple</div></div>
      <div class="result-metric"><div class="value text-warning">${formatNumber(analysis.not_evaluable)}</div><div class="label">No evaluable</div></div>
      <div class="result-metric"><div class="value">${formatNumber(analysis.compliance_percentage, 1)}%</div><div class="label">Cumplimiento</div></div>
    </div>`;
}

function resultsTable(results) {
  return `
    <div class="table-responsive scroll-x">
      <table class="table table-aqua align-middle">
        <thead>
          <tr>
            <th>Parámetro</th>
            <th>Resultado</th>
            <th>Límite normativo</th>
            <th>Estado</th>
            <th style="min-width:240px;">Observación</th>
          </tr>
        </thead>
        <tbody>
          ${results.map((result) => `
            <tr>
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

export async function renderNewAnalysis(container, params) {
  const [reports, normatives] = await Promise.all([ensureReports(), ensureNormatives()]);
  const requestedReport = params.get('report_id') || '';
  const selectedReportId = reports.some((report) => Number(report.id) === Number(requestedReport))
    ? requestedReport
    : (reports[0]?.id || '');
  const selectedNormativeId = normatives[0]?.id || '';

  if (!reports.length) {
    container.innerHTML = `
      <div class="page-head">
        <div><h1>Nuevo análisis</h1><p>Ejecute una comparación normativa sobre un informe ya registrado.</p></div>
      </div>
      <div class="card-soft"><div class="card-body">
        ${emptyState(
          'bi-file-earmark-plus',
          'Aún no hay informes para comparar',
          'Primero analice un informe con IA o registre resultados manualmente.',
          '<a class="btn btn-primary btn-sm" href="#/analisis-ia"><i class="bi bi-stars me-1"></i>Análisis con IA</a> <a class="btn btn-outline-primary btn-sm" href="#/analisis-manual"><i class="bi bi-pencil-square me-1"></i>Análisis manual</a>',
        )}
      </div></div>`;
    return;
  }

  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Nuevo análisis normativo</h1>
        <p>Seleccione el informe y el marco normativo. La comparación se ejecuta sobre los resultados guardados.</p>
      </div>
      <div class="actions">
        <a class="btn btn-outline-primary btn-sm" href="#/analisis-ia"><i class="bi bi-stars me-1"></i>Analizar con IA</a>
      </div>
    </div>

    <div class="row g-3">
      <div class="col-xl-4">
        <div class="card-soft mb-3">
          <div class="card-header"><h2 class="section-title">1. Informe de laboratorio</h2></div>
          <div class="card-body">
            <label class="form-label" for="analysis-report">Informe</label>
            <select class="form-select" id="analysis-report">${reportOptions(reports, selectedReportId)}</select>
            <div id="report-meta" class="meta-grid mt-3"></div>
          </div>
        </div>

        <div class="card-soft">
          <div class="card-header"><h2 class="section-title">2. Normativa aplicable</h2></div>
          <div class="card-body">
            <div class="d-grid gap-2" id="normative-cards">${normativeCards(normatives, selectedNormativeId)}</div>

            <div class="mt-3 d-none" id="subcategory-wrap">
              <label class="form-label" for="analysis-subcategory">Subcategoría / ECA aplicable *</label>
              <select class="form-select" id="analysis-subcategory"></select>
              <div class="form-text">Los ECA dependen del tipo de cuerpo de agua. Seleccione la subcategoría que corresponde a la muestra.</div>
            </div>

            <div class="mt-3">
              <label class="form-label" for="analysis-condition">Condición normativa</label>
              <select class="form-select" id="analysis-condition"><option value="">Automática / no aplica</option></select>
              <div class="form-text">Se usa para límites condicionados (por ejemplo, exposición a nitritos o cloro residual).</div>
            </div>

            <div class="mt-3" id="context-wrap">
              <div class="d-flex justify-content-between align-items-center mb-2">
                <span class="form-label mb-0">Contexto para reglas especiales</span>
                <span class="badge-status badge-neutral">Amoniaco ECA</span>
              </div>
              <div class="row g-2">
                <div class="col-4">
                  <label class="form-label small" for="context-ph">pH</label>
                  <input class="form-control form-control-sm" id="context-ph" type="number" step="0.1" placeholder="7.4">
                </div>
                <div class="col-4">
                  <label class="form-label small" for="context-temp">Temp. °C</label>
                  <input class="form-control form-control-sm" id="context-temp" type="number" step="0.1" placeholder="20">
                </div>
                <div class="col-4">
                  <label class="form-label small" for="context-sal">Salinidad</label>
                  <input class="form-control form-control-sm" id="context-sal" type="number" step="0.1" placeholder="g/kg">
                </div>
              </div>
              <div class="form-text">Solo se aplica cuando el informe o la norma requieren la tabla de amoniaco. Si faltan datos, el resultado se marca NO EVALUABLE.</div>
            </div>

            <div class="mt-3">
              <label class="form-label" for="analysis-notes">Notas del análisis</label>
              <textarea class="form-control" id="analysis-notes" rows="2" placeholder="Opcional"></textarea>
            </div>

            <div id="analysis-error" class="alert alert-danger-soft d-none mt-3 mb-0"></div>

            <button class="btn btn-primary w-100 mt-3" type="button" id="run-analysis">
              <i class="bi bi-play-circle me-1"></i>Ejecutar comparación
            </button>
          </div>
        </div>
      </div>

      <div class="col-xl-8">
        <div id="analysis-result">
          <div class="card-soft h-100">
            <div class="card-body">
              ${emptyState(
                'bi-columns-gap',
                'Listo para comparar',
                'Complete la selección y ejecute la comparación. Aquí verá el resumen, la tabla de resultados y las opciones de exportación.',
              )}
            </div>
          </div>
        </div>
      </div>
    </div>`;

  let currentNormative = normatives.find((item) => Number(item.id) === Number(selectedNormativeId));

  function renderReportMeta() {
    const report = reports.find((item) => Number(item.id) === Number(document.getElementById('analysis-report').value));
    const box = document.getElementById('report-meta');
    if (!report) {
      box.innerHTML = '';
      return;
    }
    box.innerHTML = `
      <div class="meta-item"><div class="k">Muestra</div><div class="v">${escapeHtml(report.sample_code)}</div></div>
      <div class="meta-item"><div class="k">Resultados</div><div class="v">${formatNumber(report.results_count)}</div></div>
      <div class="meta-item"><div class="k">Fecha de muestra</div><div class="v">${formatDate(report.sample_date || report.created_at)}</div></div>
      <div class="meta-item"><div class="k">Laboratorio</div><div class="v text-truncate">${escapeHtml(report.laboratory || 'No indicado')}</div></div>
      <div class="meta-item"><div class="k">Informe</div><div class="v text-truncate">${escapeHtml(report.report_name)}</div></div>
      <div class="meta-item"><div class="k">Análisis previos</div><div class="v">${formatNumber(report.analyses_count)}</div></div>`;
  }

  async function loadConditions() {
    const subcategoryId = document.getElementById('analysis-subcategory').value;
    const conditionSelect = document.getElementById('analysis-condition');
    const query = subcategoryId ? `?subcategory_id=${encodeURIComponent(subcategoryId)}` : '';
    try {
      const data = await api(`/normatives/${currentNormative.id}/conditions${query}`);
      const conditions = data.conditions || [];
      conditionSelect.innerHTML = `<option value="">Automática / no aplica</option>${conditions.map((condition) => `
        <option value="${escapeHtml(condition)}">${escapeHtml(condition)}</option>`).join('')}`;
    } catch {
      conditionSelect.innerHTML = '<option value="">Automática / no aplica</option>';
    }
  }

  function applyNormative(normativeId) {
    currentNormative = normatives.find((item) => Number(item.id) === Number(normativeId));
    document.querySelectorAll('#normative-cards .standard-card').forEach((card) => {
      const radio = card.querySelector('input[name="normative_id"]');
      card.classList.toggle('border-primary', radio.checked);
    });
    const subWrap = document.getElementById('subcategory-wrap');
    const subSelect = document.getElementById('analysis-subcategory');
    if (isDs004(currentNormative)) {
      subWrap.classList.remove('d-none');
      subSelect.innerHTML = `<option value="">Seleccione una subcategoría…</option>${subcategoryOptions(currentNormative)}`;
    } else {
      subWrap.classList.add('d-none');
      subSelect.innerHTML = `<option value="">Toda la norma</option>${subcategoryOptions(currentNormative)}`;
    }
    const salinity = document.getElementById('context-sal');
    const marine = isDs004(currentNormative);
    salinity.disabled = !marine;
    salinity.parentElement.classList.toggle('opacity-50', !marine);
    loadConditions();
  }

  renderReportMeta();
  applyNormative(selectedNormativeId);

  document.getElementById('analysis-report').addEventListener('change', renderReportMeta);
  document.querySelectorAll('input[name="normative_id"]').forEach((radio) => {
    radio.addEventListener('change', () => applyNormative(radio.value));
  });
  document.getElementById('analysis-subcategory').addEventListener('change', loadConditions);

  document.getElementById('run-analysis').addEventListener('click', async (event) => {
    const button = event.currentTarget;
    const errorBox = document.getElementById('analysis-error');
    errorBox.classList.add('d-none');
    const reportId = document.getElementById('analysis-report').value;
    const subcategoryId = document.getElementById('analysis-subcategory').value;
    const condition = document.getElementById('analysis-condition').value;
    if (!reportId) {
      errorBox.textContent = 'Seleccione un informe.';
      errorBox.classList.remove('d-none');
      return;
    }
    if (isDs004(currentNormative) && !subcategoryId) {
      errorBox.textContent = 'Para el D.S. 004-2017-MINAM debe seleccionar una subcategoría (A1, A2, A3, B1, B2, C1-C4, D1, D2 o E1-E3).';
      errorBox.classList.remove('d-none');
      return;
    }
    const context = {};
    const ph = document.getElementById('context-ph').value;
    const temp = document.getElementById('context-temp').value;
    const salinity = document.getElementById('context-sal').value;
    if (ph) context.ph = Number(ph);
    if (temp) context.temperatura = Number(temp);
    if (salinity && isDs004(currentNormative)) context.salinidad = Number(salinity);

    setBusy(button, true, 'Comparando…');
    try {
      const analysis = await api('/analyses', {
        method: 'POST',
        body: {
          report_id: Number(reportId),
          normative_id: Number(currentNormative.id),
          subcategory_id: subcategoryId ? Number(subcategoryId) : null,
          condition: condition || null,
          context,
          notes: document.getElementById('analysis-notes').value.trim() || null,
        },
      });
      state.reports = [];
      renderAnalysisResult(analysis);
      toast('Comparación ejecutada correctamente.', 'success');
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.classList.remove('d-none');
    } finally {
      setBusy(button, false);
    }
  });
}

function renderAnalysisResult(analysis) {
  const box = document.getElementById('analysis-result');
  if (!box) return;
  box.innerHTML = `
    <div class="card-soft">
      <div class="card-header d-flex flex-wrap justify-content-between align-items-start gap-2">
        <div>
          <h2 class="section-title">Resultado de la comparación</h2>
          <p class="section-sub">
            ${escapeHtml(analysis.report?.sample_code || '')} · ${escapeHtml(analysis.normative_label)}
            ${analysis.subcategory_label ? ` · ${escapeHtml(analysis.subcategory_label)}` : ''}
            · ${formatDateTime(analysis.created_at)}
          </p>
        </div>
        <div class="d-flex align-items-center gap-2">
          ${statusBadge(analysis.status)}
          <a class="btn btn-sm btn-outline-primary" href="#/comparacion?id=${analysis.id}">Abrir comparación</a>
        </div>
      </div>
      <div class="card-body">
        ${summaryMetrics(analysis)}
        ${analysis.notes ? `<div class="alert alert-warn-soft"><i class="bi bi-info-circle me-1"></i>${escapeHtml(analysis.notes)}</div>` : ''}
        ${resultsTable(analysis.results || [])}
        <div class="d-flex flex-wrap gap-2 justify-content-end mt-3">
          <button class="btn btn-sm btn-outline-danger" type="button" id="export-pdf"><i class="bi bi-filetype-pdf me-1"></i>Exportar PDF</button>
          <button class="btn btn-sm btn-outline-success" type="button" id="export-xlsx"><i class="bi bi-file-earmark-excel me-1"></i>Exportar Excel</button>
        </div>
      </div>
    </div>`;
  document.getElementById('export-pdf')?.addEventListener('click', async () => {
    try {
      const name = await download(`/exports/analyses/${analysis.id}/pdf`, 'analisis.pdf');
      toast(`PDF generado: ${name}`, 'success');
    } catch (error) {
      toast(error.message, 'danger');
    }
  });
  document.getElementById('export-xlsx')?.addEventListener('click', async () => {
    try {
      const name = await download(`/exports/analyses/${analysis.id}/xlsx`, 'analisis.xlsx');
      toast(`Excel generado: ${name}`, 'success');
    } catch (error) {
      toast(error.message, 'danger');
    }
  });
  box.scrollIntoView({ behavior: 'smooth', block: 'start' });
}
