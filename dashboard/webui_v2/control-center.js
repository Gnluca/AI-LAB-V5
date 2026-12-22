'use strict';
const $ = s => document.querySelector(s);
const GOALS = ['Audit Laboratorio','Analizza Memoria','Analizza Rete','Controllo Hardware','Monitor Node56','Verifica Servizi','Aggiorna Registry','Sincronizza Node56','Aggiorna Knowledge Base','Health Check Completo'];
// GET endpoints that write or rebuild something: treated as actions.
const WRITING_GET = new Set(['/memory/test','/agent/memory/build','/agent/memory/rebuild','/agent/inventory/build']);
const EXAMPLES = {
  '/chat': {text:'Ciao'}, '/agent/architect': {text:'Descrivi la tua idea'}, '/factory/create': {name:'NuovoAgente', type:'monitor'},
  '/mpc/goal': {goal:'Audit Laboratorio', priority:5}, '/worker/execute': {task:'node_sync'},
  '/sync/identity': {node:'NODE41', role:'PRIMARY', ip:'192.168.1.41'}, '/control/loop/start': {interval:300}
};

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}
function log(message) {
  $('#logbox').prepend(el('div', {textContent: `${new Date().toLocaleTimeString('it-IT')}  ${message}`}));
}
const tone = v => /offline|error|failed|degraded|unreachable|unverified/i.test(v) ? 'bad'
  : /online|ok|healthy|active|success|running|attivo/i.test(v) ? 'ok' : 'warn';

async function api(path, method = 'GET', body) {
  const headers = {Accept: 'application/json'};
  if (method !== 'GET') {
    headers['X-AI-LAB-Control'] = '1';
  }
  if ($('#token').value) headers['X-AI-LAB-Token'] = $('#token').value;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const response = await fetch(path, {method, headers, body: body === undefined ? undefined : JSON.stringify(body)});
  const text = await response.text();
  let data; try { data = JSON.parse(text); } catch { data = text; }
  if (!response.ok) {
    const detail = data && data.detail ? data.detail : data;
    throw new Error(`${response.status}: ${typeof detail === 'string' ? detail : JSON.stringify(detail)}`);
  }
  return data;
}

/* ---- overview ---- */
async function refresh() {
  try {
    const status = await api('/status');
    $('#conn-label').textContent = 'Server raggiungibile';
    $('#conn-dot').style.background = 'var(--green)';
    for (const key of ['cpu','ram','disk']) {
      $('#' + key).textContent = `${status[key]}%`;
      $(`#${key}-bar`).style.width = `${Math.min(100, status[key])}%`;
    }
    $('#ollama').textContent = status.ollama.toUpperCase();
    $('#ollama').className = tone(status.ollama);
    $('#model').textContent = status.model;
    const [running, loop, mpc] = await Promise.all(
      ['/control/processes','/control/loop','/mpc/status'].map(p => api(p).catch(() => null)));
    $('#service-grid').replaceChildren(...(running?.processes ?? []).map(p =>
      el('article', {className: 'service', title: p.detail},
        el('div', {}, el('b', {textContent: p.name}), el('br'), el('small', {textContent: p.detail})),
        el('span', {className: `pill ${tone(p.status)}`, textContent: p.status}))));
    if (loop) {
      $('#loop-state').textContent = loop.running ? 'ATTIVO' : loop.busy ? 'IN ESECUZIONE' : 'FERMO';
      $('#loop-state').className = `pill ${loop.running || loop.busy ? 'ok' : 'warn'}`;
      $('#loop-info').textContent = `Cicli: ${loop.cycle}` + (loop.paused_by_game ? ` · in pausa per ${loop.paused_by_game}` : '') + (loop.last_error ? ` · errore: ${loop.last_error}` : '');
    }
    if (mpc) $('#mpc-info').textContent = `${mpc.goals} obiettivi · ${mpc.tasks} task in coda`;
    $('#updated').textContent = 'Aggiornato ' + new Date().toLocaleTimeString('it-IT');
  } catch (error) {
    $('#conn-label').textContent = 'Server non raggiungibile';
    $('#conn-dot').style.background = 'var(--red)';
    log(error.message);
  }
}

/* ---- last cognitive cycle, split in sections ---- */
function card(title, lines) {
  return el('article', {className: 'card'}, el('h3', {textContent: title}),
    el('ul', {}, ...(lines.length ? lines : ['Nessun dato']).map(line => el('li', {textContent: line}))));
}
function nodeHint(error = '') {
  if (/10061|refused/i.test(error)) return 'Connessione rifiutata: nessun servizio in ascolto sulla porta (o il firewall la rifiuta).';
  if (/timed? ?out/i.test(error)) return 'Tempo scaduto: nodo spento, IP errato o firewall.';
  return error.slice(0, 200);
}
function goalLines(value) {
  let data = value;
  if (typeof data === 'string') { try { data = JSON.parse(data); } catch { return [data]; } }
  const goals = Array.isArray(data) ? data : data?.goals ?? [];
  return goals.map(g => `${g.goal} (priorità ${g.priority})`);
}
async function loadCycle() {
  const [report, feedback] = await Promise.all(['/runtime/cognitive-report','/runtime/feedback'].map(p => api(p).catch(() => null)));
  const o = report?.observation;
  if (!o) {
    $('#cycle-time').textContent = 'nessun ciclo';
    $('#cycle-cards').replaceChildren(card('Risultato', ['Nessun ciclo registrato: premi "Un ciclo" nei Controlli.']));
    $('#cycle-raw-box').hidden = true;
    return;
  }
  const when = new Date(o.timestamp);
  $('#cycle-time').textContent = when.toLocaleString('it-IT');
  const node = o.node_details ?? {};
  const observation = [`Node56: ${o.node56}`, `Indirizzo: ${node.endpoint ?? 'N/D'}`,
    `CPU: ${o.cpu?.usage}%`, `RAM: ${o.memory?.usage}%`, `Ollama: ${o.ollama?.status}`,
    `Modelli: ${(o.ollama?.models ?? []).join(', ') || 'nessuno'}`];
  if (node.error) observation.push(nodeHint(node.error));
  const context = report.context ?? {};
  // Task results belong to this report only if saved after its observation.
  const last = Array.isArray(feedback) ? feedback.at(-1) : null;
  const results = last && new Date(last.timestamp) >= when ? last.results : [];
  $('#cycle-cards').replaceChildren(
    card('1. Osservazione', observation),
    card('2. Contesto', [`Stato: ${context.status}`, ...(context.problems ?? []).map(p => `Problema: ${p}`), ...(context.recommendations ?? []).map(r => `Consiglio: ${r}`)]),
    card('3. Ragionamento', goalLines(report.reasoning)),
    card('4. Obiettivi', goalLines(report.goals)),
    card('5. Task eseguiti', results.map(r => `${r.task ?? 'task'}: ${r.status}`)));
  $('#cycle-raw').textContent = JSON.stringify(report, null, 2);
  $('#cycle-raw-box').hidden = false;
}
async function loadNode() {
  const me = await api('/').catch(() => null);
  if (me?.node_id) $('#node-info').textContent = `Nodo ${me.node_id} (${me.role}) · ${location.host}`;
}

/* ---- controls ---- */
async function action(button, path, method = 'GET', body, question) {
  if (question && !confirm(question)) return;
  const out = $('#control-out');
  out.hidden = false; out.textContent = `${method} ${path}…`; button.disabled = true;
  try {
    out.textContent = `${method} ${path}\n` + JSON.stringify(await api(path, method, body), null, 2);
    log(`${method} ${path} completato`);
  } catch (error) {
    out.textContent = `${method} ${path}\nErrore ${error.message}`;
    log(`${method} ${path}: ${error.message}`);
  } finally { button.disabled = false; refresh(); loadCycle(); }
}
function initControls() {
  $('#mpc-goal').append(...GOALS.map(g => el('option', {textContent: g})));
  document.querySelectorAll('[data-loop]').forEach(button => button.onclick = () => {
    const kind = button.dataset.loop;
    action(button, `/control/loop/${kind}`, 'POST',
      kind === 'start' ? {interval: Number($('#loop-interval').value)} : undefined,
      kind === 'stop' ? undefined : 'Il ciclo cognitivo crea obiettivi ed esegue i task in coda. Continuare?');
  });
  $('#mpc-add').onclick = e => action(e.target, '/mpc/goal', 'POST', {goal: $('#mpc-goal').value, priority: Number($('#mpc-priority').value)});
  $('#mpc-exec').onclick = e => action(e.target, '/mpc/execute', 'POST');
  $('#f-create').onclick = e => action(e.target, '/factory/create', 'POST', {name: $('#f-name').value.trim(), type: $('#f-type').value.trim()}, 'Creare il nuovo agente in projects/?');
  $('#mem-search').onclick = e => action(e.target, '/memory/search?q=' + encodeURIComponent($('#mem-q').value));
  $('#net-scan').onclick = e => action(e.target, '/network/scan');
  $('#agenda-run').onclick = e => action(e.target, '/agenda/run', 'POST');
}

/* ---- chat ---- */
let history = [];
let session = 0;
function bubble(text, kind) {
  const node = el('div', {className: `bubble ${kind}`, textContent: text});
  $('#messages').append(node);
  $('#messages').scrollTop = $('#messages').scrollHeight;
  return node;
}
function newChat() {
  history = []; session += 1;
  $('#messages').replaceChildren();
  bubble('Ciao! Sono l\'assistente AI-LAB. Chiedimi dello stato del server o di qualsiasi altra cosa.', 'assistant');
}
async function loadModels() {
  const info = await api('/chat/models').catch(() => null);
  const names = info?.models?.length ? info.models : [info?.default ?? 'llama3.1'];
  $('#chat-model').replaceChildren(...names.map(n => el('option', {textContent: n, value: n, selected: n.split(':')[0] === info?.default || n === info?.default})));
  if (info && !info.online) bubble('Ollama non risponde: avvialo (ollama serve) e scarica il modello (ollama pull ' + info.default + '), poi ricarica la pagina.', 'error');
}
async function send(event) {
  event.preventDefault();
  const input = $('#chat-input'), text = input.value.trim(), current = session;
  if (!text || $('#send').disabled) return;
  bubble(text, 'user'); input.value = ''; $('#send').disabled = true;
  const waiting = bubble('Sto scrivendo…', 'assistant');
  try {
    const data = await api('/chat', 'POST', {text, history: history.slice(-20), model: $('#chat-model').value, include_status: $('#chat-context').checked});
    if (current !== session) return;
    waiting.textContent = data.response;
    history.push({role: 'user', content: text}, {role: 'assistant', content: data.response.slice(0, 20000)});
  } catch (error) {
    if (current !== session) return;
    waiting.className = 'bubble error';
    waiting.textContent = 'Errore ' + error.message;
    input.value = text;
  } finally { $('#send').disabled = false; input.focus(); }
}

/* ---- every request published by the server ---- */
const reads = [];
function apiCard(path, method, operation) {
  const writes = method !== 'GET' || WRITING_GET.has(path);
  const params = (operation.parameters || []).filter(p => p.in === 'path' || p.in === 'query');
  const fields = params.map(p => ({p, input: el('input', {placeholder: p.required ? 'obbligatorio' : 'facoltativo'})}));
  const body = operation.requestBody ? el('textarea', {rows: 3, value: JSON.stringify(EXAMPLES[path] ?? {}, null, 2)}) : null;
  if (body) body.setAttribute('aria-label', 'Corpo JSON');
  const result = el('pre', {hidden: true});
  const state = el('span', {className: 'pill'});
  const button = el('button', {className: writes ? 'btn' : 'btn primary', textContent: 'Esegui'});
  async function run(ask) {
    let url = path; const query = new URLSearchParams(); let payload;
    try {
      for (const {p, input} of fields) {
        const value = input.value.trim();
        if (!value && p.required) throw new Error(`Compila il campo ${p.name}`);
        if (p.in === 'path') url = url.replace(`{${p.name}}`, encodeURIComponent(value));
        else if (value) query.set(p.name, value);
      }
      if (body) payload = JSON.parse(body.value || '{}');
      if (ask && writes && !confirm(`Eseguire ${method} ${path}? Può modificare dati o avviare un processo.`)) return;
      button.disabled = true;
      const data = await api(url + (query.size ? '?' + query : ''), method, payload);
      result.textContent = JSON.stringify(data, null, 2);
      state.textContent = 'OK'; state.className = 'pill ok';
      return true;
    } catch (error) {
      result.textContent = error.message;
      state.textContent = 'ERRORE'; state.className = 'pill bad';
      log(`${method} ${path}: ${error.message}`);
      return false;
    } finally { result.hidden = !result.textContent; button.disabled = false; }
  }
  button.onclick = () => run(true);
  if (!writes && !params.some(p => p.required)) reads.push(() => run(false));
  const card = el('article', {className: 'api-card'},
    el('div', {className: 'api-head'}, el('span', {className: `method ${method.toLowerCase()}`, textContent: method}), el('code', {textContent: path}),
      el('span', {className: `pill ${writes ? 'warn' : ''}`, textContent: writes ? 'AZIONE' : 'LETTURA'}), state, button),
    ...fields.map(({p, input}) => el('label', {}, p.name, input)), ...(body ? [body] : []), result);
  card.dataset.search = `${method} ${path}`.toLowerCase();
  return card;
}
async function loadApi() {
  try {
    const schema = await api('/openapi.json');
    const groups = new Map(); let total = 0;
    for (const [path, methods] of Object.entries(schema.paths).sort()) {
      for (const [method, operation] of Object.entries(methods)) {
        const area = path.split('/')[1] || 'root';
        if (!groups.has(area)) groups.set(area, []);
        groups.get(area).push(apiCard(path, method.toUpperCase(), operation)); total += 1;
      }
    }
    $('#route-count').textContent = `${total} richieste`;
    $('#api-list').replaceChildren(...[...groups].map(([area, cards]) =>
      el('details', {}, el('summary', {textContent: `/${area} (${cards.length})`}), ...cards)));
  } catch (error) { $('#api-list').textContent = 'Impossibile leggere /openapi.json: ' + error.message; }
}
function filterApi() {
  const q = $('#api-filter').value.trim().toLowerCase();
  for (const group of document.querySelectorAll('#api-list details')) {
    let visible = 0;
    for (const card of group.querySelectorAll('.api-card')) { card.hidden = !card.dataset.search.includes(q); visible += !card.hidden; }
    group.hidden = !visible; group.open = Boolean(q) && visible > 0;
  }
}
async function runAll(event) {
  event.target.disabled = true;
  let ok = 0;
  for (const [index, run] of reads.entries()) {
    $('#run-summary').textContent = `Lettura ${index + 1} di ${reads.length}…`;
    ok += await run() ? 1 : 0;
  }
  $('#run-summary').textContent = `${ok} letture riuscite su ${reads.length}. "OK" indica che il server ha risposto, non che il servizio descritto sia sano.`;
  event.target.disabled = false;
}

initControls();
newChat();
$('#chat-form').onsubmit = send;
$('#chat-input').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('#chat-form').requestSubmit(); } };
$('#chat-new').onclick = newChat;
$('#refresh').onclick = refresh;
$('#clear-log').onclick = () => $('#logbox').replaceChildren();
$('#api-filter').oninput = filterApi;
$('#run-all').onclick = runAll;
refresh(); loadNode(); loadCycle(); loadModels(); loadApi();
setInterval(() => { if (!document.hidden) { refresh(); loadCycle(); } }, 15000);
