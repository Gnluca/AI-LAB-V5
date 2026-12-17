import { findField, formatValue } from './utils.js';

const kpis = [
  {id: 'active-agents',sources: ['factoryStatus', 'networkDiscover', 'knowledgeStatus'],aliases: ['agents','active_agents','agents_active','active_agent_count']},
  { id: 'knowledge-coverage', sources: ['knowledgeStatus'], aliases: ['coverage', 'coverage_percent', 'knowledge_coverage', 'coverage_pct'], percent: true },
  {id: 'connected-nodes',sources: ['networkDiscover', 'labmanagerNodes'],aliases: ['nodes','connected_nodes','connected_node_count','nodes_connected']},
  {id: 'runtime-health',sources: ['status'],aliases: ['runtime','runtime_health','health_score','runtime_status']}];

function displayMetric(value, percent = false) {
  if (Array.isArray(value)) return String(value.length);
  if (percent && typeof value === 'number') {
    const normalized = value >= 0 && value <= 1 ? value * 100 : value;
    return `${Number(normalized.toFixed(1))}%`;
  }
  return formatValue(value);
}

export function renderKpis(results) {
  for (const item of kpis) {
    const target = document.querySelector(`[data-kpi="${item.id}"]`);
    if (!target) continue;
    let match = null;
    for (const sourceKey of item.sources) {
      const source = results[sourceKey];
      if (!source?.ok) continue;
      match = findField(source.data, item.aliases);
      if (match) break;
    }
    target.textContent = match ? displayMetric(match.value, item.percent) : 'N/D';
  }
}
