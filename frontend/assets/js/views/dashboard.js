import { api } from '../api.js';
import { state } from '../state.js';
import {
  emptyState,
  escapeHtml,
  formatDate,
  formatDateTime,
  formatNumber,
  navigate,
  statusBadge,
} from '../ui.js';

function kpiCard({ icon, label, value, meta, color, tint }) {
  return `
    <div class="kpi-card" style="--kpi-color:${color};--kpi-tint:${tint};">
      <div class="kpi-icon"><i class="bi ${icon}"></i></div>
      <div class="kpi-value">${escapeHtml(value)}</div>
      <div class="kpi-label">${escapeHtml(label)}</div>
      ${meta ? `<div class="kpi-meta">${meta}</div>` : ''}
    </div>`;
}

function monthLabel(key) {
  const [year, month] = String(key).split('-').map(Number);
  if (!year || !month) return key;
  return new Date(year, month - 1, 1).toLocaleDateString('es-PE', { month: 'short', year: '2-digit' });
}

function renderComplianceChart(summary) {
  const canvas = document.getElementById('chart-compliance');
  if (!canvas || typeof Chart === 'undefined') return;
  const distribution = summary.status_distribution || {};
  const chart = new Chart(canvas, {
    type: 'doughnut',
    data: {
      labels: ['Cumple', 'No cumple', 'No evaluable', 'No en el informe'],
      datasets: [{
        data: [
          distribution['CUMPLE'] || 0,
          distribution['NO CUMPLE'] || 0,
          distribution['NO EVALUABLE'] || 0,
          distribution['NO SE ENCUENTRA EN EL INFORME'] || 0,
        ],
        backgroundColor: ['#198754', '#dc3545', '#d97706', '#6c757d'],
        borderWidth: 0,
        hoverOffset: 6,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: '68%',
      plugins: {
        legend: { position: 'bottom', labels: { boxWidth: 10, usePointStyle: true, font: { size: 11 } } },
      },
    },
  });
  state.charts.push(chart);
}

function renderTrendChart(summary) {
  const canvas = document.getElementById('chart-trend');
  if (!canvas || typeof Chart === 'undefined') return;
  const trend = summary.monthly_trend || [];
  const chart = new Chart(canvas, {
    type: 'line',
    data: {
      labels: trend.map((item) => monthLabel(item.month)),
      datasets: [
        {
          label: 'Cumplimiento (%)',
          data: trend.map((item) => item.compliance),
          borderColor: '#0b5ed7',
          backgroundColor: 'rgba(11,94,215,.12)',
          fill: true,
          tension: 0.35,
          pointRadius: 3,
          yAxisID: 'y',
        },
        {
          label: 'Análisis',
          data: trend.map((item) => item.analyses),
          borderColor: '#18b7d7',
          backgroundColor: 'transparent',
          borderDash: [5, 4],
          tension: 0.35,
          pointRadius: 2,
          yAxisID: 'y1',
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, usePointStyle: true, font: { size: 11 } } } },
      scales: {
        y: { beginAtZero: true, max: 100, ticks: { callback: (value) => `${value}%`, font: { size: 10 } }, grid: { color: '#eef2f7' } },
        y1: { beginAtZero: true, position: 'right', ticks: { precision: 0, font: { size: 10 } }, grid: { display: false } },
        x: { grid: { display: false }, ticks: { font: { size: 10 } } },
      },
    },
  });
  state.charts.push(chart);
}

function analysesTable(items) {
  if (!items.length) {
    return emptyState('bi-columns-gap', 'Sin análisis todavía', 'Ejecute una comparación para ver aquí sus resultados.');
  }
  return `
    <div class="table-responsive">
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
          ${items.map((item) => `
            <tr>
              <td>
                <div class="fw-bold">${escapeHtml(item.report?.sample_code || '—')}</div>
                <div class="list-sub">${escapeHtml(item.report?.report_name || '')}</div>
              </td>
              <td>
                <div class="fw-semibold">${escapeHtml(item.normative_label || '—')}</div>
                <div class="list-sub">${escapeHtml(item.subcategory_label || '')}</div>
              </td>
              <td>${statusBadge(item.status)}</td>
              <td class="text-end fw-bold">${formatNumber(item.compliance_percentage, 2)}%</td>
              <td class="text-muted small">${formatDateTime(item.created_at)}</td>
              <td class="text-end">
                <a class="btn btn-sm btn-outline-primary" href="#/comparacion?id=${item.id}">Ver</a>
              </td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

function reportsList(items) {
  if (!items.length) {
    return emptyState('bi-file-earmark-text', 'Sin informes cargados', 'Cargue un informe PDF, Excel o CSV para comenzar.');
  }
  return `
    <ul class="list-clean">
      ${items.map((item) => `
        <li class="d-flex justify-content-between gap-3">
          <div class="min-w-0">
            <div class="list-main text-truncate">${escapeHtml(item.sample_code)}</div>
            <div class="list-sub text-truncate">${escapeHtml(item.report_name)}</div>
          </div>
          <div class="text-end">
            <div class="small fw-semibold">${item.results_count} resultados</div>
            <div class="list-sub">${formatDate(item.sample_date || item.created_at)}</div>
          </div>
        </li>`).join('')}
    </ul>`;
}

function topNonCompliant(items) {
  if (!items.length) {
    return `<div class="text-muted small py-3">No hay parámetros con incumplimientos registrados.</div>`;
  }
  const max = Math.max(...items.map((item) => item.count), 1);
  return `
    <div class="d-grid gap-3">
      ${items.map((item) => `
        <div>
          <div class="d-flex justify-content-between small mb-1">
            <span class="fw-semibold text-truncate me-2">${escapeHtml(item.parameter)}</span>
            <span class="text-muted">${item.count}</span>
          </div>
          <div class="progress" style="height:6px;">
            <div class="progress-bar bg-danger" style="width:${(item.count / max) * 100}%"></div>
          </div>
        </div>`).join('')}
    </div>`;
}

function standardsCards(items) {
  return items.map((item) => `
    <div class="col-md-6">
      <div class="standard-card">
        <div class="code">${escapeHtml(item.code)}</div>
        <h4>${escapeHtml(item.short_name)}</h4>
        <p class="mb-2">${escapeHtml(item.scope)}</p>
        <div class="d-flex gap-3 small text-muted">
          <span><i class="bi bi-list-check me-1"></i>${formatNumber(item.limits_count)} límites</span>
          <span><i class="bi bi-columns-gap me-1"></i>${formatNumber(item.analyses_count)} análisis</span>
        </div>
        <a class="btn btn-sm btn-outline-primary mt-3" href="#/normativa?id=${item.id}">Explorar base normativa</a>
      </div>
    </div>`).join('');
}

export async function renderDashboard(container) {
  const summary = await api('/dashboard/summary');
  const counts = summary.counts || {};
  const compliance = summary.compliance || {};

  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Panel de control</h1>
        <p>Resumen operativo de informes, análisis y cumplimiento normativo.</p>
      </div>
      <div class="actions">
        <a class="btn btn-outline-primary btn-sm" href="#/analisis-manual"><i class="bi bi-pencil-square me-1"></i>Análisis manual</a>
        <a class="btn btn-primary btn-sm" href="#/analisis-ia"><i class="bi bi-stars me-1"></i>Análisis con IA</a>
      </div>
    </div>

    <div class="kpi-grid">
      ${kpiCard({
        icon: 'bi-file-earmark-text', label: 'Informes registrados', value: formatNumber(counts.reports || 0),
        meta: `${formatNumber(counts.pending_review || 0)} resultados por revisar`,
        color: '#0b5ed7', tint: '#eaf2ff',
      })}
      ${kpiCard({
        icon: 'bi-columns-gap', label: 'Análisis ejecutados', value: formatNumber(counts.analyses || 0),
        meta: `${formatNumber(counts.normatives || 0)} normativas disponibles`,
        color: '#0f766e', tint: '#e6f7f4',
      })}
      ${kpiCard({
        icon: 'bi-shield-check', label: 'Cumplimiento global', value: `${formatNumber(compliance.percentage || 0, 1)}%`,
        meta: `${formatNumber(compliance.compliant || 0)} de ${formatNumber((compliance.compliant || 0) + (compliance.non_compliant || 0))} evaluados`,
        color: '#198754', tint: '#e4f5ea',
      })}
      ${kpiCard({
        icon: 'bi-exclamation-triangle', label: 'Resultados no conformes', value: formatNumber(compliance.non_compliant || 0),
        meta: `${formatNumber(compliance.not_evaluable || 0)} no evaluables`,
        color: '#dc3545', tint: '#fdecee',
      })}
    </div>

    <div class="row g-3 mb-3">
      <div class="col-lg-5">
        <div class="card-soft h-100">
          <div class="card-header d-flex justify-content-between align-items-center">
            <div>
              <h2 class="section-title">Distribución de resultados</h2>
              <p class="section-sub">Todos los análisis registrados</p>
            </div>
            <i class="bi bi-pie-chart text-primary"></i>
          </div>
          <div class="card-body">
            <div class="chart-wrap"><canvas id="chart-compliance"></canvas></div>
          </div>
        </div>
      </div>
      <div class="col-lg-7">
        <div class="card-soft h-100">
          <div class="card-header d-flex justify-content-between align-items-center">
            <div>
              <h2 class="section-title">Tendencia de cumplimiento</h2>
              <p class="section-sub">Últimos seis meses</p>
            </div>
            <i class="bi bi-graph-up-arrow text-primary"></i>
          </div>
          <div class="card-body">
            <div class="chart-wrap"><canvas id="chart-trend"></canvas></div>
          </div>
        </div>
      </div>
    </div>

    <div class="row g-3 mb-3">
      <div class="col-lg-8">
        <div class="card-soft h-100">
          <div class="card-header d-flex justify-content-between align-items-center">
            <div>
              <h2 class="section-title">Análisis recientes</h2>
              <p class="section-sub">Últimas comparaciones normativas ejecutadas</p>
            </div>
            <a class="btn btn-sm btn-outline-primary" href="#/comparacion">Ver todos</a>
          </div>
          <div class="card-body p-0">${analysesTable(summary.recent_analyses || [])}</div>
        </div>
      </div>
      <div class="col-lg-4">
        <div class="card-soft h-100">
          <div class="card-header">
            <h2 class="section-title">Parámetros con incumplimientos</h2>
            <p class="section-sub">Frecuencia histórica</p>
          </div>
          <div class="card-body">${topNonCompliant(summary.top_non_compliant || [])}</div>
        </div>
      </div>
    </div>

    <div class="row g-3 mb-3">
      <div class="col-lg-5">
        <div class="card-soft h-100">
          <div class="card-header d-flex justify-content-between align-items-center">
            <div>
              <h2 class="section-title">Informes recientes</h2>
              <p class="section-sub">Últimos ingresos al sistema</p>
            </div>
            <a class="btn btn-sm btn-outline-primary" href="#/historial">Historial</a>
          </div>
          <div class="card-body">${reportsList(summary.recent_reports || [])}</div>
        </div>
      </div>
      <div class="col-lg-7">
        <div class="card-soft h-100">
          <div class="card-header">
            <h2 class="section-title">Normativa disponible</h2>
            <p class="section-sub">Dos marcos normativos independientes y trazables</p>
          </div>
          <div class="card-body">
            <div class="row g-3">${standardsCards(summary.standards || [])}</div>
          </div>
        </div>
      </div>
    </div>

    <div class="alert alert-soft d-flex gap-2 align-items-start mb-0">
      <i class="bi bi-info-circle-fill mt-1"></i>
      <div>
        <strong>Nota técnica:</strong> el D.S. 031-2010-SA evalúa agua de consumo humano y el D.S. 004-2017-MINAM
        establece ECA para cuerpos de agua. AQUA NORM nunca mezcla ambos marcos en una misma comparación.
      </div>
    </div>`;

  renderComplianceChart(summary);
  renderTrendChart(summary);
}
