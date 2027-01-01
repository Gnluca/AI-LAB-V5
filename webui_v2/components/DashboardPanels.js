import { renderDataGrid } from './CardBase.js';
import { renderSemanticGrid } from './StatusPanel.js';

const semanticDefinitions = {
  system: [
    { label: 'CPU', aliases: ['cpu', 'cpu_usage', 'cpu_percent', 'cpu_load'] },
    { label: 'RAM', aliases: ['ram', 'memory_usage', 'ram_usage', 'ram_percent'] },
    { label: 'Disk', aliases: ['disk', 'disk_usage', 'disk_percent', 'storage_usage'] },
    { label: 'Ollama', aliases: ['ollama', 'ollama_status'] },
    { label: 'Model', aliases: ['model', 'model_name', 'loaded_model'] },
    { label: 'Runtime', aliases: ['runtime', 'runtime_status', 'runtime_health'] }
  ],
  governance: [
    { label: 'Governance Status', aliases: ['governance_status', 'governance'] },
    { label: 'LabManager', aliases: ['labmanager', 'labmanager_status', 'status'] },
    { label: 'Registry', aliases: ['registry', 'registry_status'] },
    { label: 'Fingerprint', aliases: ['fingerprint', 'fingerprint_status'] },
    { label: 'Passport Authority', aliases: ['passport_authority', 'passport_authority_status'] }
  ],
  factory: [
    { label: 'Factory Status', aliases: ['factory_status', 'status'] },
    {label: 'Registered Agents',aliases: ['agents','registered_agents','agent_count']},
    { label: 'Memory Records', aliases: ['memory_records', 'memory_record_count'] },
    { label: 'Model', aliases: ['model', 'model_name'] }
  ],
  memory: [
    { label: 'Status', aliases: ['status', 'memory_status'] },
    { label: 'Write Test', aliases: ['write_test', 'write_test_status'] },
    { label: 'Read Test', aliases: ['read_test', 'read_test_status'] },
    { label: 'Consistency', aliases: ['consistency', 'consistency_status'] },
    { label: 'Garbage Collection', aliases: ['garbage_collection', 'gc_status'] }
  ],
  inventory: [
    { label: 'Status', aliases: ['status', 'inventory_status'] },
    { label: 'Inventory Records',aliases: ['total_files','inventory_records','record_count','records']},
    { label: 'Drives', aliases: ['drives', 'drive_count'] }
  ],
  knowledge: [
    { label: 'Coverage', aliases: ['coverage', 'coverage_percent', 'knowledge_coverage'] },
    { label: 'Documents', aliases: ['documents', 'document_count'] },
    { label: 'Agents', aliases: ['agents', 'agent_count'] },
    { label: 'Endpoints', aliases: ['endpoints', 'endpoint_count'] }
  ],
  network: [
    { label: 'Node41', aliases: ['node41', 'node_41', 'node41_status'] },
    { label: 'Node56', aliases: ['node56', 'node_56', 'node56_status'] },
    { label: 'Service Discovery', aliases: ['service_discovery', 'discovery_status'] },
    { label: 'Active Agents', aliases: ['active_agents', 'agents_active'] }
  ]
};

const panelKeys = ['status', 'labmanagerStatus', 'factoryStatus', 'memoryAudit', 'inventoryAudit', 'knowledgeStatus', 'labmanagerNodes', 'networkDiscover', 'nodesStatus'];

function updatePanelState(key, result) {
  const chip = document.querySelector(`[data-panel-state="${key}"]`);
  if (!chip) return;
  chip.classList.remove('is-ok', 'is-error');
  if (result?.ok) {
    chip.textContent = 'ONLINE';
    chip.classList.add('is-ok');
  } else if (result) {
    chip.textContent = 'ERRORE';
    chip.classList.add('is-error');
  } else {
    chip.textContent = 'IN ATTESA';
  }
}

export function renderDashboardPanels(results) {
  for (const key of panelKeys) {
    const result = results[key];
    updatePanelState(key, result);
    const container = document.querySelector(`[data-endpoint-panel="${key}"]`);
    if (!container) continue;
    if (result?.ok) {
      renderDataGrid(container, result.data);
    } else if (result) {
      container.replaceChildren();
      const error = document.createElement('p');
      error.className = 'error-state';
      error.textContent = `Dati non disponibili: ${result.error}`;
      container.append(error);
    }
  }
  const networkChip = document.querySelector('[data-panel-state="network"]');
  if (networkChip) {
    const networkOk = results.nodesStatus?.ok || results.labmanagerNodes?.ok || results.networkDiscover?.ok;
    const networkError = !networkOk && (results.nodesStatus || results.labmanagerNodes || results.networkDiscover);
    networkChip.classList.remove('is-ok', 'is-error');
    networkChip.textContent = networkOk ? 'ONLINE' : (networkError ? 'ERRORE' : 'IN ATTESA');
    if (networkOk) networkChip.classList.add('is-ok');
    else if (networkError) networkChip.classList.add('is-error');
  }

  const bindings = [
    ['system-fields', 'system', ['status', 'hardware']],
    ['governance-fields', 'governance', ['labmanagerStatus']],
    ['factory-fields', 'factory', ['factoryStatus']],
    ['memory-fields', 'memory', ['memoryAudit']],
    ['inventory-fields', 'inventory', ['inventoryAudit']],
    ['knowledge-fields', 'knowledge', ['knowledgeStatus']],
    ['network-fields', 'network', ['labmanagerNodes', 'networkDiscover', 'nodesStatus']]
  ];
  for (const [id, definitionKey, sourceKeys] of bindings) {
    const target = document.getElementById(id);
    const source = {};
    for (const key of sourceKeys) if (results[key]?.ok) source[key] = results[key].data;
    renderSemanticGrid(target, source, semanticDefinitions[definitionKey]);
  }
}
