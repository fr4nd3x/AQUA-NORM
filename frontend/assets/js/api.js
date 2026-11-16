const TOKEN_KEY = 'aquanorm_token';
const USER_KEY = 'aquanorm_user';

export class ApiError extends Error {
  constructor(message, status = 0, data = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}


export function getStoredUser() {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || 'null');
  } catch {
    return null;
  }
}

export function setStoredUser(user) {
  if (user) localStorage.setItem(USER_KEY, JSON.stringify(user));
  else localStorage.removeItem(USER_KEY);
}

export function clearSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

function detailMessage(data, fallback) {
  if (!data) return fallback;
  if (typeof data === 'string') return data;
  if (Array.isArray(data.detail)) {
    return data.detail.map((item) => item.msg || JSON.stringify(item)).join(' · ');
  }
  if (data.detail) return data.detail;
  if (data.message) return data.message;
  return fallback;
}

export async function api(path, options = {}) {
  const { method = 'GET', body, headers: customHeaders = {}, raw = false } = options;
  const headers = { Accept: 'application/json', ...customHeaders };
  let payload = body;

  if (body !== undefined && body !== null && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }

  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(`/api${path}`, { method, headers, body: payload });
  } catch (error) {
    throw new ApiError('No se pudo conectar con el servidor. Verifique que la aplicación esté en ejecución.', 0, error);
  }

  if (response.status === 401) {
    clearSession();
    window.dispatchEvent(new CustomEvent('aquanorm:unauthorized'));
  }

  if (!response.ok) {
    let data = null;
    try {
      const contentType = response.headers.get('content-type') || '';
      data = contentType.includes('application/json') ? await response.json() : await response.text();
    } catch {
      data = null;
    }
    throw new ApiError(detailMessage(data, `Error ${response.status}`), response.status, data);
  }

  if (response.status === 204) return null;
  if (raw) return response;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) return response.json();
  return response.text();
}

function filenameFromHeader(header, fallback) {
  if (!header) return fallback;
  const utf8 = header.match(/filename\*=UTF-8''([^;]+)/i);
  if (utf8) {
    try { return decodeURIComponent(utf8[1]); } catch { /* noop */ }
  }
  const simple = header.match(/filename="?([^";]+)"?/i);
  return simple ? simple[1] : fallback;
}

export async function download(path, fallbackName = 'reporte') {
  const token = getToken();
  const headers = token ? { Authorization: `Bearer ${token}` } : {};
  const response = await fetch(`/api${path}`, { headers });
  if (response.status === 401) {
    clearSession();
    window.dispatchEvent(new CustomEvent('aquanorm:unauthorized'));
  }
  if (!response.ok) {
    let detail = `Error ${response.status}`;
    try {
      const data = await response.json();
      detail = detailMessage(data, detail);
    } catch { /* noop */ }
    throw new ApiError(detail, response.status);
  }
  const blob = await response.blob();
  const filename = filenameFromHeader(response.headers.get('content-disposition'), fallbackName);
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
  return filename;
}
