/* Вкладки «Устройство» и «Динамика развилок» (v0.4). Использует api/esc/state/toast из app.js. */
let dev = null, events = [], dynT = null, dynTimer = null;
const STX = {ДОСТАТОЧНО: 'good', ДОСТАТОЧНО_СРЕДИ_ПРОВЕРЯЕМЫХ: 'good', ШАГ: 'neutral', НЕРАЗЛИЧИМО: 'warn', ПЕРЕСМОТР: 'warn', ИЗОЛЯЦИЯ_ОТКРЫТА: 'warn', ПОДМЕНА: 'bad', НУЖНЫ_ТЕСТЫ: 'warn', НУЖНО_БОЛЬШЕ_ГИПОТЕЗ: 'warn'};
const hyps = () => (state && state.hypothesis_reports || []).map(r => ({ id: r.hypothesis_id, name: r.versions[r.versions.length - 1].statement }));
async function loadDevice() { dev = await api('/api/device'); events = (await api('/api/events')).events; renderDevice(); renderDynamics(); }
const _refresh = refresh; refresh = async function () { await _refresh(); await loadDevice(); };
function renderDevice() {
  const P = $('#tab-device'); if (!P || !dev) return;
  const H = hyps(), C = dev.contests, K = dev.carriers;
  P.innerHTML = `<div class="row-head"><div><h2>Устройство: единый алгоритм</h2><p class="hint">Шаг: выбрать тест, сильнее всего различающий гипотезы на единицу затрат → измерить насосом (снимок носителя в журнал) → записать → пересчитать → повторять. Слово без снимка веса не двигает. Веса — интервал по допущенной сетке ε, не вероятность истины.</p></div></div>
  <div class="two-col"><article class="panel"><h3>1. Носитель</h3><form id="dvCarrier"><label>Имя<input name="carrier" required></label><label>Источник (путь | URL | git:путь)<input name="source" required></label><label>Группа зависимости (если два носителя от одного владельца — одинаковая)<input name="dependency_group"></label><button>Объявить</button></form>
  <div class="small">${K.map(k => `${esc(k.carrier)} → ${esc(k.source)} · группа ${esc(k.dependency_group)}`).join('<br>') || 'нет носителей'}</div></article>
  <article class="panel"><h3>2. Состязание гипотез (≥2 несовместимых)</h3><form id="dvContest"><label>Название<input name="name"></label>${H.length ? H.map(h => `<label><input type="checkbox" name="h" value="${esc(h.id)}"> ${esc(h.name.slice(0, 80))}</label>`).join('') : '<div class="empty">Сначала создайте утверждения-гипотезы и зафиксируйте их версии (вкладка «Гипотезы и испытания»).</div>'}<button>Создать</button></form></article></div>
  <article class="panel spaced"><h3>3. Различающий тест</h3><form id="dvDisc"><label>Состязание<select name="contest_id" id="dvDiscC">${C.map(c => `<option value="${esc(c.contest_id)}">${esc(c.name)}</option>`).join('')}</select></label>
  <label>Название<input name="title"></label><label>Носитель<select name="carrier">${K.map(k => `<option>${esc(k.carrier)}</option>`).join('')}</select></label>
  <label>Проверка: contains ТЕКСТ | lacks ТЕКСТ | lines &gt;= N<input name="check" required></label><label>Стоимость<input name="cost" type="number" min="0.1" step="0.1" value="1"></label>
  <div id="dvPred"></div><button>Добавить тест</button></form></article>
  <h3 class="spaced">Состязания</h3>${C.map(c => `<article class="panel spaced"><div class="row-head"><strong>${esc(c.name)}</strong><span class="tag ${STX[c.status] || ''}">${esc(c.status)}</span></div>
   <p>${esc(c.text)}</p><span class="small">Оператор: ${esc(c.op)} · практики матрицы: ${(c.operator_practices[c.op] || []).join(', ')} · независимых свидетелей: ${c.independent_witnesses ?? 0}</span>
   ${(c.weights || []).map(w => `<div class="item"><b>${esc(w.statement)}</b><span class="small">вес по сетке ε: ${w.w_interval_over_eps_grid[0]}–${w.w_interval_over_eps_grid[1]} · опровергнута: ${w.contradicted_by} · совпавших независимых групп: ${w.matched_independent_groups}</span></div>`).join('')}
   ${(c.untestable_members || []).length ? `<div class="small">Непроверяемы набором (нет прогнозов): ${c.untestable_members.map(u => esc(u.statement)).join('; ')}</div>` : ''}
   ${c.context_gaps ? `<div class="small">Незакрытый контекст: ${c.context_gaps.map(esc).join(', ')}</div>` : ''}
   <p><button data-step="${esc(c.contest_id)}">Сделать шаг (пульс + измерение)</button></p>
   <form data-member="${esc(c.contest_id)}"><select name="hypothesis_id">${c.members.map(m => `<option value="${esc(m.hypothesis_id)}">${esc(m.statement.slice(0, 50))}${m.vetoed ? ' (вето)' : ''}</option>`).join('')}${H.map(h => `<option value="${esc(h.id)}">+ ${esc(h.name.slice(0, 50))}</option>`).join('')}</select><select name="action"><option value="add">inject: добавить (Случай)</option><option value="veto">veto</option></select><input name="reason" placeholder="причина вето"><button>Записать</button></form></article>`).join('') || '<div class="empty">Состязаний нет.</div>'}`;
  const fillPred = () => { const c = C.find(x => x.contest_id === $('#dvDiscC').value); $('#dvPred').innerHTML = c ? c.members.filter(m => !m.vetoed).map(m => `<label>${esc(m.statement.slice(0, 60))}<select data-pred="${esc(m.hypothesis_id)}"><option>unknown</option><option>yes</option><option>no</option></select></label>`).join('') : ''; };
  if ($('#dvDiscC')) { $('#dvDiscC').onchange = fillPred; fillPred(); }
  const go = async (fn, ok) => { try { await fn(); await refresh(); toast(ok); } catch (e) { toast(e.message, true); } };
  $('#dvCarrier').onsubmit = e => { e.preventDefault(); const d = formObject(e.target); go(() => api('/api/device/carrier', d), 'Носитель объявлен.'); };
  $('#dvContest').onsubmit = e => { e.preventDefault(); const f = e.target; go(() => api('/api/device/contest', { name: f.name.value, hypothesis_ids: [...f.querySelectorAll('input[name=h]:checked')].map(x => x.value) }), 'Состязание создано.'); };
  $('#dvDisc').onsubmit = e => { e.preventDefault(); const f = e.target, preds = {}; f.querySelectorAll('[data-pred]').forEach(s => preds[s.dataset.pred] = s.value);
    go(() => api('/api/device/discriminator', { contest_id: f.contest_id.value, title: f.title.value, carrier: f.carrier.value, check: f.check.value, cost: Number(f.cost.value), predictions: preds }), 'Тест добавлен.'); };
  P.querySelectorAll('[data-step]').forEach(b => b.onclick = () => go(() => api('/api/device/step', { contest_id: b.dataset.step }), 'Шаг записан в журнал.'));
  P.querySelectorAll('[data-member]').forEach(f => f.onsubmit = e => { e.preventDefault(); const d = formObject(f); go(() => api('/api/device/member', { contest_id: f.dataset.member, ...d }), 'Записано.'); });
}
/* Динамика: тот же сценарий VERS=FORK, но из РЕАЛЬНЫХ событий журнала, а не из демо-сценария. t = номер события (порядок, не секунды). */
function renderDynamics() {
  const P = $('#tab-dynamics'); if (!P) return;
  const max = events.length ? events[events.length - 1].seq : 0; if (dynT === null || dynT > max) dynT = max;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const lanes = ['PID1']; events.filter(e => e.kind === 'FORK_CREATED').forEach(e => lanes.push(e.payload.branch_id));
  const lane = {}; lanes.forEach((l, i) => lane[l] = 60 + i * 46); const dev_y = 60 + lanes.length * 46 + 10, X = s => 90 + (max > 1 ? (s - 1) / (max - 1) : 0) * 760, claimLane = {};
  events.filter(e => e.kind === 'CLAIM_CREATED').forEach(e => claimLane[e.payload.claim_id] = e.payload.branch_id);
  const sv = [`<text x="8" y="22" font-size="12" fill="currentColor">PID0 · БЫТИЕ (вся картина внутри)</text>`, ...lanes.map(l => `<line x1="90" x2="860" y1="${lane[l]}" y2="${lane[l]}" stroke="currentColor" opacity=".18"/><text x="6" y="${lane[l] + 4}" font-size="11" fill="currentColor">${esc(l === 'PID1' ? 'PID1 · СОЗНАНИЕ' : l.slice(0, 14))}</text>`), `<text x="6" y="${dev_y + 4}" font-size="11" fill="currentColor">устройство</text>`];
  const list = [];
  events.filter(e => e.seq <= dynT).forEach(e => { const p = e.payload, x = X(e.seq); let t = '';
    if (e.kind === 'FORK_CREATED') { t = `<path d="M${x} ${lane[p.parent_id] ?? lane.PID1} L${x + 18} ${lane[p.branch_id]}" stroke="#126e67" stroke-width="2" fill="none"/><text x="${x + 4}" y="${lane[p.branch_id] - 8}" font-size="10" fill="#126e67">VERS=FORK</text>`; list.push(`${e.seq}: развилка ${p.name}`); }
    else if (e.kind === 'CLAIM_CREATED') { t = `<circle cx="${x}" cy="${lane[p.branch_id] ?? lane.PID1}" r="5" fill="#174ea6"/>`; list.push(`${e.seq}: утверждение «${(p.statement || '').slice(0, 40)}»`); }
    else if (e.kind === 'CONTRADICTION_RECORDED') { const a = lane[claimLane[p.claim_a]] ?? lane.PID1, b = lane[claimLane[p.claim_b]] ?? lane.PID1; t = `<path d="M${x} ${a} L${x} ${b}" stroke="#a42e31" stroke-dasharray="4 3" stroke-width="2"/>`; list.push(`${e.seq}: противоречие сохранено (не разрешено)`); }
    else if (e.kind === 'EVIDENCE_LINKED') { t = `<rect x="${x - 4}" y="${(lane[claimLane[p.claim_id]] ?? lane.PID1) - 4}" width="8" height="8" fill="#176b42"/>`; }
    else if (e.kind === 'MEASUREMENT_TAKEN') { t = `<path d="M${x} ${dev_y - 6} l6 6 l-6 6 l-6 -6z" fill="${p.outcome === 'yes' ? '#176b42' : p.outcome === 'no' ? '#a42e31' : '#9a6400'}"/>`; list.push(`${e.seq}: измерение насосом → ${p.outcome}`); }
    else if (e.kind === 'DEVICE_STEP') { t = `<circle cx="${x}" cy="${dev_y}" r="3" fill="currentColor"/>`; list.push(`${e.seq}: шаг устройства → ${p.status}`); }
    sv.push(t); });
  sv.push(`<line x1="${X(dynT)}" x2="${X(dynT)}" y1="30" y2="${dev_y + 14}" stroke="currentColor" opacity=".4"/>`);
  P.innerHTML = `<div class="row-head"><div><h2>Динамика развилок из журнала</h2><p class="hint">Все траектории выходят из PID1; ось — порядок событий (не секунды). Красный пунктир — сохранённое противоречие между ветвями; ромбы — измерения насоса. «Слияние в новую форму» не рисуется: оно не записано в журнале и не выдумывается.</p></div></div>
  <article class="panel"><svg viewBox="0 0 870 ${dev_y + 30}" width="100%" role="img" aria-label="Развилки от PID1 по событиям журнала" style="color:var(--ink)">${sv.join('')}</svg>
  <label>t = событие ${dynT} из ${max}<input id="dynSlider" type="range" min="0" max="${max}" value="${dynT}" style="width:100%"></label>
  <button id="dynPlay" ${reduce || !max ? 'disabled' : ''}>${dynTimer ? 'Пауза' : 'Пуск'}</button> ${reduce ? '<span class="small">Анимация отключена настройкой системы; используйте ползунок.</span>' : ''}</article>
  <article class="panel spaced" aria-live="polite"><div class="small">${list.slice(-12).map(esc).join('<br>') || 'Событий пока нет.'}</div></article>`;
  $('#dynSlider').oninput = e => { dynT = Number(e.target.value); renderDynamics(); };
  $('#dynPlay').onclick = () => { if (dynTimer) { clearInterval(dynTimer); dynTimer = null; renderDynamics(); return; } if (dynT >= max) dynT = 0; dynTimer = setInterval(() => { dynT++; if (dynT >= max) { clearInterval(dynTimer); dynTimer = null; } renderDynamics(); }, 500); renderDynamics(); };
}
loadDevice().catch(e => toast(e.message, true));
