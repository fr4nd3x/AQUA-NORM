import { api, setToken } from '../api.js';
import { isAdmin, setUser, state } from '../state.js';
import {
  emptyState,
  escapeHtml,
  formatDateTime,
  formatNumber,
  setBusy,
  toast,
} from '../ui.js';

const ACTION_LABELS = {
  login: 'Inicio de sesión',
  register: 'Registro',
  create: 'Creación',
  update: 'Actualización',
  delete: 'Eliminación',
  export_pdf: 'Exportación PDF',
  export_xlsx: 'Exportación Excel',
  export_report_xlsx: 'Exportación de informe',
  recalculate: 'Recálculo',
  update_profile: 'Actualización de perfil',
  change_password: 'Cambio de contraseña',
  create_demo: 'Datos de demostración',
};

const ENTITY_LABELS = {
  user: 'Usuario',
  report: 'Informe',
  analysis: 'Análisis',
  parameter: 'Parámetro',
  norm_limit: 'Límite normativo',
  norm_category: 'Categoría normativa',
  norm_subcategory: 'Subcategoría normativa',
};

function roleBadge(role) {
  return role === 'admin'
    ? '<span class="badge-status badge-cumple">Administrador</span>'
    : '<span class="badge-status badge-neutral">Analista</span>';
}

function auditTable(items) {
  if (!items.length) {
    return emptyState('bi-journal-text', 'Sin registros de auditoría', 'Las acciones relevantes aparecerán aquí.');
  }
  return `
    <div class="table-responsive scroll-x">
      <table class="table table-aqua align-middle">
        <thead>
          <tr>
            <th>Fecha</th>
            <th>Usuario</th>
            <th>Acción</th>
            <th>Entidad</th>
            <th>Detalle</th>
          </tr>
        </thead>
        <tbody>
          ${items.map((row) => `
            <tr>
              <td class="small text-muted text-nowrap">${formatDateTime(row.created_at)}</td>
              <td>
                <div class="fw-semibold small">${escapeHtml(row.user_name || 'Sistema')}</div>
                <div class="list-sub">${escapeHtml(row.user_email || '')}</div>
              </td>
              <td><span class="badge-status badge-neutral">${escapeHtml(ACTION_LABELS[row.action] || row.action)}</span></td>
              <td class="small">${escapeHtml(ENTITY_LABELS[row.entity] || row.entity)}${row.entity_id ? ` #${row.entity_id}` : ''}</td>
              <td class="small text-muted">${escapeHtml(row.detail || '—')}</td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

function usersTable(items) {
  if (!items.length) {
    return emptyState('bi-people', 'Sin usuarios', 'No hay usuarios registrados.');
  }
  return `
    <div class="table-responsive scroll-x">
      <table class="table table-aqua align-middle">
        <thead>
          <tr>
            <th>Nombre</th>
            <th>Correo</th>
            <th>Rol</th>
            <th>Estado</th>
            <th>Creado</th>
          </tr>
        </thead>
        <tbody>
          ${items.map((user) => `
            <tr>
              <td class="fw-semibold">${escapeHtml(user.full_name)}</td>
              <td class="small">${escapeHtml(user.email)}</td>
              <td>${roleBadge(user.role)}</td>
              <td>${user.is_active ? '<span class="badge-status badge-cumple">Activo</span>' : '<span class="badge-status badge-neutral">Inactivo</span>'}</td>
              <td class="small text-muted">${formatDateTime(user.created_at)}</td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

function standardsTable(items) {
  return `
    <div class="table-responsive scroll-x">
      <table class="table table-aqua align-middle">
        <thead>
          <tr>
            <th>Normativa</th>
            <th>Autoridad</th>
            <th>Versión</th>
            <th class="text-center">Límites</th>
            <th>Estado</th>
          </tr>
        </thead>
        <tbody>
          ${items.map((standard) => `
            <tr>
              <td>
                <div class="fw-bold">${escapeHtml(standard.short_name)}</div>
                <div class="list-sub">${escapeHtml(standard.name)}</div>
              </td>
              <td class="small">${escapeHtml(standard.authority)}</td>
              <td class="small">${escapeHtml(standard.version)}</td>
              <td class="text-center">${formatNumber(standard.limits_count)}</td>
              <td>${standard.is_active ? '<span class="badge-status badge-cumple">Activa</span>' : '<span class="badge-status badge-neutral">Inactiva</span>'}</td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

export async function renderSettings(container) {
  const settings = await api('/settings');
  const user = state.user || {};
  const app = settings.app || {};
  const counts = settings.counts || {};
  const admin = isAdmin();

  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Configuración</h1>
        <p>Administre su cuenta, revise el estado del sistema y consulte la auditoría de acciones.</p>
      </div>
      <div class="actions">
        <span class="badge-status badge-neutral">${escapeHtml(app.environment || 'development')}</span>
      </div>
    </div>

    <div class="row g-3 mb-3">
      <div class="col-md-3">
        <div class="kpi-card">
          <div class="kpi-icon" style="--kpi-color:#0b5ed7;--kpi-tint:#eaf2ff;"><i class="bi bi-people"></i></div>
          <div class="kpi-value">${formatNumber(counts.users || 0)}</div>
          <div class="kpi-label">Usuarios</div>
        </div>
      </div>
      <div class="col-md-3">
        <div class="kpi-card">
          <div class="kpi-icon" style="--kpi-color:#0f766e;--kpi-tint:#e6f7f4;"><i class="bi bi-sliders"></i></div>
          <div class="kpi-value">${formatNumber(counts.parameters || 0)}</div>
          <div class="kpi-label">Parámetros del catálogo</div>
        </div>
      </div>
      <div class="col-md-3">
        <div class="kpi-card">
          <div class="kpi-icon" style="--kpi-color:#198754;--kpi-tint:#e4f5ea;"><i class="bi bi-file-earmark-text"></i></div>
          <div class="kpi-value">${formatNumber(counts.reports || 0)}</div>
          <div class="kpi-label">Informes registrados</div>
        </div>
      </div>
      <div class="col-md-3">
        <div class="kpi-card">
          <div class="kpi-icon" style="--kpi-color:#d97706;--kpi-tint:#fff3dc;"><i class="bi bi-columns-gap"></i></div>
          <div class="kpi-value">${formatNumber(counts.analyses || 0)}</div>
          <div class="kpi-label">Análisis ejecutados</div>
        </div>
      </div>
    </div>

    <ul class="nav nav-tabs tabs-aqua mb-3" role="tablist">
      <li class="nav-item" role="presentation">
        <button class="nav-link active" id="tab-account" data-bs-toggle="tab" data-bs-target="#pane-account" type="button" role="tab"><i class="bi bi-person-gear me-1"></i>Mi cuenta</button>
      </li>
      <li class="nav-item" role="presentation">
        <button class="nav-link" id="tab-system" data-bs-toggle="tab" data-bs-target="#pane-system" type="button" role="tab"><i class="bi bi-cpu me-1"></i>Sistema</button>
      </li>
      ${admin ? `
        <li class="nav-item" role="presentation">
          <button class="nav-link" id="tab-admin" data-bs-toggle="tab" data-bs-target="#pane-admin" type="button" role="tab"><i class="bi bi-shield-lock me-1"></i>Administración</button>
        </li>` : ''}
    </ul>

    <div class="tab-content">
      <div class="tab-pane fade show active" id="pane-account" role="tabpanel">
        <div class="row g-3">
          <div class="col-lg-6">
            <div class="card-soft h-100">
              <div class="card-header">
                <h2 class="section-title">Perfil</h2>
                <p class="section-sub">Datos de la cuenta con la que inició sesión</p>
              </div>
              <div class="card-body">
                <div class="d-flex align-items-center gap-3 mb-3">
                  <div class="user-avatar" style="width:52px;height:52px;font-size:1.1rem;">
                    ${escapeHtml(String(user.full_name || 'A').split(/\s+/).slice(0, 2).map((part) => part[0]).join('').toUpperCase())}
                  </div>
                  <div>
                    <div class="fw-bold">${escapeHtml(user.full_name || '')}</div>
                    <div class="small text-muted">${escapeHtml(user.email || '')} · ${roleBadge(user.role)}</div>
                  </div>
                </div>
                <form id="profile-form" novalidate>
                  <div class="mb-3">
                    <label class="form-label">Nombre completo</label>
                    <input class="form-control" name="full_name" required minlength="3" value="${escapeHtml(user.full_name || '')}">
                  </div>
                  <div class="mb-3">
                    <label class="form-label">Correo electrónico</label>
                    <input class="form-control" type="email" name="email" required value="${escapeHtml(user.email || '')}">
                  </div>
                  <div id="profile-error" class="alert alert-danger-soft d-none"></div>
                  <button class="btn btn-primary" type="submit">Guardar perfil</button>
                </form>
              </div>
            </div>
          </div>
          <div class="col-lg-6">
            <div class="card-soft h-100">
              <div class="card-header">
                <h2 class="section-title">Cambiar contraseña</h2>
                <p class="section-sub">Mínimo 8 caracteres</p>
              </div>
              <div class="card-body">
                <form id="password-form" novalidate>
                  <div class="mb-3">
                    <label class="form-label">Contraseña actual</label>
                    <input class="form-control" type="password" name="current_password" required autocomplete="current-password">
                  </div>
                  <div class="mb-3">
                    <label class="form-label">Nueva contraseña</label>
                    <input class="form-control" type="password" name="new_password" required minlength="8" autocomplete="new-password">
                  </div>
                  <div class="mb-3">
                    <label class="form-label">Confirmar nueva contraseña</label>
                    <input class="form-control" type="password" name="confirm_password" required minlength="8" autocomplete="new-password">
                  </div>
                  <div id="password-error" class="alert alert-danger-soft d-none"></div>
                  <button class="btn btn-outline-primary" type="submit">Actualizar contraseña</button>
                </form>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="tab-pane fade" id="pane-system" role="tabpanel">
        <div class="row g-3">
          <div class="col-lg-5">
            <div class="card-soft h-100">
              <div class="card-header"><h2 class="section-title">Información de la aplicación</h2></div>
              <div class="card-body">
                <div class="meta-grid">
                  <div class="meta-item"><div class="k">Aplicación</div><div class="v">${escapeHtml(app.name || 'AQUA NORM')}</div></div>
                  <div class="meta-item"><div class="k">Versión</div><div class="v">${escapeHtml(app.version || '—')}</div></div>
                  <div class="meta-item"><div class="k">Entorno</div><div class="v">${escapeHtml(app.environment || '—')}</div></div>
                  <div class="meta-item"><div class="k">Base de datos</div><div class="v">${escapeHtml(app.database || '—')}</div></div>
                  <div class="meta-item"><div class="k">Tamaño máximo de carga</div><div class="v">${formatNumber(app.max_upload_mb || 0)} MB</div></div>
                  <div class="meta-item"><div class="k">Zona de exportación</div><div class="v">Temporal</div></div>
                </div>
                <div class="alert alert-soft mt-3 mb-0">
                  <i class="bi bi-info-circle me-1"></i>
                  En producción configure <code>DATABASE_URL</code> para PostgreSQL y un <code>SECRET_KEY</code> seguro.
                </div>
              </div>
            </div>
          </div>
          <div class="col-lg-7">
            <div class="card-soft h-100">
              <div class="card-header">
                <h2 class="section-title">Normativa cargada</h2>
                <p class="section-sub">Marcos normativos disponibles para comparación</p>
              </div>
              <div class="card-body p-0">${standardsTable(settings.standards || [])}</div>
            </div>
          </div>
        </div>
      </div>

      ${admin ? `
        <div class="tab-pane fade" id="pane-admin" role="tabpanel">
          <div class="row g-3">
            <div class="col-lg-8">
              <div class="card-soft h-100">
                <div class="card-header d-flex justify-content-between align-items-center">
                  <div>
                    <h2 class="section-title">Auditoría de acciones</h2>
                    <p class="section-sub">Últimos 100 eventos registrados</p>
                  </div>
                  <button class="btn btn-sm btn-outline-primary" type="button" id="reload-audit"><i class="bi bi-arrow-clockwise me-1"></i>Actualizar</button>
                </div>
                <div class="card-body" id="audit-box">
                  <div class="text-center py-4 text-muted"><div class="spinner-border text-primary mb-2"></div><div class="small">Cargando auditoría…</div></div>
                </div>
              </div>
            </div>
            <div class="col-lg-4">
              <div class="card-soft mb-3">
                <div class="card-header"><h2 class="section-title">Datos de demostración</h2></div>
                <div class="card-body">
                  <p class="small text-muted">Crea un informe de ejemplo con resultados ficticios para probar el flujo completo. No corresponde a una muestra real.</p>
                  <button class="btn btn-outline-primary btn-sm" type="button" id="create-demo"><i class="bi bi-magic me-1"></i>Crear informe demo</button>
                  <div id="demo-result" class="mt-3"></div>
                </div>
              </div>
              <div class="card-soft">
                <div class="card-header"><h2 class="section-title">Usuarios</h2></div>
                <div class="card-body p-0" id="users-box">
                  <div class="text-center py-4 text-muted"><div class="spinner-border text-primary mb-2"></div><div class="small">Cargando usuarios…</div></div>
                </div>
              </div>
            </div>
          </div>
        </div>` : ''}
    </div>`;

  document.getElementById('profile-form')?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const errorBox = document.getElementById('profile-error');
    const button = form.querySelector('button[type="submit"]');
    errorBox.classList.add('d-none');
    const raw = Object.fromEntries(new FormData(form).entries());
    setBusy(button, true, 'Guardando…');
    try {
      const data = await api('/settings/profile', {
        method: 'PUT',
        body: { full_name: raw.full_name.trim(), email: raw.email.trim() },
      });
      setToken(data.access_token);
      setUser(data.user);
      toast('Perfil actualizado.', 'success');
      document.querySelectorAll('.user-chip .user-name').forEach((element) => { element.textContent = data.user.full_name; });
      document.querySelectorAll('.user-chip .user-role').forEach((element) => { element.textContent = data.user.role; });
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.classList.remove('d-none');
    } finally {
      setBusy(button, false);
    }
  });

  document.getElementById('password-form')?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const errorBox = document.getElementById('password-error');
    const button = form.querySelector('button[type="submit"]');
    errorBox.classList.add('d-none');
    const raw = Object.fromEntries(new FormData(form).entries());
    if (raw.new_password !== raw.confirm_password) {
      errorBox.textContent = 'La nueva contraseña y su confirmación no coinciden.';
      errorBox.classList.remove('d-none');
      return;
    }
    setBusy(button, true, 'Actualizando…');
    try {
      await api('/settings/change-password', {
        method: 'POST',
        body: { current_password: raw.current_password, new_password: raw.new_password },
      });
      form.reset();
      toast('Contraseña actualizada correctamente.', 'success');
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.classList.remove('d-none');
    } finally {
      setBusy(button, false);
    }
  });

  if (!admin) return;

  const auditBox = document.getElementById('audit-box');
  const usersBox = document.getElementById('users-box');

  const loadAudit = async () => {
    if (!auditBox) return;
    auditBox.innerHTML = `<div class="text-center py-3 text-muted"><div class="spinner-border spinner-border-sm text-primary mb-2"></div><div class="small">Cargando auditoría…</div></div>`;
    try {
      const data = await api('/settings/audit-logs?limit=100');
      auditBox.innerHTML = auditTable(data.items || []);
    } catch (error) {
      auditBox.innerHTML = `<div class="alert alert-danger-soft mb-0">${escapeHtml(error.message)}</div>`;
    }
  };

  const loadUsers = async () => {
    if (!usersBox) return;
    try {
      const users = await api('/auth/users');
      usersBox.innerHTML = usersTable(users);
    } catch (error) {
      usersBox.innerHTML = `<div class="p-3"><div class="alert alert-danger-soft mb-0">${escapeHtml(error.message)}</div></div>`;
    }
  };

  document.getElementById('reload-audit')?.addEventListener('click', loadAudit);
  document.getElementById('create-demo')?.addEventListener('click', async (event) => {
    const button = event.currentTarget;
    setBusy(button, true, 'Creando…');
    try {
      const data = await api('/settings/demo-data', { method: 'POST' });
      const result = document.getElementById('demo-result');
      if (result) {
        result.innerHTML = `
          <div class="alert alert-soft mb-0">
            <div class="fw-bold">${escapeHtml(data.message)}</div>
            <div class="small">${escapeHtml(data.report?.sample_code || '')} · ${formatNumber(data.report?.results_count || 0)} resultados</div>
            <a class="btn btn-sm btn-primary mt-2" href="#/nuevo-analisis?report_id=${data.report?.id || ''}">Comparar ahora</a>
          </div>`;
      }
      toast('Informe de demostración creado.', 'success');
      await loadAudit();
    } catch (error) {
      toast(error.message, 'danger');
    } finally {
      setBusy(button, false);
    }
  });

  await Promise.all([loadAudit(), loadUsers()]);
}
