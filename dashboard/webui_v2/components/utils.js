export function normalizeKey(value) {
  return String(value ?? '').toLowerCase().replace(/[^a-z0-9]/g, '');
}

export function flattenPayload(value, maxEntries = 80, maxDepth = 5) {
  const output = [];
  const visit = (node, prefix, depth) => {
    if (output.length >= maxEntries) return;
    if (node === null || node === undefined || typeof node !== 'object') {
      output.push({ key: prefix || 'value', value: node });
      return;
    }
    if (depth >= maxDepth) {
      output.push({ key: prefix || 'value', value: '[contenuto annidato]' });
      return;
    }
    const entries = Array.isArray(node) ? node.map((item, index) => [String(index), item]) : Object.entries(node);
    if (!entries.length) {
      output.push({ key: prefix || 'value', value: Array.isArray(node) ? '[]' : '{}' });
      return;
    }
    for (const [key, child] of entries) {
      if (output.length >= maxEntries) break;
      visit(child, prefix ? `${prefix}.${key}` : key, depth + 1);
    }
  };
  visit(value, '', 0);
  if (output.length >= maxEntries) output.push({ key: '…', value: 'Elenco abbreviato' });
  return output;
}

export function findField(root, aliases) {
  const wanted = new Set(aliases.map(normalizeKey));
  const visit = (node) => {
    if (node === null || node === undefined || typeof node !== 'object') return null;
    const entries = Array.isArray(node) ? node.map((value, index) => [String(index), value]) : Object.entries(node);
    for (const [key, value] of entries) {
      if (wanted.has(normalizeKey(key)) && value !== undefined && value !== null) return { found: true, value };
    }
    for (const [, value] of entries) {
      const match = visit(value);
      if (match) return match;
    }
    return null;
  };
  return visit(root);
}

export function formatValue(value) {
  if (value === null || value === undefined || value === '') return 'N/D';
  if (typeof value === 'boolean') return value ? 'Sì' : 'No';
  if (Array.isArray(value)) return `${value.length} elementi`;
  if (typeof value === 'object') {
    try { return JSON.stringify(value); } catch { return '[dato non serializzabile]'; }
  }
  return String(value);
}
