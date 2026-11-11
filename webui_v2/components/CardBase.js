import { flattenPayload, formatValue } from './utils.js';

// Renderer condiviso: usa esclusivamente nodi DOM e textContent per i payload API.
export function renderDataGrid(container, data, emptyMessage = 'Nessun dato restituito dall’endpoint.') {
  if (!container) return;
  container.replaceChildren();
  const rows = flattenPayload(data);
  if (!rows.length) {
    const empty = document.createElement('p');
    empty.className = 'empty-state';
    empty.textContent = emptyMessage;
    container.append(empty);
    return;
  }
  const list = document.createElement('dl');
  list.className = 'data-list';
  for (const row of rows) {
    const wrapper = document.createElement('div');
    wrapper.className = 'data-row';
    const key = document.createElement('dt');
    key.textContent = row.key;
    const value = document.createElement('dd');
    value.textContent = formatValue(row.value);
    wrapper.append(key, value);
    list.append(wrapper);
  }
  container.append(list);
}
