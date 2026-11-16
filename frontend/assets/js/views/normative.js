import { api } from '../api.js';
import { ensureNormatives, isAdmin, state } from '../state.js';
import {
  confirmAction,
  debounce,
  emptyState,
  escapeHtml,
  formatNumber,
  setBusy,
  showModal,
  toast,
} from '../ui.js';

const OPERATORS = [
  { value: 'lte', label: '≤ máximo' },
  { value: 'lt', label: '< máximo' },
  { value: 'gte', label: '≥ mínimo' },
  { value: 'gt', label: '> mínimo' },
  { value: 'range', label: 'Rango mín–máx' },
  { value: 'eq', label: 'Igual / cualitativo' },
  { value: 'absence', label: 'Ausencia' },
  { value: 'presence', label: 'Presencia' },
  { value: 'variation', label: 'Variación' },
  { value: 'special', label: 'Regla especial' },
];

const SPECIAL_RULES = [
  { value: '', label: 'Ninguna' },
  { value: 'ammonia_eca_freshwater', label: 'Amoniaco ECA · agua dulce (Tabla N° 1)' },
  { value: 'ammonia_eca_marine', label: 'Amoniaco ECA · marino (Tabla N° 2)' },
];

const BASIS = [
  { value: '', label: 'Sin base' },
  { value: 'ion', label: 'Como ion' },
  { value: 'n', label: 'Como N' },
  { value: 'nh3', label: 'Como NH3' },
  { value: 'no3', label: 'Como NO3' },
  { value: 'no2', label: 'Como NO2' },
  { value: 'p', label: 'Como P' },
];

let normatives = [];
let selectedNormativeId = null;
let selectedSubId = null;
let searchTerm = '';
let conditionFilter = '';
let limits = [];

function currentNormative() {
  return normatives.find((item) => Number(item.id) === Number(selectedNormativeId));
}

function fmt(value) {
  if (value === null || value === undefined || value === '') return '—';
  const number = Number(value);
  if (Number.isNaN(number)) return escapeHtml(value);
  if (Math.abs(number) >= 1000) return number.toLocaleString('es-PE', { maximumFractionDigits: 2 });
  if (Math.abs(number) >= 1) return number.toLocaleString('es-PE', { maximumFractionDigits: 4 });
  return number.toLocaleString('es-PE', { maximumFractionDigits: 6 });
}

function limitValue(limit) {
  const unit = limit.unit && limit.unit !== '—' ? ` ${limit.unit}` : '';
  switch (limit.operator) {
    case 'lte': return `≤ ${fmt(limit.limit_max)}${unit}`;
    case 'lt': return `< ${fmt(limit.limit_max)}${unit}`;
    case 'gte': return `≥ ${fmt(limit.limit_min)}${unit}`;
    case 'gt': return `> ${fmt(limit.limit_min)}${unit}`;
    case 'range': return `${fmt(limit.limit_min)} – ${fmt(limit.limit_max)}${unit}`;
    case 'eq': return limit.value_text || `= ${fmt(limit.limit_max)}${unit}`;
    case 'absence': return limit.value_text || 'Ausencia';
    case 'presence': return limit.value_text || 'Presencia';
    case 'variation': return `Δ ≤ ${fmt(limit.limit_max)}${unit}`;
    case 'special': return 'Según tabla normativa';
    default: return limit.value_text || limit.operator;
  }
}

function options(items, selected) {
  return items.map((item) => `
    <option value="${escapeHtml(item.value)}" ${item.value === (selected || '') ? 'selected' : ''}>${escapeHtml(item.label)}</option>`).join('');
}

function renderTabs() {
  const box = document.getElementById('normative-tabs');
  if (!box) return;
  box.innerHTML = normatives.map((normative) => `
    <button type="button" class="filter-pill ${Number(normative.id) === Number(selectedNormativeId) ? 'active' : ''}" data-normative-id="${normative.id}">
      ${escapeHtml(normative.short_name)}
    </button>`).join('');
  box.querySelectorAll('[data-normative-id]').forEach((button) => {
    button.addEventListener('click', () => {
      selectedNormativeId = Number(button.dataset.normativeId);
      selectedSubId = null;
      searchTerm = '';
      conditionFilter = '';
      const search = document.getElementById('limit-search');
      if (search) search.value = '';
      renderTabs();
      renderTree();
      loadConditions();
      loadLimits();
      renderSummary();
    });
  });
}

function renderSummary() {
  const box = document.getElementById('normative-summary');
  const normative = currentNormative();
  if (!box || !normative) return;
  box.innerHTML = `
    <div class="meta-grid mb-0">
      <div class="meta-item"><div class="k">Código</div><div class="v">${escapeHtml(normative.code)}</div></div>
      <div class="meta-item"><div class="k">Autoridad</div><div class="v">${escapeHtml(normative.authority)}</div></div>
      <div class="meta-item"><div class="k">Versión</div><div class="v">${escapeHtml(normative.version)}</div></div>
      <div class="meta-item"><div class="k">Límites</div><div class="v">${formatNumber(normative.limits_count)}</div></div>
      <div class="meta-item"><div class="k">Categorías</div><div class="v">${formatNumber((normative.categories || []).length)}</div></div>
      <div class="meta-item"><div class="k">Alcance</div><div class="v small">${escapeHtml(normative.scope)}</div></div>
    </div>`;
}

function subItem(subcategory, active) {
  return `
    <div class="norm-sub-item ${active ? 'active' : ''}" data-sub-id="${subcategory.id}">
      <span class="min-w-0">
        <span class="d-block fw-semibold text-truncate">${escapeHtml(subcategory.code)} · ${escapeHtml(subcategory.name)}</span>
      </span>
      <span class="d-flex align-items-center gap-2">
        <span class="count">${formatNumber(subcategory.limits_count)}</span>
        ${isAdmin() ? `
          <button class="btn btn-sm btn-link p-0 text-secondary" type="button" data-action="edit-sub" data-sub-id="${subcategory.id}" title="Editar subcategoría"><i class="bi bi-pencil"></i></button>
          <button class="btn btn-sm btn-link p-0 text-danger" type="button" data-action="delete-sub" data-sub-id="${subcategory.id}" title="Eliminar subcategoría"><i class="bi bi-trash"></i></button>` : ''}
      </span>
    </div>`;
}

function renderTree() {
  const box = document.getElementById('norm-tree');
  const normative = currentNormative();
  if (!box || !normative) return;
  const categories = normative.categories || [];
  box.innerHTML = `
    <div class="norm-sub-item ${selectedSubId === null ? 'active' : ''}" data-sub-id="">
      <span class="fw-bold">Toda la norma</span>
      <span class="count">${formatNumber(normative.limits_count)}</span>
    </div>
    ${categories.map((category) => `
      <div class="norm-category">
        <div class="norm-category-head">
          <span class="min-w-0">
            <span class="d-block text-truncate">${escapeHtml(category.code)} · ${escapeHtml(category.name)}</span>
            ${category.description ? `<span class="d-block fw-normal text-muted small">${escapeHtml(category.description)}</span>` : ''}
          </span>
          ${isAdmin() ? `
            <span class="d-flex gap-1">
              <button class="btn btn-sm btn-link p-0 text-secondary" type="button" data-action="edit-category" data-category-id="${category.id}" title="Editar categoría"><i class="bi bi-pencil"></i></button>
              <button class="btn btn-sm btn-link p-0 text-danger" type="button" data-action="delete-category" data-category-id="${category.id}" title="Eliminar categoría"><i class="bi bi-trash"></i></button>
            </span>` : ''}
        </div>
        <div class="norm-sub-list">
          ${(category.subcategories || []).map((subcategory) => subItem(subcategory, Number(selectedSubId) === Number(subcategory.id))).join('') || '<div class="px-3 py-2 text-muted small">Sin subcategorías.</div>'}
        </div>
      </div>`).join('')}`;

  box.querySelectorAll('[data-sub-id]').forEach((item) => {
    item.addEventListener('click', (event) => {
      if (event.target.closest('[data-action]')) return;
      const raw = item.dataset.subId;
      selectedSubId = raw ? Number(raw) : null;
      conditionFilter = '';
      renderTree();
      loadConditions();
      loadLimits();
    });
  });
  box.querySelectorAll('[data-action]').forEach((button) => {
    button.addEventListener('click', (event) => {
      event.stopPropagation();
      const action = button.dataset.action;
      if (action === 'edit-category') openCategoryModal(Number(button.dataset.categoryId));
      if (action === 'delete-category') deleteCategory(Number(button.dataset.categoryId));
      if (action === 'edit-sub') openSubcategoryModal(Number(button.dataset.subId));
      if (action === 'delete-sub') deleteSubcategory(Number(button.dataset.subId));
    });
  });
}

async function loadConditions() {
  const select = document.getElementById('limit-condition');
  const normative = currentNormative();
  if (!select || !normative) return;
  try {
    const query = selectedSubId ? `?subcategory_id=${selectedSubId}` : '';
    const data = await api(`/normatives/${normative.id}/conditions${query}`);
    const conditions = data.conditions || [];
    select.innerHTML = `<option value="">Todas las condiciones</option>${conditions.map((condition) => `
      <option value="${escapeHtml(condition)}" ${condition === conditionFilter ? 'selected' : ''}>${escapeHtml(condition)}</option>`).join('')}`;
  } catch {
    select.innerHTML = '<option value="">Todas las condiciones</option>';
  }
}

function renderLimitsTable() {
  const box = document.getElementById('limits-table');
  if (!box) return;
  const normative = currentNormative();
  const subLabel = selectedSubId
    ? (() => {
      for (const category of normative.categories || []) {
        const found = (category.subcategories || []).find((sub) => Number(sub.id) === Number(selectedSubId));
        if (found) return `${found.code} · ${found.name}`;
      }
      return 'Subcategoría';
    })()
    : 'Toda la norma';

  if (!limits.length) {
    box.innerHTML = emptyState(
      'bi-journal-x',
      'Sin límites para mostrar',
      'Ajuste la búsqueda, la condición o seleccione otra subcategoría.',
    );
    return;
  }

  box.innerHTML = `
    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2">
      <div class="small text-muted">
        <strong>${escapeHtml(subLabel)}</strong> · ${formatNumber(limits.length)} límite(s) mostrados
      </div>
      ${isAdmin() ? `<button class="btn btn-sm btn-primary" type="button" id="new-limit"><i class="bi bi-plus-lg me-1"></i>Nuevo límite</button>` : ''}
    </div>
    <div class="table-responsive scroll-x">
      <table class="table table-aqua align-middle">
        <thead>
          <tr>
            <th>Parámetro</th>
            <th>Tipo</th>
            <th>Valor normativo</th>
            <th>Base</th>
            <th>Condición</th>
            <th>Anexo</th>
            <th>Estado</th>
            ${isAdmin() ? '<th></th>' : ''}
          </tr>
        </thead>
        <tbody>
          ${limits.map((limit) => `
            <tr>
              <td>
                <div class="fw-semibold">${escapeHtml(limit.parameter_name)}</div>
                <div class="list-sub"><span class="code-pill">${escapeHtml(limit.parameter_key)}</span></div>
              </td>
              <td class="small">${escapeHtml(limit.parameter_type || '—')}</td>
              <td class="fw-semibold">${escapeHtml(limitValue(limit))}</td>
              <td class="small">${escapeHtml(limit.basis || '—')}</td>
              <td class="small">${escapeHtml(limit.condition || '—')}</td>
              <td class="small">${escapeHtml(limit.annex || '—')}</td>
              <td>${limit.is_active ? '<span class="badge-status badge-cumple">Activo</span>' : '<span class="badge-status badge-neutral">Inactivo</span>'}</td>
              ${isAdmin() ? `
                <td class="text-end text-nowrap">
                  <button class="btn btn-sm btn-link p-0 me-2" type="button" data-edit-limit="${limit.id}" title="Editar"><i class="bi bi-pencil"></i></button>
                  <button class="btn btn-sm btn-link p-0 text-danger" type="button" data-delete-limit="${limit.id}" title="Eliminar"><i class="bi bi-trash"></i></button>
                </td>` : ''}
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;

  document.getElementById('new-limit')?.addEventListener('click', () => openLimitModal());
  box.querySelectorAll('[data-edit-limit]').forEach((button) => {
    button.addEventListener('click', () => {
      const limit = limits.find((item) => Number(item.id) === Number(button.dataset.editLimit));
      if (limit) openLimitModal(limit);
    });
  });
  box.querySelectorAll('[data-delete-limit]').forEach((button) => {
    button.addEventListener('click', () => deleteLimit(Number(button.dataset.deleteLimit)));
  });
}

async function loadLimits() {
  const normative = currentNormative();
  const box = document.getElementById('limits-table');
  if (!normative || !box) return;
  box.innerHTML = `<div class="text-center py-4 text-muted"><div class="spinner-border text-primary mb-2"></div><div class="small">Cargando límites…</div></div>`;
  const query = new URLSearchParams({ limit: '2000' });
  if (selectedSubId) query.set('subcategory_id', selectedSubId);
  if (searchTerm) query.set('search', searchTerm);
  if (conditionFilter) query.set('condition', conditionFilter);
  try {
    limits = await api(`/normatives/${normative.id}/limits?${query.toString()}`);
    renderLimitsTable();
  } catch (error) {
    box.innerHTML = `<div class="alert alert-danger-soft mb-0">${escapeHtml(error.message)}</div>`;
  }
}

async function reloadAll() {
  normatives = await ensureNormatives(true);
  const exists = normatives.some((item) => Number(item.id) === Number(selectedNormativeId));
  if (!exists) {
    selectedNormativeId = normatives[0]?.id || null;
    selectedSubId = null;
  }
  renderTabs();
  renderSummary();
  renderTree();
  await loadConditions();
  await loadLimits();
}

function openLimitModal(limit = null) {
  const normative = currentNormative();
  if (!normative) return;
  const editing = Boolean(limit);
  const modal = showModal({
    title: editing ? `Editar límite · ${limit.parameter_name}` : 'Nuevo límite normativo',
    size: 'modal-lg',
    body: `
      <form id="limit-form" novalidate>
        <div class="row g-3">
          <div class="col-md-8">
            <label class="form-label">Parámetro *</label>
            <input class="form-control" name="parameter_name" required value="${escapeHtml(limit?.parameter_name || '')}" placeholder="Ej. Nitratos">
          </div>
          <div class="col-md-4">
            <label class="form-label">Tipo</label>
            <input class="form-control" name="parameter_type" value="${escapeHtml(limit?.parameter_type || 'General')}">
          </div>
          <div class="col-md-4">
            <label class="form-label">Operador *</label>
            <select class="form-select" name="operator">${options(OPERATORS, limit?.operator || 'lte')}</select>
          </div>
          <div class="col-md-4">
            <label class="form-label">Valor mínimo</label>
            <input class="form-control" type="number" step="any" name="limit_min" value="${limit?.limit_min ?? ''}">
          </div>
          <div class="col-md-4">
            <label class="form-label">Valor máximo</label>
            <input class="form-control" type="number" step="any" name="limit_max" value="${limit?.limit_max ?? ''}">
          </div>
          <div class="col-md-4">
            <label class="form-label">Unidad</label>
            <input class="form-control" name="unit" value="${escapeHtml(limit?.unit || '')}" placeholder="mg/L">
          </div>
          <div class="col-md-4">
            <label class="form-label">Base de expresión</label>
            <select class="form-select" name="basis">${options(BASIS, limit?.basis || '')}</select>
          </div>
          <div class="col-md-4">
            <label class="form-label">Anexo / tabla</label>
            <input class="form-control" name="annex" value="${escapeHtml(limit?.annex || '')}" placeholder="Anexo III">
          </div>
          <div class="col-md-6">
            <label class="form-label">Condición</label>
            <input class="form-control" name="condition" value="${escapeHtml(limit?.condition || '')}" placeholder="Ej. Exposición corta">
          </div>
          <div class="col-md-6">
            <label class="form-label">Regla especial</label>
            <select class="form-select" name="special_rule">${options(SPECIAL_RULES, limit?.special_rule || '')}</select>
          </div>
          <div class="col-md-12">
            <label class="form-label">Texto normativo / valor cualitativo</label>
            <input class="form-control" name="value_text" value="${escapeHtml(limit?.value_text || '')}" placeholder="Ej. Ausencia, Aceptable, No visible">
          </div>
          <div class="col-md-12">
            <label class="form-label">Notas</label>
            <textarea class="form-control" name="notes" rows="2">${escapeHtml(limit?.notes || '')}</textarea>
          </div>
          <div class="col-12">
            <div class="form-check">
              <input class="form-check-input" type="checkbox" name="is_active" id="limit-active" ${limit ? (limit.is_active ? 'checked' : '') : 'checked'}>
              <label class="form-check-label small" for="limit-active">Límite activo para comparaciones</label>
            </div>
          </div>
        </div>
        <div id="limit-error" class="alert alert-danger-soft d-none mt-3 mb-0"></div>
        <div class="d-flex justify-content-end gap-2 mt-4">
          <button class="btn btn-light" type="button" data-bs-dismiss="modal">Cancelar</button>
          <button class="btn btn-primary" type="submit">${editing ? 'Guardar cambios' : 'Crear límite'}</button>
        </div>
      </form>`,
  });

  const form = modal.element.querySelector('#limit-form');
  const errorBox = modal.element.querySelector('#limit-error');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    errorBox.classList.add('d-none');
    const button = form.querySelector('button[type="submit"]');
    const raw = Object.fromEntries(new FormData(form).entries());
    const payload = {
      parameter_name: raw.parameter_name.trim(),
      parameter_type: raw.parameter_type.trim() || 'General',
      operator: raw.operator,
      limit_min: raw.limit_min === '' ? null : Number(raw.limit_min),
      limit_max: raw.limit_max === '' ? null : Number(raw.limit_max),
      unit: raw.unit.trim() || null,
      basis: raw.basis || null,
      annex: raw.annex.trim() || null,
      condition: raw.condition.trim() || null,
      special_rule: raw.special_rule || null,
      value_text: raw.value_text.trim() || null,
      notes: raw.notes.trim() || null,
      is_active: Boolean(raw.is_active),
    };
    setBusy(button, true, 'Guardando…');
    try {
      if (editing) {
        await api(`/normatives/limits/${limit.id}`, { method: 'PUT', body: payload });
      } else {
        await api(`/normatives/${normative.id}/limits`, {
          method: 'POST',
          body: { ...payload, normative_id: normative.id, subcategory_id: selectedSubId },
        });
      }
      toast(editing ? 'Límite actualizado.' : 'Límite creado.', 'success');
      modal.close();
      await reloadAll();
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.classList.remove('d-none');
    } finally {
      setBusy(button, false);
    }
  });
}

async function deleteLimit(limitId) {
  const limit = limits.find((item) => Number(item.id) === Number(limitId));
  const ok = await confirmAction(
    `Se eliminará el límite de “${limit?.parameter_name || 'parámetro'}”. Los análisis históricos conservan sus resultados.`,
    { title: 'Eliminar límite normativo', confirmText: 'Eliminar' },
  );
  if (!ok) return;
  try {
    await api(`/normatives/limits/${limitId}`, { method: 'DELETE' });
    toast('Límite eliminado.', 'success');
    await reloadAll();
  } catch (error) {
    toast(error.message, 'danger');
  }
}

function openCategoryModal(category = null) {
  const normative = currentNormative();
  if (!normative) return;
  const editing = Boolean(category);
  const modal = showModal({
    title: editing ? 'Editar categoría' : 'Nueva categoría',
    size: 'modal-md',
    body: `
      <form id="category-form" novalidate>
        <div class="mb-3">
          <label class="form-label">Código *</label>
          <input class="form-control" name="code" required value="${escapeHtml(category?.code || '')}" placeholder="Ej. DS004-1">
        </div>
        <div class="mb-3">
          <label class="form-label">Nombre *</label>
          <input class="form-control" name="name" required value="${escapeHtml(category?.name || '')}" placeholder="Nombre de la categoría">
        </div>
        <div class="mb-3">
          <label class="form-label">Descripción</label>
          <textarea class="form-control" name="description" rows="2">${escapeHtml(category?.description || '')}</textarea>
        </div>
        <div id="category-error" class="alert alert-danger-soft d-none mb-0"></div>
        <div class="d-flex justify-content-end gap-2 mt-4">
          <button class="btn btn-light" type="button" data-bs-dismiss="modal">Cancelar</button>
          <button class="btn btn-primary" type="submit">${editing ? 'Guardar cambios' : 'Crear categoría'}</button>
        </div>
      </form>`,
  });
  const form = modal.element.querySelector('#category-form');
  const errorBox = modal.element.querySelector('#category-error');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    const raw = Object.fromEntries(new FormData(form).entries());
    const payload = {
      code: raw.code.trim(),
      name: raw.name.trim(),
      description: raw.description.trim() || null,
    };
    setBusy(button, true, 'Guardando…');
    try {
      if (editing) {
        await api(`/normatives/categories/${category.id}`, { method: 'PUT', body: payload });
      } else {
        await api(`/normatives/${normative.id}/categories`, { method: 'POST', body: payload });
      }
      toast(editing ? 'Categoría actualizada.' : 'Categoría creada.', 'success');
      modal.close();
      await reloadAll();
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.classList.remove('d-none');
    } finally {
      setBusy(button, false);
    }
  });
}

async function deleteCategory(categoryId) {
  const ok = await confirmAction(
    'Se eliminará la categoría y sus subcategorías. No es posible si existen análisis históricos asociados.',
    { title: 'Eliminar categoría', confirmText: 'Eliminar' },
  );
  if (!ok) return;
  try {
    await api(`/normatives/categories/${categoryId}`, { method: 'DELETE' });
    toast('Categoría eliminada.', 'success');
    if (selectedSubId) {
      const normative = currentNormative();
      const stillExists = (normative.categories || []).some((category) =>
        (category.subcategories || []).some((sub) => Number(sub.id) === Number(selectedSubId)));
      if (!stillExists) selectedSubId = null;
    }
    await reloadAll();
  } catch (error) {
    toast(error.message, 'danger');
  }
}

function openSubcategoryModal(subcategory = null) {
  const normative = currentNormative();
  if (!normative) return;
  const editing = Boolean(subcategory);
  const categoryOptions = (normative.categories || []).map((category) => `
    <option value="${category.id}" ${subcategory && Number(subcategory.category_id) === Number(category.id) ? 'selected' : ''}>
      ${escapeHtml(category.code)} · ${escapeHtml(category.name)}
    </option>`).join('');
  const modal = showModal({
    title: editing ? 'Editar subcategoría' : 'Nueva subcategoría',
    size: 'modal-md',
    body: `
      <form id="subcategory-form" novalidate>
        <div class="mb-3">
          <label class="form-label">Categoría *</label>
          <select class="form-select" name="category_id" required ${editing ? 'disabled' : ''}>${categoryOptions}</select>
        </div>
        <div class="mb-3">
          <label class="form-label">Código *</label>
          <input class="form-control" name="code" required value="${escapeHtml(subcategory?.code || '')}" placeholder="Ej. A1">
        </div>
        <div class="mb-3">
          <label class="form-label">Nombre *</label>
          <input class="form-control" name="name" required value="${escapeHtml(subcategory?.name || '')}" placeholder="Nombre de la subcategoría">
        </div>
        <div class="mb-3">
          <label class="form-label">Descripción</label>
          <textarea class="form-control" name="description" rows="2">${escapeHtml(subcategory?.description || '')}</textarea>
        </div>
        <div id="subcategory-error" class="alert alert-danger-soft d-none mb-0"></div>
        <div class="d-flex justify-content-end gap-2 mt-4">
          <button class="btn btn-light" type="button" data-bs-dismiss="modal">Cancelar</button>
          <button class="btn btn-primary" type="submit">${editing ? 'Guardar cambios' : 'Crear subcategoría'}</button>
        </div>
      </form>`,
  });
  const form = modal.element.querySelector('#subcategory-form');
  const errorBox = modal.element.querySelector('#subcategory-error');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    const raw = Object.fromEntries(new FormData(form).entries());
    const payload = {
      category_id: Number(raw.category_id),
      code: raw.code.trim(),
      name: raw.name.trim(),
      description: raw.description.trim() || null,
    };
    setBusy(button, true, 'Guardando…');
    try {
      if (editing) {
        await api(`/normatives/subcategories/${subcategory.id}`, {
          method: 'PUT',
          body: { code: payload.code, name: payload.name, description: payload.description },
        });
      } else {
        await api(`/normatives/${normative.id}/subcategories`, { method: 'POST', body: payload });
      }
      toast(editing ? 'Subcategoría actualizada.' : 'Subcategoría creada.', 'success');
      modal.close();
      await reloadAll();
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.classList.remove('d-none');
    } finally {
      setBusy(button, false);
    }
  });
}

async function deleteSubcategory(subcategoryId) {
  const ok = await confirmAction(
    'Se eliminará la subcategoría y sus límites. No es posible si existen análisis históricos asociados.',
    { title: 'Eliminar subcategoría', confirmText: 'Eliminar' },
  );
  if (!ok) return;
  try {
    await api(`/normatives/subcategories/${subcategoryId}`, { method: 'DELETE' });
    toast('Subcategoría eliminada.', 'success');
    if (Number(selectedSubId) === Number(subcategoryId)) selectedSubId = null;
    await reloadAll();
  } catch (error) {
    toast(error.message, 'danger');
  }
}

export async function renderNormative(container, params) {
  normatives = await ensureNormatives(true);
  const requested = Number(params.get('id'));
  if (requested && normatives.some((item) => Number(item.id) === requested)) {
    selectedNormativeId = requested;
    selectedSubId = null;
    searchTerm = '';
    conditionFilter = '';
  } else if (!normatives.some((item) => Number(item.id) === Number(selectedNormativeId))) {
    selectedNormativeId = normatives[0]?.id || null;
    selectedSubId = null;
  }

  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Base normativa</h1>
        <p>Consulte y administre los límites del D.S. 031-2010-SA y del D.S. 004-2017-MINAM. Cada cambio queda auditado.</p>
      </div>
      <div class="actions">
        ${isAdmin() ? `
          <button class="btn btn-outline-primary btn-sm" type="button" id="new-category"><i class="bi bi-folder-plus me-1"></i>Nueva categoría</button>
          <button class="btn btn-primary btn-sm" type="button" id="new-subcategory"><i class="bi bi-plus-lg me-1"></i>Nueva subcategoría</button>` : ''}
      </div>
    </div>

    <div class="card-soft mb-3">
      <div class="card-body">
        <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
          <div class="filter-pills" id="normative-tabs"></div>
          <span class="small text-muted"><i class="bi bi-shield-check me-1"></i>Comparaciones siempre sobre la versión vigente seleccionada</span>
        </div>
        <div id="normative-summary"></div>
      </div>
    </div>

    <div class="row g-3">
      <div class="col-xl-4">
        <div class="card-soft">
          <div class="card-header">
            <h2 class="section-title">Estructura normativa</h2>
            <p class="section-sub">Seleccione una subcategoría para filtrar sus límites</p>
          </div>
          <div class="card-body">
            <div class="norm-tree" id="norm-tree"></div>
          </div>
        </div>
      </div>
      <div class="col-xl-8">
        <div class="card-soft">
          <div class="card-header">
            <h2 class="section-title">Límites normativos</h2>
            <p class="section-sub">Valores, unidades, condiciones y reglas especiales</p>
          </div>
          <div class="card-body">
            <div class="row g-2 mb-3">
              <div class="col-md-6">
                <div class="input-group input-group-sm">
                  <span class="input-group-text bg-white"><i class="bi bi-search"></i></span>
                  <input class="form-control" id="limit-search" placeholder="Buscar parámetro…" value="${escapeHtml(searchTerm)}">
                </div>
              </div>
              <div class="col-md-6">
                <select class="form-select form-select-sm" id="limit-condition">
                  <option value="">Todas las condiciones</option>
                </select>
              </div>
            </div>
            <div id="limits-table"></div>
          </div>
        </div>
      </div>
    </div>`;

  renderTabs();
  renderSummary();
  renderTree();
  await loadConditions();
  await loadLimits();

  document.getElementById('limit-search')?.addEventListener('input', debounce((event) => {
    searchTerm = event.target.value;
    loadLimits();
  }, 280));
  document.getElementById('limit-condition')?.addEventListener('change', (event) => {
    conditionFilter = event.target.value;
    loadLimits();
  });
  document.getElementById('new-category')?.addEventListener('click', () => openCategoryModal());
  document.getElementById('new-subcategory')?.addEventListener('click', () => {
    if (!(currentNormative()?.categories || []).length) {
      toast('Primero cree una categoría.', 'warning');
      return;
    }
    openSubcategoryModal();
  });
}
