import { fetchDashboardData } from './components/apiHelper.js';
import { renderDashboardPanels } from './components/DashboardPanels.js';
import { renderKpis } from './components/MetricGauge.js';
import { renderEventLogger } from './components/EventLogger.js';

const REFRESH_INTERVAL_MS = 15000;
let refreshInProgress = false;
let refreshTimer = null;

function setConnectionState(results) {
  const state = document.querySelector('[data-connection-state]');
  const dot = document.querySelector('[data-connection-dot]');
  const values = Object.values(results);
  const successful = values.filter((item) => item.ok).length;
  const failed = values.length - successful;
  if (state) state.textContent = failed === 0 ? 'API connessa' : `${successful}/${values.length} endpoint raggiungibili`;
  if (dot) {
    dot.classList.toggle('is-good', failed === 0 && successful > 0);
    dot.classList.toggle('is-bad', failed > 0);
  }
}

function setLastUpdated() {
  const target = document.getElementById('last-updated');
  if (target) target.textContent = new Intl.DateTimeFormat('it-IT', { dateStyle: 'medium', timeStyle: 'medium' }).format(new Date());
}

async function refreshDashboard() {
  if (refreshInProgress) return;
  refreshInProgress = true;
  const button = document.getElementById('refresh-button');
  if (button) button.disabled = true;
  try {
    const results = await fetchDashboardData();
    renderDashboardPanels(results);
    renderKpis(results);
    renderEventLogger(results.labmanagerEvents);
    setConnectionState(results);
    setLastUpdated();
  } catch (error) {
    console.error('[AI-LAB] Refresh dashboard failed', error);
  } finally {
    refreshInProgress = false;
    if (button) button.disabled = false;
  }
}

function setSidebarOpen(open) {
  const sidebar = document.getElementById('sidebar');
  const toggle = document.getElementById('menu-toggle');
  const scrim = document.getElementById('sidebar-scrim');
  if (!sidebar || !toggle || !scrim) return;
  sidebar.classList.toggle('is-open', open);
  toggle.setAttribute('aria-expanded', String(open));
  scrim.hidden = !open;
}

function initializeNavigation() {
  const toggle = document.getElementById('menu-toggle');
  const scrim = document.getElementById('sidebar-scrim');
  toggle?.addEventListener('click', () => setSidebarOpen(!document.getElementById('sidebar')?.classList.contains('is-open')));
  scrim?.addEventListener('click', () => setSidebarOpen(false));
  document.querySelectorAll('.nav-link').forEach((link) => {
    link.addEventListener('click', () => {
      document.querySelectorAll('.nav-link').forEach((item) => item.classList.remove('is-active'));
      link.classList.add('is-active');
      setSidebarOpen(false);
    });
  });
  document.getElementById('refresh-button')?.addEventListener('click', refreshDashboard);
}

function initializeApplication() {
  initializeNavigation();
  initializeFileTransfer();
  refreshDashboard();
  refreshTimer = window.setInterval(() => {
    if (!document.hidden) refreshDashboard();
  }, REFRESH_INTERVAL_MS);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) refreshDashboard();
  });
  window.addEventListener('beforeunload', () => {
    if (refreshTimer !== null) window.clearInterval(refreshTimer);
  }, { once: true });
}

function initializeFileTransfer() {
  const input = document.getElementById('upload-file');
  const uploadButton = document.getElementById('upload-send');
  const refreshButton = document.getElementById('upload-refresh');
  const status = document.getElementById('upload-status');
  const list = document.getElementById('upload-list');
  if (!input || !uploadButton || !refreshButton || !status || !list) return;

  async function refreshFiles() {
    try {
      const response = await fetch('/api/uploads', {
        headers: { Accept: 'application/json' },
        cache: 'no-store',
        credentials: 'same-origin'
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result?.detail || `HTTP ${response.status}`);

      list.replaceChildren();
      for (const file of result.files || []) {
        const item = document.createElement('li');
        const link = document.createElement('a');
        link.href = `/api/uploads/${encodeURIComponent(file.name)}`;
        link.download = file.name;
        link.textContent = `Scarica ${file.name}`;
        item.append(link, document.createTextNode(` (${(file.size / 1024).toFixed(1)} KB)`));
        list.append(item);
      }
      if (!list.childElementCount) {
        const item = document.createElement('li');
        item.className = 'empty-state';
        item.textContent = 'Nessun file caricato';
        list.append(item);
      }
      status.textContent = 'Elenco aggiornato';
    } catch (error) {
      status.textContent = `Errore: ${error.message}`;
    }
  }

  async function uploadFile() {
    const file = input.files?.[0];
    if (!file) {
      status.textContent = 'Seleziona prima un file.';
      return;
    }
    if (!/\.(zip|txt|md|py|html)$/i.test(file.name)) {
      status.textContent = 'Formato non consentito.';
      return;
    }
    if (file.size > 25 * 1024 * 1024) {
      status.textContent = 'Il file supera 25 MB.';
      return;
    }

    uploadButton.disabled = true;
    status.textContent = 'Caricamento in corso…';
    try {
      const response = await fetch(`/api/uploads?name=${encodeURIComponent(file.name)}`, {
        method: 'POST',
        headers: { Accept: 'application/json', 'X-AI-LAB-Control': '1' },
        credentials: 'same-origin',
        body: file
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result?.detail || `HTTP ${response.status}`);
      input.value = '';
      await refreshFiles();
      status.textContent = `Caricato: ${result.name}`;
    } catch (error) {
      status.textContent = `Errore: ${error.message}`;
    } finally {
      uploadButton.disabled = false;
    }
  }

  uploadButton.addEventListener('click', uploadFile);
  refreshButton.addEventListener('click', refreshFiles);
  refreshFiles();
}

document.addEventListener('DOMContentLoaded', initializeApplication, { once: true });
