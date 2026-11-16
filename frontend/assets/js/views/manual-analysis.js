import { api, download } from '../api.js';
import { ensureNormatives, ensureParameters, state } from '../state.js';
import {
  emptyState,
  escapeHtml,
  formatDateTime,
  formatNumber,
  setBusy,
  statusBadge,
  toast,
} from '../ui.js';

const UNIT_OPTIONS = [
  'mg/L', 'µg/L', 'g/L', 'ng/L', 'mg/kg', 'µg/kg', 'NTU', 'UNT', 'pH',
  '°C', 'mS/cm', 'µS/cm', 'mg/L CaCO3', 'NMP/100 mL', 'UFC/100 mL',
  'NMP/100 ml', 'UFC/100 ml', 'mg/L O2', 'mL/L', 'mg/L N', 'mg/L P',
  'mg/L NO3', 'mg/L NO2', 'mg/L NH3', 'mg/L SO4', 'mg/L Cl', 'mg/L F',
  'mg/L Fe', 'mg/L Mn', 'mg/L Al', 'mg/L Cu', 'mg/L Zn', 'mg/L Pb',
  'mg/L As', 'mg/L Cd', 'mg/L Cr', 'mg/L Hg', 'mg/L Se', 'mg/L Ba',
  'mg/L B', 'mg/L CN', 'mg/L S', 'mg/L SiO2', 'mg/L THM', 'mg/L fenoles',
  '%', 'unidad', 'sin unidad',
];

function isDs004(normative) {
  return String(normative?.code || '').toUpperCase().startsWith('DS004');
}

function normativeCards(normatives, selectedId) {
  return normatives.map((normative) => `
    <label class="standard-card d-block ${Number(normative.id) === Number(selectedId) ? 'border-primary' : ''}" style="cursor:pointer;">
      <input class="form-check-input d-none" type="radio" name="manual_normative_id" value="${normative.id}" ${Number(normative.id) === Number(selectedId) ? 'checked' : ''}>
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

function parameterDatalist() {
  const names = (state.parameters || [])
    .map((parameter) => parameter.canonical_name)
    .filter(Boolean)
    .slice(0, 800);
  return `<datalist id="manual-parameter-options">${names.map((name) => `<option value="${escapeHtml(name)}"></option>`).join('')}</datalist>`;
}

function unitDatalist() {
  return `<datalist id="manual-unit-options">${UNIT_OPTIONS.map((unit) => `<option value="${escapeHtml(unit)}"></option>`).join('')}</datalist>`;
}

function parameterUnit(name) {
  const parameter = (state.parameters || []).find(
    (item) => String(item.canonical_name || '').toLowerCase() === String(name || '').toLowerCase(),
  );
  return parameter?.default_unit || '';
}

function summaryMetrics(analysis) {
  return `
    <div class="result-summary mb-3">
      <div class="result-metric"><div class="value">${formatNumber(analysis.total_applicable)}</div><div class="label">Aplicables</div></div>
      <div class="result-metric"><div class="value">${formatNumber(analysis.found)}</div><div class="label">Informados</div></div>
      <div class="result-metric"><div class="value">${formatNumber(analysis.not_found)}</div><div class="label">No en el informe</div></div>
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
            <th>N.°</th>
            <th style="min-width:180px;">Parámetro normativo</th>
            <th style="min-width:120px;">Resultado del informe</th>
            <th>Unidad</th>
            <th style="min-width:140px;">Límite normativo</th>
            <th>Estado</th>
            <th style="min-width:160px;">Referencia normativa</th>
            <th style="min-width:220px;">Observaciones</th>
          </tr>
        </thead>
        <tbody>
          ${(results || []).map((result, index) => `
            <tr>
              <td class="text-muted small">${index + 1}</td>
              <td class="fw-semibold">${escapeHtml(result.norm_parameter_name || result.parameter_name)}</td>
              <td>
                <div class="fw-semibold">${escapeHtml(result.result_text ?? formatNumber(result.result_value))}</div>
                ${result.converted_value !== null && result.converted_value !== undefined && result.converted_unit
                  ? `<div class="list-sub">Convertido: ${formatNumber(result.converted_value)} ${escapeHtml(result.converted_unit)}</div>` : ''}
              </td>
              <td>${escapeHtml(result.converted_unit || result.unit || result.norm_unit || '—')}</td>
              <td class="fw-semibold">${escapeHtml(result.norm_value_text || '—')}</td>
              <td>${statusBadge(result.status)}</td>
              <td class="small text-muted">${escapeHtml(result.norm_reference || '—')}</td>
              <td class="small text-muted">${escapeHtml(result.observation || '—')}</td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

function rowsTable(rows) {
  if (!rows.length) {
    return `<div class="text-center py-4 text-muted small">Aún no hay filas. Agregue un parámetro o cárguelos desde la norma seleccionada.</div>`;
  }
  return `
    <div class="table-responsive scroll-x">
      <table class="table table-aqua align-middle">
        <thead>
          <tr>
            <th style="width:36px;">#</th>
            <th style="min-width:220px;">Parámetro</th>
            <th style="min-width:130px;">Resultado</th>
            <th style="min-width:120px;">Unidad</th>
            <th style="min-width:140px;">Método</th>
            <th class="text-center" style="width:60px;">Quitar</th>
          </tr>
        </thead>
        <tbody>
          ${rows.map((row, index) => `
            <tr>
              <td class="text-muted small">${index + 1}</td>
              <td>
                <input class="form-control form-control-sm table-input" list="manual-parameter-options"
                  data-row="${index}" data-field="parameter_name" value="${escapeHtml(row.parameter_name || '')}"
                  placeholder="Nombre del parámetro">
              </td>
              <td>
                <input class="form-control form-control-sm table-input-sm" data-row="${index}" data-field="value_text"
                  value="${escapeHtml(row.value_text || '')}" placeholder="Valor">
              </td>
              <td>
                <input class="form-control form-control-sm table-input-sm" list="manual-unit-options"
                  data-row="${index}" data-field="unit" value="${escapeHtml(row.unit || '')}" placeholder="Unidad">
              </td>
              <td>
                <input class="form-control form-control-sm table-input-sm" data-row="${index}" data-field="method"
                  value="${escapeHtml(row.method || '')}" placeholder="Opcional">
              </td>
              <td class="text-center">
                <button class="btn btn-sm btn-outline-danger" type="button" data-remove-row="${index}" title="Eliminar fila">
                  <i class="bi bi-trash"></i>
                </button>
              </td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

function renderAnalysisResult(analysis) {
  const box = document.getElementById('manual-result');
  if (!box) return;
  box.innerHTML = `
    <div class="card-soft">
      <div class="card-header d-flex flex-wrap justify-content-between align-items-start gap-2">
        <div>
          <h2 class="section-title">Resultado de la comparación manual</h2>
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
          <button class="btn btn-sm btn-outline-danger" type="button" id="manual-export-pdf"><i class="bi bi-filetype-pdf me-1"></i>Exportar PDF</button>
          <button class="btn btn-sm btn-outline-success" type="button" id="manual-export-xlsx"><i class="bi bi-file-earmark-excel me-1"></i>Exportar Excel</button>
        </div>
      </div>
    </div>`;

  document.getElementById('manual-export-pdf')?.addEventListener('click', async () => {
    try {
      const name = await download(`/exports/analyses/${analysis.id}/pdf`, 'analisis_manual.pdf');
      toast(`PDF generado: ${name}`, 'success');
    } catch (error) {
      toast(error.message, 'danger');
    }
  });
  document.getElementById('manual-export-xlsx')?.addEventListener('click', async () => {
    try {
      const name = await download(`/exports/analyses/${analysis.id}/xlsx`, 'analisis_manual.xlsx');
      toast(`Excel generado: ${name}`, 'success');
    } catch (error) {
      toast(error.message, 'danger');
    }
  });
  box.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

export async function renderManualAnalysis(container) {
  const [normatives] = await Promise.all([
    ensureNormatives().catch(() => []),
    ensureParameters().catch(() => []),
  ]);

  if (!normatives.length) {
    container.innerHTML = `
      <div class="page-head"><div><h1>Análisis manual</h1><p>Ingrese resultados y compare con la normativa.</p></div></div>
      <div class="card-soft"><div class="card-body">
        ${emptyState('bi-clipboard-x', 'No hay normativas disponibles', 'Un administrador debe cargar la base normativa verificada.')}
      </div></div>`;
    return;
  }

  const selectedNormativeId = normatives[0].id;
  const rows = [];

  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Análisis manual</h1>
        <p>Registre los resultados del laboratorio sin cargar documentos. La comparación usa el mismo motor determinístico que el análisis con IA.</p>
      </div>
      <div class="actions">
        <a class="btn btn-outline-primary btn-sm" href="#/historial"><i class="bi bi-clock-history me-1"></i>Historial</a>
      </div>
    </div>

    <div class="row g-3">
      <div class="col-xl-4">
        <div class="card-soft mb-3">
          <div class="card-header">
            <h2 class="section-title">1. Datos de la muestra</h2>
            <p class="section-sub">Estos datos identifican el informe y no se mezclan con otras muestras.</p>
          </div>
          <div class="card-body">
            <div class="row g-3">
              <div class="col-12">
                <label class="form-label" for="manual-sample">Código de muestra *</label>
                <input class="form-control" id="manual-sample" required placeholder="CAP-01">
              </div>
              <div class="col-12">
                <label class="form-label" for="manual-report-name">Nombre del informe *</label>
                <input class="form-control" id="manual-report-name" required placeholder="Informe de ensayo">
              </div>
              <div class="col-12">
                <label class="form-label" for="manual-lab">Laboratorio</label>
                <input class="form-control" id="manual-lab" placeholder="Opcional">
              </div>
              <div class="col-6">
                <label class="form-label" for="manual-sample-date">Fecha de muestreo</label>
                <input class="form-control" type="date" id="manual-sample-date">
              </div>
              <div class="col-6">
                <label class="form-label" for="manual-received-date">Fecha de recepción</label>
                <input class="form-control" type="date" id="manual-received-date">
              </div>
              <div class="col-12">
                <label class="form-label" for="manual-report-notes">Notas del informe</label>
                <textarea class="form-control" id="manual-report-notes" rows="2" placeholder="Opcional"></textarea>
              </div>
            </div>
          </div>
        </div>

        <div class="card-soft">
          <div class="card-header">
            <h2 class="section-title">2. Normativa aplicable</h2>
            <p class="section-sub">Los límites provienen únicamente de la base normativa verificada.</p>
          </div>
          <div class="card-body">
            <div class="d-grid gap-2" id="manual-normative-cards">${normativeCards(normatives, selectedNormativeId)}</div>

            <div class="mt-3 d-none" id="manual-subcategory-wrap">
              <label class="form-label" for="manual-subcategory">Subcategoría / ECA aplicable *</label>
              <select class="form-select" id="manual-subcategory"></select>
              <div class="form-text">El D.S. 004-2017-MINAM exige seleccionar el tipo de cuerpo de agua.</div>
            </div>

            <div class="mt-3">
              <label class="form-label" for="manual-condition">Condición normativa</label>
              <select class="form-select" id="manual-condition"><option value="">Automática / no aplica</option></select>
              <div class="form-text">Para límites condicionados (por ejemplo, exposición a nitritos o cloro residual).</div>
            </div>

            <div class="mt-3" id="manual-context-wrap">
              <div class="d-flex justify-content-between align-items-center mb-2">
                <span class="form-label mb-0">Contexto para reglas especiales</span>
                <span class="badge-status badge-neutral">Amoniaco ECA</span>
              </div>
              <div class="row g-2">
                <div class="col-4">
                  <label class="form-label small" for="manual-context-ph">pH</label>
                  <input class="form-control form-control-sm" id="manual-context-ph" type="number" step="0.1" placeholder="7.4">
                </div>
                <div class="col-4">
                  <label class="form-label small" for="manual-context-temp">Temp. °C</label>
                  <input class="form-control form-control-sm" id="manual-context-temp" type="number" step="0.1" placeholder="20">
                </div>
                <div class="col-4">
                  <label class="form-label small" for="manual-context-sal">Salinidad</label>
                  <input class="form-control form-control-sm" id="manual-context-sal" type="number" step="0.1" placeholder="g/kg">
                </div>
              </div>
              <div class="form-text">Si faltan datos requeridos, el resultado se marca NO EVALUABLE.</div>
            </div>

            <div class="mt-3">
              <label class="form-label" for="manual-notes">Notas del análisis</label>
              <textarea class="form-control" id="manual-notes" rows="2" placeholder="Opcional"></textarea>
            </div>

            <div id="manual-error" class="alert alert-danger-soft d-none mt-3 mb-0"></div>

            <button class="btn btn-primary w-100 mt-3" type="button" id="manual-run">
              <i class="bi bi-play-circle me-1"></i>Ejecutar comparación
            </button>
          </div>
        </div>
      </div>

      <div class="col-xl-8">
        <div class="card-soft mb-3">
          <div class="card-header d-flex flex-wrap justify-content-between align-items-start gap-2">
            <div>
              <h2 class="section-title">3. Resultados ingresados</h2>
              <p class="section-sub">Agregue, edite o elimine filas. Los parámetros normativos no ingresados se mostrarán como «NO SE ENCUENTRA EN EL INFORME», sin valor asignado.</p>
            </div>
            <div class="d-flex flex-wrap gap-2">
              <button class="btn btn-sm btn-outline-primary" type="button" id="manual-load-norm"><i class="bi bi-list-check me-1"></i>Cargar parámetros de la norma</button>
              <button class="btn btn-sm btn-outline-secondary" type="button" id="manual-add-row"><i class="bi bi-plus-lg me-1"></i>Agregar fila</button>
            </div>
          </div>
          <div class="card-body">
            ${parameterDatalist()}
            ${unitDatalist()}
            <div id="manual-rows"></div>
          </div>
        </div>

        <div id="manual-result">
          <div class="card-soft h-100">
            <div class="card-body">
              ${emptyState(
                'bi-columns-gap',
                'Listo para comparar',
                'Complete los datos y ejecute la comparación. Aquí verá el resumen, la tabla comparativa de ocho columnas y las exportaciones.',
              )}
            </div>
          </div>
        </div>
      </div>
    </div>`;

  let currentNormative = normatives.find((item) => Number(item.id) === Number(selectedNormativeId));

  const rowsBox = document.getElementById('manual-rows');
  const rerenderRows = () => {
    rowsBox.innerHTML = rowsTable(rows);
  };

  async function loadConditions() {
    const subcategoryId = document.getElementById('manual-subcategory').value;
    const conditionSelect = document.getElementById('manual-condition');
    const query = subcategoryId ? `?subcategory_id=${encodeURIComponent(subcategoryId)}` : '';
    try {
      const data = await api(`/normatives/${currentNormative.id}/conditions${query}`);
      conditionSelect.innerHTML = `<option value="">Automática / no aplica</option>${(data.conditions || []).map((condition) => `
        <option value="${escapeHtml(condition)}">${escapeHtml(condition)}</option>`).join('')}`;
    } catch {
      conditionSelect.innerHTML = '<option value="">Automática / no aplica</option>';
    }
  }

  function applyNormative(normativeId) {
    currentNormative = normatives.find((item) => Number(item.id) === Number(normativeId));
    container.querySelectorAll('#manual-normative-cards .standard-card').forEach((card) => {
      const radio = card.querySelector('input[name="manual_normative_id"]');
      card.classList.toggle('border-primary', radio.checked);
    });
    const subWrap = document.getElementById('manual-subcategory-wrap');
    const subSelect = document.getElementById('manual-subcategory');
    if (isDs004(currentNormative)) {
      subWrap.classList.remove('d-none');
      subSelect.innerHTML = `<option value="">Seleccione una subcategoría…</option>${subcategoryOptions(currentNormative)}`;
    } else {
      subWrap.classList.add('d-none');
      subSelect.innerHTML = `<option value="">Toda la norma</option>${subcategoryOptions(currentNormative)}`;
    }
    const salinity = document.getElementById('manual-context-sal');
    salinity.disabled = !isDs004(currentNormative);
    salinity.parentElement.classList.toggle('opacity-50', !isDs004(currentNormative));
    loadConditions();
  }

  applyNormative(selectedNormativeId);
  rerenderRows();

  container.querySelectorAll('input[name="manual_normative_id"]').forEach((radio) => {
    radio.addEventListener('change', () => applyNormative(radio.value));
  });
  document.getElementById('manual-subcategory')?.addEventListener('change', loadConditions);

  rowsBox.addEventListener('input', (event) => {
    const target = event.target;
    if (!target.dataset || target.dataset.row === undefined) return;
    const index = Number(target.dataset.row);
    const field = target.dataset.field;
    if (!rows[index] || !field) return;
    rows[index][field] = target.value;
    if (field === 'parameter_name' && !rows[index].unit) {
      const unit = parameterUnit(target.value);
      if (unit) {
        rows[index].unit = unit;
        const unitInput = rowsBox.querySelector(`[data-row="${index}"][data-field="unit"]`);
        if (unitInput) unitInput.value = unit;
      }
    }
  });

  rowsBox.addEventListener('click', (event) => {
    const button = event.target.closest('[data-remove-row]');
    if (!button) return;
    rows.splice(Number(button.dataset.removeRow), 1);
    rerenderRows();
  });

  document.getElementById('manual-add-row')?.addEventListener('click', () => {
    rows.push({ parameter_name: '', value_text: '', unit: '', method: '' });
    rerenderRows();
    const input = rowsBox.querySelector(`[data-row="${rows.length - 1}"][data-field="parameter_name"]`);
    input?.focus();
  });

  document.getElementById('manual-load-norm')?.addEventListener('click', async (event) => {
    const button = event.currentTarget;
    const subcategoryId = document.getElementById('manual-subcategory').value;
    const condition = document.getElementById('manual-condition').value;
    setBusy(button, true, 'Cargando…');
    try {
      const query = new URLSearchParams();
      if (subcategoryId) query.set('subcategory_id', subcategoryId);
      query.set('limit', '2000');
      const limits = await api(`/normatives/${currentNormative.id}/limits?${query.toString()}`);
      const existing = new Set(rows.map((row) => String(row.parameter_name || '').toLowerCase()));
      let added = 0;
      const byKey = new Map();
      limits.forEach((limit) => {
        if (!byKey.has(limit.parameter_key)) byKey.set(limit.parameter_key, []);
        byKey.get(limit.parameter_key).push(limit);
      });
      byKey.forEach((items) => {
        const selected = items.find((item) => item.condition && item.condition === condition) || items[0];
        if (!selected) return;
        const name = selected.parameter_name;
        if (existing.has(String(name).toLowerCase())) return;
        existing.add(String(name).toLowerCase());
        rows.push({
          parameter_name: name,
          value_text: '',
          unit: selected.unit || parameterUnit(name),
          method: '',
        });
        added += 1;
      });
      rerenderRows();
      toast(
        added
          ? `${added} parámetro(s) agregados con su unidad. Complete los resultados; las filas vacías no se enviarán y quedarán como «NO SE ENCUENTRA EN EL INFORME».`
          : 'Los parámetros de la norma ya están en la tabla.',
        'info',
      );
    } catch (error) {
      toast(error.message, 'danger');
    } finally {
      setBusy(button, false);
    }
  });

  document.getElementById('manual-run')?.addEventListener('click', async (event) => {
    const button = event.currentTarget;
    const errorBox = document.getElementById('manual-error');
    errorBox.classList.add('d-none');
    const sampleCode = document.getElementById('manual-sample').value.trim();
    const reportName = document.getElementById('manual-report-name').value.trim();
    const subcategoryId = document.getElementById('manual-subcategory').value;
    const condition = document.getElementById('manual-condition').value;

    if (!sampleCode) {
      errorBox.textContent = 'Ingrese el código de muestra.';
      errorBox.classList.remove('d-none');
      return;
    }
    if (!reportName) {
      errorBox.textContent = 'Ingrese el nombre del informe.';
      errorBox.classList.remove('d-none');
      return;
    }
    if (isDs004(currentNormative) && !subcategoryId) {
      errorBox.textContent = 'Para el D.S. 004-2017-MINAM debe seleccionar una subcategoría (A1, A2, A3, B1, B2, C1-C4, D1, D2 o E1-E3).';
      errorBox.classList.remove('d-none');
      return;
    }
    const results = rows
      .filter((row) => String(row.parameter_name || '').trim() && String(row.value_text || '').trim())
      .map((row) => ({
        raw_parameter: String(row.parameter_name).trim(),
        parameter_name: String(row.parameter_name).trim(),
        value_text: String(row.value_text).trim(),
        unit: String(row.unit || '').trim() || null,
        method: String(row.method || '').trim() || null,
      }));
    if (!results.length) {
      errorBox.textContent = 'Ingrese al menos un parámetro con su resultado. Los parámetros faltantes se marcarán automáticamente como «NO SE ENCUENTRA EN EL INFORME».';
      errorBox.classList.remove('d-none');
      return;
    }

    const context = {};
    const ph = document.getElementById('manual-context-ph').value;
    const temp = document.getElementById('manual-context-temp').value;
    const salinity = document.getElementById('manual-context-sal').value;
    if (ph) context.ph = Number(ph);
    if (temp) context.temperatura = Number(temp);
    if (salinity && isDs004(currentNormative)) context.salinidad = Number(salinity);

    setBusy(button, true, 'Comparando…');
    try {
      const analysis = await api('/analyses/manual', {
        method: 'POST',
        body: {
          normative_id: Number(currentNormative.id),
          subcategory_id: subcategoryId ? Number(subcategoryId) : null,
          condition: condition || null,
          context,
          notes: document.getElementById('manual-notes').value.trim() || null,
          sample_code: sampleCode,
          report_name: reportName,
          laboratory: document.getElementById('manual-lab').value.trim() || null,
          sample_date: document.getElementById('manual-sample-date').value || null,
          received_date: document.getElementById('manual-received-date').value || null,
          report_notes: document.getElementById('manual-report-notes').value.trim() || null,
          results,
        },
      });
      renderAnalysisResult(analysis);
      toast('Comparación manual ejecutada correctamente.', 'success');
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.classList.remove('d-none');
    } finally {
      setBusy(button, false);
    }
  });
}
