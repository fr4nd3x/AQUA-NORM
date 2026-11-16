import { api, clearSession, getToken, setToken } from './api.js';
import { destroyCharts, ensureNormatives, ensureParameters, isAdmin, logout, setUser, state } from './state.js';
import { escapeHtml, loading, navigate, parseHash, setBusy, showModal, toast } from './ui.js';
import { renderDashboard } from './views/dashboard.js';
import { renderNewAnalysis } from './views/new-analysis.js';
import { renderUpload } from './views/upload.js';
import { renderComparison } from './views/comparison.js';
import { renderNormative } from './views/normative.js';
import { renderHistory } from './views/history.js';
import { renderReports } from './views/reports.js';
import { renderSettings } from './views/settings.js';
import { renderAiAnalysis } from './views/ai-analysis.js';
import { renderManualAnalysis } from './views/manual-analysis.js';
import { renderTraining } from './views/training.js';

const VIEWS = {
  dashboard: { title: 'Inicio', eyebrow: 'Panel principal', icon: 'bi-house-door', render: renderDashboard },
  'analisis-ia': { title: 'Análisis con IA', eyebrow: 'Extracción y normalización', icon: 'bi-stars', render: renderAiAnalysis },
  'analisis-manual': { title: 'Análisis manual', eyebrow: 'Ingreso de resultados', icon: 'bi-pencil-square', render: renderManualAnalysis },
  'nuevo-analisis': { title: 'Nuevo análisis', eyebrow: 'Comparación normativa', icon: 'bi-plus-circle', render: renderNewAnalysis },
  'cargar-informe': { title: 'Cargar informe', eyebrow: 'Ingreso de resultados', icon: 'bi-cloud-arrow-up', render: renderUpload },
  comparacion: { title: 'Comparación normativa', eyebrow: 'Resultados', icon: 'bi-columns-gap', render: renderComparison },
  normativa: { title: 'Base normativa', eyebrow: 'D.S. 031 y D.S. 004', icon: 'bi-journal-text', render: renderNormative },
  historial: { title: 'Historial', eyebrow: 'Informes y análisis', icon: 'bi-clock-history', render: renderHistory },
  reportes: { title: 'Reportes', eyebrow: 'Exportaciones', icon: 'bi-file-earmark-arrow-down', render: renderReports },
  'entrenamiento-ia': { title: 'Entrenamiento y mejora de IA', eyebrow: 'Sólo administradores', icon: 'bi-mortarboard', render: renderTraining, adminOnly: true },
  configuracion: { title: 'Configuración', eyebrow: 'Sistema y cuenta', icon: 'bi-gear', render: renderSettings },
};

// Rutas heredadas: la carga de documentos vive únicamente en el análisis con IA.
const LEGACY_REDIRECTS = {
  'cargar-informe': 'analisis-ia',
};

const NAV_GROUPS = [
  {
    label: 'Análisis',
    items: [
      { view: 'dashboard', label: 'Inicio', icon: 'bi-house-door' },
      { view: 'analisis-ia', label: 'Análisis con IA', icon: 'bi-stars' },
      { view: 'analisis-manual', label: 'Análisis manual', icon: 'bi-pencil-square' },
      { view: 'comparacion', label: 'Comparación normativa', icon: 'bi-columns-gap' },
    ],
  },
  {
    label: 'Datos',
    items: [
      { view: 'normativa', label: 'Base normativa', icon: 'bi-journal-text' },
      { view: 'historial', label: 'Historial', icon: 'bi-clock-history' },
      { view: 'reportes', label: 'Reportes', icon: 'bi-file-earmark-arrow-down' },
    ],
  },
  {
    label: 'Sistema',
    items: [
      { view: 'entrenamiento-ia', label: 'Entrenamiento de IA', icon: 'bi-mortarboard', adminOnly: true },
      { view: 'configuracion', label: 'Configuración', icon: 'bi-gear' },
    ],
  },
];

function appRoot() {
  return document.getElementById('app');
}

function loginView() {
  return `
    <div class="login-page">
      <section class="login-brand">
        <div class="login-logo">
          <span class="drop">💧</span>
          <span>AQUA NORM</span>
        </div>
        <div class="my-5">
          <span class="badge rounded-pill text-bg-light text-primary mb-3 px-3 py-2">Normativa peruana del agua</span>
          <h1>Decisiones claras sobre la calidad del agua.</h1>
          <p class="lead mt-3">
            Cargue informes de laboratorio, normalice parámetros y compare cada resultado con el
            D.S. N.° 031-2010-SA o el D.S. N.° 004-2017-MINAM. Cada evaluación conserva su trazabilidad.
          </p>
          <div class="login-features mt-4">
            <div class="login-feature"><i class="bi bi-file-earmark-check"></i><span>Extracción desde PDF, Excel y CSV con marcas de revisión.</span></div>
            <div class="login-feature"><i class="bi bi-shield-check"></i><span>Separación estricta entre agua de consumo humano y ECA ambientales.</span></div>
            <div class="login-feature"><i class="bi bi-filetype-pdf"></i><span>Reportes PDF y Excel con tabla comparativa y trazabilidad.</span></div>
          </div>
        </div>
        <div class="login-foot">AQUA NORM · Herramienta de apoyo técnico. No sustituye la interpretación de un profesional competente.</div>
      </section>
      <section class="login-panel">
        <div class="login-card">
          <div class="mb-4">
            <span class="text-primary fw-bold small text-uppercase" style="letter-spacing:.12em;">Acceso al sistema</span>
            <h2 class="mt-2 mb-1">Bienvenido de vuelta</h2>
            <p class="text-muted small mb-0">Ingrese con su cuenta para gestionar informes y comparaciones.</p>
          </div>
          <form id="login-form" novalidate>
            <div class="mb-3">
              <label class="form-label" for="login-email">Correo electrónico</label>
              <input class="form-control" id="login-email" type="email" autocomplete="username" required placeholder="usuario@laboratorio.pe">
            </div>
            <div class="mb-3">
              <label class="form-label" for="login-password">Contraseña</label>
              <div class="input-group">
                <input class="form-control" id="login-password" type="password" autocomplete="current-password" required placeholder="••••••••">
                <button class="btn btn-outline-secondary" type="button" id="toggle-password" aria-label="Mostrar contraseña"><i class="bi bi-eye"></i></button>
              </div>
            </div>
            <div id="login-error" class="alert alert-danger-soft d-none py-2"></div>
            <button class="btn btn-primary w-100 py-2 mt-2" type="submit" id="login-submit">
              <i class="bi bi-box-arrow-in-right me-2"></i>Ingresar
            </button>
          </form>
          <div class="text-center mt-3">
            <button class="btn btn-link btn-sm text-decoration-none" id="show-register" type="button">Crear cuenta de analista</button>
          </div>
          <div class="demo-box mt-4">
            <div class="fw-bold mb-1"><i class="bi bi-info-circle me-1"></i>Credenciales de demostración</div>
            <div>Administrador: <code>admin@aquanorm.pe</code> / <code>Admin123!</code></div>
            <div>Analista: <code>analista@aquanorm.pe</code> / <code>Analista123!</code></div>
            <button class="btn btn-sm btn-outline-primary mt-2" type="button" id="fill-demo">Usar credenciales de administrador</button>
          </div>
        </div>
      </section>
    </div>`;
}

function renderLogin() {
  destroyCharts();
  appRoot().innerHTML = loginView();

  const form = document.getElementById('login-form');
  const errorBox = document.getElementById('login-error');
  const submit = document.getElementById('login-submit');

  document.getElementById('toggle-password')?.addEventListener('click', () => {
    const input = document.getElementById('login-password');
    input.type = input.type === 'password' ? 'text' : 'password';
  });

  document.getElementById('fill-demo')?.addEventListener('click', () => {
    document.getElementById('login-email').value = 'admin@aquanorm.pe';
    document.getElementById('login-password').value = 'Admin123!';
  });

  document.getElementById('show-register')?.addEventListener('click', openRegisterModal);

  form?.addEventListener('submit', async (event) => {
    event.preventDefault();
    errorBox.classList.add('d-none');
    const email = document.getElementById('login-email').value.trim();
    const password = document.getElementById('login-password').value;
    if (!email || !password) {
      errorBox.textContent = 'Ingrese su correo y contraseña.';
      errorBox.classList.remove('d-none');
      return;
    }
    setBusy(submit, true, 'Ingresando…');
    try {
      const data = await api('/auth/login', { method: 'POST', body: { email, password } });
      setToken(data.access_token);
      setUser(data.user);
      toast(`Bienvenido, ${data.user.full_name}.`, 'success');
      await bootShell();
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.classList.remove('d-none');
    } finally {
      setBusy(submit, false);
    }
  });
}

function openRegisterModal() {
  const modal = showModal({
    title: 'Crear cuenta de analista',
    size: 'modal-md',
    body: `
      <form id="register-form" novalidate>
        <div class="mb-3">
          <label class="form-label">Nombre completo</label>
          <input class="form-control" name="full_name" required minlength="3" placeholder="Nombre y apellidos">
        </div>
        <div class="mb-3">
          <label class="form-label">Correo electrónico</label>
          <input class="form-control" name="email" type="email" required placeholder="usuario@laboratorio.pe">
        </div>
        <div class="mb-3">
          <label class="form-label">Contraseña</label>
          <input class="form-control" name="password" type="password" required minlength="8" placeholder="Mínimo 8 caracteres">
        </div>
        <div id="register-error" class="alert alert-danger-soft d-none py-2"></div>
        <button class="btn btn-primary w-100" type="submit">Crear cuenta</button>
      </form>`,
  });
  const form = modal.element.querySelector('#register-form');
  const errorBox = modal.element.querySelector('#register-error');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(form).entries());
    const button = form.querySelector('button[type="submit"]');
    setBusy(button, true, 'Creando…');
    try {
      await api('/auth/register', { method: 'POST', body: data });
      toast('Cuenta creada. Ahora puede iniciar sesión.', 'success');
      modal.close();
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.classList.remove('d-none');
    } finally {
      setBusy(button, false);
    }
  });
}

function sidebarHtml() {
  const admin = isAdmin();
  const groups = NAV_GROUPS.map((group) => {
    const items = group.items.filter((item) => !item.adminOnly || admin);
    if (!items.length) return '';
    return `
    <div class="nav-section">${escapeHtml(group.label)}</div>
    ${items.map((item) => `
      <a class="nav-link" href="#/${item.view}" data-view="${item.view}">
        <i class="bi ${item.icon}"></i><span>${escapeHtml(item.label)}</span>
      </a>`).join('')}
  `;
  }).join('');
  return `
    <aside class="sidebar" id="sidebar">
      <div class="sidebar-brand">
        <span class="drop">💧</span>
        <div>
          <div class="name">AQUA NORM</div>
          <div class="sub">Gestión normativa del agua</div>
        </div>
      </div>
      <nav class="sidebar-nav">${groups}</nav>
      <div class="sidebar-foot">
        <strong>D.S. 031-2010-SA</strong> · Agua de consumo humano<br>
        <strong>D.S. 004-2017-MINAM</strong> · ECA de cuerpos de agua
      </div>
    </aside>
    <div class="sidebar-backdrop" id="sidebar-backdrop"></div>`;
}

function topbarHtml() {
  const user = state.user || {};
  const initials = String(user.full_name || 'A')
    .split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join('').toUpperCase();
  return `
    <header class="topbar">
      <div class="topbar-left">
        <button class="btn btn-light btn-sm btn-sidebar-toggle" id="sidebar-toggle" aria-label="Abrir menú"><i class="bi bi-list fs-5"></i></button>
        <div>
          <div class="page-eyebrow" id="page-eyebrow">Panel principal</div>
          <h1 class="page-title" id="page-title">Inicio</h1>
        </div>
      </div>
      <div class="topbar-right">
        <a href="#/analisis-ia" class="btn btn-primary btn-sm d-none d-md-inline-flex"><i class="bi bi-stars me-1"></i>Análisis con IA</a>
        <a href="#/analisis-manual" class="btn btn-outline-primary btn-sm d-none d-lg-inline-flex"><i class="bi bi-pencil-square me-1"></i>Análisis manual</a>
        <div class="dropdown">
          <button class="user-chip border-0" data-bs-toggle="dropdown" aria-expanded="false">
            <span class="user-avatar">${escapeHtml(initials)}</span>
            <span class="text-start">
              <span class="user-name d-block">${escapeHtml(user.full_name || 'Usuario')}</span>
              <span class="user-role d-block">${escapeHtml(user.role || 'analista')}</span>
            </span>
            <i class="bi bi-chevron-down small text-muted"></i>
          </button>
          <ul class="dropdown-menu dropdown-menu-end shadow-sm">
            <li><span class="dropdown-item-text small text-muted">${escapeHtml(user.email || '')}</span></li>
            <li><hr class="dropdown-divider"></li>
            <li><a class="dropdown-item" href="#/configuracion"><i class="bi bi-gear me-2"></i>Configuración</a></li>
            <li><button class="dropdown-item text-danger" id="logout-btn"><i class="bi bi-box-arrow-right me-2"></i>Cerrar sesión</button></li>
          </ul>
        </div>
      </div>
    </header>`;
}

async function bootShell() {
  appRoot().innerHTML = `
    <div class="app-shell">
      ${sidebarHtml()}
      <div class="main-area">
        ${topbarHtml()}
        <main class="content">
          <div class="content-inner" id="view-container"></div>
        </main>
      </div>
    </div>`;

  const sidebar = document.getElementById('sidebar');
  const backdrop = document.getElementById('sidebar-backdrop');
  const closeSidebar = () => {
    sidebar.classList.remove('open');
    backdrop.classList.remove('show');
  };
  document.getElementById('sidebar-toggle')?.addEventListener('click', () => {
    sidebar.classList.toggle('open');
    backdrop.classList.toggle('show');
  });
  backdrop?.addEventListener('click', closeSidebar);
  document.querySelectorAll('.sidebar .nav-link').forEach((link) => {
    link.addEventListener('click', () => { if (window.innerWidth <= 992) closeSidebar(); });
  });
  document.getElementById('logout-btn')?.addEventListener('click', () => {
    logout();
    toast('Sesión cerrada.', 'info');
  });

  try {
    await Promise.all([ensureNormatives(), ensureParameters()]);
  } catch (error) {
    toast(`No se pudieron cargar los catálogos: ${error.message}`, 'danger');
  }
  await renderCurrentView();
}

async function renderCurrentView() {
  if (!state.user) {
    renderLogin();
    return;
  }
  const { view, params } = parseHash();
  if (LEGACY_REDIRECTS[view]) {
    window.location.hash = `#/${LEGACY_REDIRECTS[view]}`;
    return;
  }
  const config = VIEWS[view] || VIEWS.dashboard;
  state.currentView = view;
  destroyCharts();

  const title = document.getElementById('page-title');
  const eyebrow = document.getElementById('page-eyebrow');
  if (title) title.textContent = config.title;
  if (eyebrow) eyebrow.textContent = config.eyebrow;

  document.querySelectorAll('.sidebar .nav-link').forEach((link) => {
    link.classList.toggle('active', link.dataset.view === view);
  });

  const container = document.getElementById('view-container');
  if (!container) return;

  // Defensa en profundidad: aunque la ruta no se muestra en el menú, un
  // analista podría escribir el hash directamente. El backend también exige
  // el rol de administrador en cada endpoint del módulo.
  if (config.adminOnly && !isAdmin()) {
    container.innerHTML = `
      <div class="card-soft"><div class="card-body">
        <div class="empty-state">
          <div class="icon"><i class="bi bi-shield-lock"></i></div>
          <h3>Acceso restringido</h3>
          <p>Esta sección sólo está disponible para administradores. Su cuenta no tiene permisos para acceder.</p>
          <a class="btn btn-primary btn-sm mt-3" href="#/dashboard"><i class="bi bi-house-door me-1"></i>Volver al inicio</a>
        </div>
      </div></div>`;
    return;
  }

  loading(container, 'Preparando la vista…');
  try {
    await config.render(container, params);
  } catch (error) {
    container.innerHTML = `
      <div class="card-soft"><div class="card-body">
        <div class="alert alert-danger-soft mb-3"><strong>No se pudo cargar la vista.</strong><br>${escapeHtml(error.message)}</div>
        <button class="btn btn-primary btn-sm" onclick="location.reload()"><i class="bi bi-arrow-clockwise me-1"></i>Reintentar</button>
      </div></div>`;
  }
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

async function init() {
  if (!getToken()) {
    renderLogin();
    return;
  }
  try {
    const user = await api('/auth/me');
    setUser(user);
    await bootShell();
  } catch {
    clearSession();
    renderLogin();
  }
}

window.addEventListener('hashchange', () => {
  if (state.user) renderCurrentView();
});
window.addEventListener('aquanorm:unauthorized', () => {
  if (state.user) toast('Su sesión expiró. Inicie sesión nuevamente.', 'warning');
  state.user = null;
  renderLogin();
});
window.addEventListener('aquanorm:logout', renderLogin);

init();
