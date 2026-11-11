import { findField, formatValue } from './utils.js';

// Renderizza gli indicatori semantici soltanto quando il payload contiene una chiave corrispondente.
export function renderSemanticGrid(container, sourceData, definitions) {
  if (!container) return;
  container.replaceChildren();
  for (const definition of definitions) {
    const item = document.createElement('div');
    item.className = 'semantic-item';
    const label = document.createElement('span');
    label.textContent = definition.label;
    const value = document.createElement('strong');
    const match = findField(sourceData, definition.aliases);
    value.textContent = match ? formatValue(match.value) : 'N/D';
    item.append(label, value);
    container.append(item);
  }
}
