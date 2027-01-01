// Unica allowlist API per la dashboard V7. I percorsi provengono da AI-LAB-API.md.
export const API_ENDPOINTS = Object.freeze({
  status: '/status',
  hardware: '/hardware',
  labmanagerStatus: '/agent/labmanager/status',
  labmanagerNodes: '/agent/labmanager/nodes',
  labmanagerEvents: '/agent/labmanager/events',
  memoryAudit: '/agent/memory/audit',
  inventoryAudit: '/agent/inventory/audit',
  knowledgeStatus: '/agent/knowledge/status',
  factoryStatus: '/factory/status',
  networkDiscover: '/agent/network/discover',
  nodesStatus: '/nodes/status'
});

async function requestJson(path) {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 10000);
  try {
    const response = await fetch(path, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      cache: 'no-store',
      credentials: 'same-origin',
      signal: controller.signal
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}${response.statusText ? ` ${response.statusText}` : ''}`);
    const text = await response.text();
    const data = text ? JSON.parse(text) : null;
    return { ok: true, path, data };
  } catch (error) {
    const message = error?.name === 'AbortError' ? 'Timeout dopo 10 secondi' : (error?.message || 'Errore di rete');
    console.warn(`[AI-LAB API] ${path}: ${message}`);
    return { ok: false, path, error: message, data: null };
  } finally {
    window.clearTimeout(timeout);
  }
}

export async function fetchDashboardData() {
  const entries = await Promise.all(Object.entries(API_ENDPOINTS).map(async ([key, path]) => [key, await requestJson(path)]));
  return Object.fromEntries(entries);
}
