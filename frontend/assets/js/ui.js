export function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

export function qs(selector, root = document) {
  return root.querySelector(selector);
}

export function qsa(selector, root = document) {
  return Array.from(root.querySelectorAll(selector));
}

export function formatDate(value) {
  if (!value) return '—';
  const text = String(value).slice(0, 10);
  const [year, month, day] = text.split('-').map(Number);
  if (!year || !month || !day) return escapeHtml(value);
  return new Date(year, month - 1, day).toLocaleDateString('es-PE', {
    day: '2-digit', month: 'short', year: 'numeric',
  });
}

export function formatDateTime(value) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return escapeHtml(value);
  return date.toLocaleString('es-PE', {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
  });
}

export function formatNumber(value, digits = 4) {
  if (value === null || value === undefined || value === '') return '—';
  const number = Number(value);
  if (Number.isNaN(number)) return escapeHtml(value);
  if (Number.isInteger(number)) return number.toLocaleString('es-PE');
  return number.toLocaleString('es-PE', { maximumFractionDigits: digits });
}

export function statusBadge(status) {
  const value = String(status || '').toUpperCase();
  if (value === 'CUMPLE') return '<span class="badge-status badge-cumple"><i class="bi bi-check-circle-fill"></i> CUMPLE</span>';
  if (value === 'NO CUMPLE') return '<span class="badge-status badge-no-cumple"><i class="bi bi-x-circle-fill"></i> NO CUMPLE</span>';
  if (value === 'NO EVALUABLE') return '<span class="badge-status badge-no-evaluable"><i class="bi bi-exclamation-triangle-fill"></i> NO EVALUABLE</span>';
  if (value === 'NO SE ENCUENTRA EN EL INFORME') return '<span class="badge-status badge-not-found"><i class="bi bi-search"></i> NO SE ENCUENTRA EN EL INFORME</span>';
  return `<span class="badge-status badge-neutral">${escapeHtml(status || '—')}</span>`;
}

export function loading(container, text = 'Cargando información…') {
  container.innerHTML = `
    <div class="text-center py-5 text-muted">
      <div class="spinner-border text-primary mb-3" role="status"></div>
      <div class="small">${escapeHtml(text)}</div>
    </div>`;
}

export function emptyState(icon, title, text, actionHtml = '') {
  return `
    <div class="empty-state">
      <div class="icon"><i class="bi ${icon}"></i></div>
      <h3>${escapeHtml(title)}</h3>
      <p>${escapeHtml(text)}</p>
      ${actionHtml ? `<div class="mt-3">${actionHtml}</div>` : ''}
    </div>`;
}

export function toast(message, type = 'success') {
  const container = document.getElementById('toast-container');
  if (!container) return;
  const icons = {
    success: 'bi-check-circle-fill text-success',
    danger: 'bi-x-circle-fill text-danger',
    warning: 'bi-exclamation-triangle-fill text-warning',
    info: 'bi-info-circle-fill text-primary',
  };
  const wrapper = document.createElement('div');
  wrapper.innerHTML = `
    <div class="toast align-items-center" role="alert" aria-live="assertive" aria-atomic="true">
      <div class="d-flex">
        <div class="toast-body d-flex gap-2 align-items-start">
          <i class="bi ${icons[type] || icons.info}"></i>
          <span>${escapeHtml(message)}</span>
        </div>
        <button type="button" class="btn-close me-2 m-auto" data-bs-dismiss="toast" aria-label="Cerrar"></button>
      </div>
    </div>`;
  const element = wrapper.firstElementChild;
  container.appendChild(element);
  const instance = new bootstrap.Toast(element, { delay: 4200 });
  element.addEventListener('hidden.bs.toast', () => element.remove());
  instance.show();
}

export function showModal({ title, body, footer = '', size = 'modal-lg' }) {
  const root = document.getElementById('modal-root');
  root.innerHTML = `
    <div class="modal fade" tabindex="-1" aria-hidden="true">
      <div class="modal-dialog ${size} modal-dialog-scrollable">
        <div class="modal-content">
          <div class="modal-header">
            <h5 class="modal-title">${escapeHtml(title)}</h5>
            <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Cerrar"></button>
          </div>
          <div class="modal-body">${body}</div>
          ${footer ? `<div class="modal-footer">${footer}</div>` : ''}
        </div>
      </div>
    </div>`;
  const element = root.querySelector('.modal');
  const instance = new bootstrap.Modal(element, { backdrop: 'static' });
  element.addEventListener('hidden.bs.modal', () => { root.innerHTML = ''; });
  instance.show();
  return {
    element,
    close: () => instance.hide(),
  };
}

export function confirmAction(message, { title = 'Confirmar acción', confirmText = 'Confirmar', danger = true } = {}) {
  return new Promise((resolve) => {
    const modal = showModal({
      title,
      size: 'modal-md',
      body: `<p class="mb-0 text-secondary">${escapeHtml(message)}</p>`,
      footer: `
        <button type="button" class="btn btn-light" data-bs-dismiss="modal">Cancelar</button>
        <button type="button" class="btn ${danger ? 'btn-danger' : 'btn-primary'}" id="confirm-action-btn">${escapeHtml(confirmText)}</button>`,
    });
    let resolved = false;
    modal.element.querySelector('#confirm-action-btn').addEventListener('click', () => {
      resolved = true;
      modal.close();
      resolve(true);
    });
    modal.element.addEventListener('hidden.bs.modal', () => {
      if (!resolved) resolve(false);
    });
  });
}

export function setBusy(button, busy, label = 'Procesando…') {
  if (!button) return;
  if (busy) {
    button.dataset.originalHtml = button.innerHTML;
    button.disabled = true;
    button.innerHTML = `<span class="spinner-border spinner-border-sm me-2"></span>${escapeHtml(label)}`;
  } else {
    button.disabled = false;
    if (button.dataset.originalHtml) button.innerHTML = button.dataset.originalHtml;
  }
}

export function debounce(fn, wait = 250) {
  let timeout;
  return (...args) => {
    clearTimeout(timeout);
    timeout = setTimeout(() => fn(...args), wait);
  };
}

export function parseHash() {
  const raw = window.location.hash.replace(/^#\/?/, '') || 'dashboard';
  const [path, queryString] = raw.split('?');
  const params = new URLSearchParams(queryString || '');
  return { view: path || 'dashboard', params };
}

export function navigate(view, params = {}) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') query.set(key, value);
  });
  const suffix = query.toString() ? `?${query.toString()}` : '';
  window.location.hash = `#/${view}${suffix}`;
}

export function downloadJson(filename, data) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 3000);
}
