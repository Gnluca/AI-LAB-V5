import { findField, formatValue } from './utils.js';

function getEventItems(data) {
  if (Array.isArray(data)) return data;
  const found = findField(data, ['events', 'items', 'results', 'event_list']);
  if (found && Array.isArray(found.value)) return found.value;
  return data === null || data === undefined ? [] : [data];
}

function eventMessage(event) {
  if (event === null || typeof event !== 'object') return formatValue(event);
  const found = findField(event, ['message', 'event', 'action', 'description', 'type', 'name']);
  if (found) return formatValue(found.value);
  try { return JSON.stringify(event); } catch { return '[evento non serializzabile]'; }
}

function eventTimestamp(event) {
  const found = findField(event, ['timestamp', 'time', 'created_at', 'createdAt', 'date']);
  return found ? formatValue(found.value) : 'timestamp n/d';
}

function severityClass(event) {
  const found = findField(event, ['severity', 'level', 'status', 'type']);
  const text = found ? String(found.value).toLowerCase() : '';
  if (/error|critical|failed|down/.test(text)) return 'is-error';
  if (/warn|degraded/.test(text)) return 'is-warning';
  return '';
}

export function renderEventLogger(result) {
  const list = document.getElementById('event-list');
  if (!list) return;
  const chip = document.querySelector('[data-panel-state="labmanagerEvents"]');
  if (chip) {
    chip.classList.remove('is-ok', 'is-error');
    chip.textContent = result?.ok ? 'ONLINE' : 'ERRORE';
    chip.classList.add(result?.ok ? 'is-ok' : 'is-error');
  }
  list.replaceChildren();
  if (!result?.ok) {
    const item = document.createElement('li');
    item.className = 'error-state';
    item.textContent = `Eventi non disponibili: ${result?.error || 'endpoint in attesa'}`;
    list.append(item);
    return;
  }
  const events = getEventItems(result.data);
  if (!events.length) {
    const item = document.createElement('li');
    item.className = 'empty-state';
    item.textContent = 'Nessun evento restituito dall’endpoint.';
    list.append(item);
    return;
  }
  for (const event of events.slice(0, 100)) {
    const item = document.createElement('li');
    item.className = `event-item ${severityClass(event)}`.trim();
    const time = document.createElement('time');
    time.className = 'event-time';
    time.textContent = eventTimestamp(event);
    const marker = document.createElement('span');
    marker.className = 'event-marker';
    marker.setAttribute('aria-hidden', 'true');
    const message = document.createElement('span');
    message.className = 'event-message';
    message.textContent = eventMessage(event);
    item.append(time, marker, message);
    list.append(item);
  }
}
