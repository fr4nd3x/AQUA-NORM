import { api, clearSession, getStoredUser, setStoredUser } from './api.js';

export const state = {
  user: getStoredUser(),
  normatives: [],
  parameters: [],
  reports: [],
  analyses: [],
  charts: [],
  currentView: 'dashboard',
};

export function setUser(user) {
  state.user = user;
  setStoredUser(user);
}

export function isAdmin() {
  return state.user?.role === 'admin';
}

export function logout() {
  clearSession();
  state.user = null;
  state.normatives = [];
  state.parameters = [];
  state.reports = [];
  state.analyses = [];
  state.charts.forEach((chart) => {
    try { chart.destroy(); } catch { /* noop */ }
  });
  state.charts = [];
  window.location.hash = '';
  window.dispatchEvent(new CustomEvent('aquanorm:logout'));
}

export async function ensureNormatives(force = false) {
  if (!force && state.normatives.length) return state.normatives;
  state.normatives = await api('/normatives');
  return state.normatives;
}

export async function ensureParameters(force = false) {
  if (!force && state.parameters.length) return state.parameters;
  state.parameters = await api('/parameters?limit=2000');
  return state.parameters;
}

export async function ensureReports(force = false) {
  if (!force && state.reports.length) return state.reports;
  const data = await api('/reports?limit=200');
  state.reports = data.items || [];
  return state.reports;
}

export function findNormative(id) {
  return state.normatives.find((item) => Number(item.id) === Number(id));
}

export function findReport(id) {
  return state.reports.find((item) => Number(item.id) === Number(id));
}

export function destroyCharts() {
  state.charts.forEach((chart) => {
    try { chart.destroy(); } catch { /* noop */ }
  });
  state.charts = [];
}
