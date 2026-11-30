const $ = (s, root=document) => root.querySelector(s);
const $$ = (s, root=document) => [...root.querySelectorAll(s)];
let state = null;
let scalarRegistry = null;
const esc = (x='') => String(x).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function toast(msg, bad=false){const t=$('#toast');t.textContent=msg;t.classList.toggle('toast-bad',bad);t.classList.add('show');setTimeout(()=>t.classList.remove('show'),3200)}
async function api(url, data){const r=await fetch(url,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});const j=await r.json();if(!r.ok)throw new Error(j.error||`HTTP ${r.status}`);return j}
function formObject(form){return Object.fromEntries(new FormData(form).entries())}
function options(sel, items, key, label, placeholder){const old=sel.value;sel.innerHTML=placeholder?`<option value="">${esc(placeholder)}</option>`:'';items.forEach(x=>{const o=document.createElement('option');o.value=x[key];o.textContent=label(x);sel.appendChild(o)});if(items.some(x=>x[key]===old))sel.value=old}
function render(){if(!state)return;
  $('#integrity').textContent=state.integrity.ok?`ЖУРНАЛ ЦЕЛ: ${state.event_count} событий`:`ОШИБКА ЖУРНАЛА: ${state.integrity.reason}`;
  $('#integrity').className='status '+(state.integrity.ok?'ok':'bad');
  $('#eventMeta').textContent=`Событий: ${state.event_count} · head: ${(state.head_hash||'').slice(0,16)}…`;
  const branches=state.branches.filter(b=>b.id!=='PID1');
  $('#forkCount').textContent=branches.length;
  $('#branchList').innerHTML=[`<div class="item"><strong>PID1 — СОЗНАНИЕ</strong><span class="tag good">ЕДИНСТВЕННАЯ ТОЧКА</span><span class="meta">PID0 → PID1</span><span class="small">Все развилки имеют путь происхождения от PID1.</span></div>`,...branches.map(b=>`<div class="item"><strong>${esc(b.name)}</strong><span class="meta">${esc(b.id)} · родитель: ${esc(b.parent_id)}</span><span class="branch-path">${(b.path_to_pid1||[]).map(esc).join(' → ')}</span><span class="small">${esc(b.description||'')}</span></div>`)].join('');
  options($('#forkParent'),[{id:'PID1',name:'PID1 — единственная точка'},...branches.map(b=>({id:b.id,name:b.name}))],'id',x=>`${x.id} · ${x.name}`);
  options($('#claimBranch'),[{id:'PID1',name:'PID1'},...branches.map(b=>({id:b.id,name:b.name}))],'id',x=>`${x.id} · ${x.name}`);
  const claims=state.claims;
  $('#claimCount').textContent=claims.length;
  $('#claimList').innerHTML=claims.length?claims.map(c=>`<div class="item"><strong>${esc(c.statement)}</strong><div><span class="tag">${esc(c.kind)}</span><span class="tag ${c.context_gaps.length?'warn':'good'}">${c.context_gaps.length?'контекст неполон':'поля контекста записаны'}</span></div><span class="meta">${esc(c.claim_id)} · ${esc(c.branch_id)} · ${esc(c.status)}</span><span class="small">Пробелы: ${c.context_gaps.length?c.context_gaps.map(esc).join(', '):'не выявлены по заданным полям'}</span><span class="small">Свидетельств: ${(c.evidence||[]).length}</span></div>`).join(''):'<div class="empty">Утверждений пока нет.</div>';
  const claimOpts=claims.map(c=>({id:c.claim_id,name:c.statement}));
  for(const id of ['#claimA','#claimB','#evidenceClaim']) options($(id),claimOpts,'id',x=>`${x.id} · ${x.name.slice(0,90)}`,'Выберите утверждение');
  const hypothesisClaims=claims.filter(c=>c.kind==='hypothesis').map(c=>({id:c.claim_id,name:c.statement}));
  options($('#hypothesisClaim'),hypothesisClaims,'id',x=>`${x.id} · ${x.name.slice(0,80)}`,'Выберите утверждение-гипотезу');
  const reports=state.hypothesis_reports||[];
  const latestHyp=reports.map(r=>({id:r.hypothesis_id,name:`${r.hypothesis_id} · версия ${r.latest_version}`}));
  options($('#revisionHypothesis'),latestHyp,'id',x=>x.name,'Выберите гипотезу');
  const versions=reports.flatMap(r=>r.versions.map(v=>({version_key:`${r.hypothesis_id}|${v.model_hash}`,name:`${r.hypothesis_id}@v${v.version}: ${v.statement}`,model_hash:v.model_hash,hypothesis_id:r.hypothesis_id,version:v.version})));
  options($('#testHypothesis'),versions,'version_key',x=>`${x.hypothesis_id}@v${x.version} · ${x.statement||x.name}`,'Выберите версию гипотезы');
  options($('#observationTest'),state.tests||[],'test_id',x=>`${x.test_id} · ${x.title}`,'Выберите тест');
  options($('#observationSource'),state.sources,'source_id',x=>`${x.source_id} · ${x.name}`,'Источник не выбран');
  options($('#scalarSource'),state.sources,'source_id',x=>`${x.source_id} · ${x.name}`,'Выберите ранее сохранённый источник');
  $('#hypothesisReport').innerHTML=reports.length?reports.map(r=>`<div class="item"><strong>${esc(r.hypothesis_id)} · последняя версия v${r.latest_version}</strong>${r.versions.map(v=>`<div class="item nested"><span class="tag ${v.version===r.latest_version?'good':'neutral'}">H@v${v.version}</span><span class="meta">model hash ${esc(v.model_hash)}</span><b>${esc(v.statement)}</b><span class="small">Тестов: ${v.tests.length} · Наблюдений: ${v.observations.length}</span>${v.repeated_dependency_groups.length?`<span class="tag warn">Повторные группы: ${v.repeated_dependency_groups.map(esc).join(', ')}</span>`:''}${v.observations.map(o=>`<div class="small">${esc(o.test_id)} / ${esc(o.observation_id)}: ожидаемо ${esc(o.expected)}, получено ${esc(o.actual)} — <b>${esc(o.comparison)}</b> · группа ${esc(o.dependency_group)}</div>`).join('')}</div>`).join('')}</div>`).join(''):'<div class="empty">Гипотезы пока не зарегистрированы. Создайте утверждение типа «Гипотеза» и зафиксируйте его версию.</div>';
  $('#contradictionList').innerHTML=state.contradictions.length?state.contradictions.map(r=>`<div class="item"><span class="tag warn">ПРОТИВОРЕЧИЕ СОХРАНЕНО</span><span class="meta">${esc(r.claim_a)} ↔ ${esc(r.claim_b)}</span>${esc(r.description||'')}<span class="small">${esc(r.resolution)}</span></div>`).join(''):'<div class="empty">Противоречий пока не зарегистрировано.</div>';
  options($('#evidenceSource'),state.sources,'source_id',x=>`${x.source_id} · ${x.name}`,'Выберите источник');
  $('#sourceList').innerHTML=state.sources.length?state.sources.map(s=>`<div class="item"><strong>${esc(s.name)}</strong><span class="meta">${esc(s.source_id)} · SHA-256 ${esc(s.blob_sha256)}</span><span class="small">${esc(s.source_label||'')}</span></div>`).join(''):'<div class="empty">Источников пока нет.</div>';
  const scalarRows=state.scalar_measurements||[];
  $('#scalarMeasurementCount').textContent=scalarRows.length;
  $('#scalarMeasurementList').innerHTML=scalarRows.length?scalarRows.slice().reverse().map(m=>`<div class="item"><strong>${esc(m.metric_title)}</strong><span class="tag ${['MEASURED','ESTIMATED','PROXY'].includes(m.status)?'good':'warn'}">${esc(m.status)}</span><span class="meta">${esc(m.measurement_id)} · событие #${m.event_seq} · ${esc(m.metric_id)} · реестр ${esc(m.metric_registry_version)}</span><div><b>${m.value===null||m.value===undefined?'—':esc(m.value)} ${esc(m.unit||'')}</b> ${esc(m.variant||'')}</div><span class="small">Объект: ${esc(m.object_scope)} · окно: ${esc(m.time_window||'не указано')}</span><span class="small">Метод: ${esc(m.method||m.status_reason||'не применимо')} · источник: ${esc(m.source_id||'не привязан')} · группа зависимости: ${esc(m.dependency_group||'не указана')}</span>${m.context_gaps?.length?`<span class="tag warn">Пробелы контекста: ${m.context_gaps.map(esc).join(', ')}</span>`:'<span class="tag good">Контекстные поля заполнены / явно применимы</span>'}<span class="small">SHA источника: ${esc(m.source_sha256||'нет')} · SHA события: ${esc(m.event_hash||'')}</span>${m.status_reason?`<span class="small">Причина: ${esc(m.status_reason)}</span>`:''}${m.uncertainty?`<span class="small">Неопределённость: ${esc(m.uncertainty)}</span>`:''}</div>`).join(''):'<div class="empty">Измерений пока нет. Сначала выберите применимую практику, затем зафиксируйте фактическое значение или явный статус отсутствия измерения.</div>';
  $('#samplingList').innerHTML=state.sampling_plans.length?state.sampling_plans.map(p=>`<div class="item"><strong>${esc(p.population)}</strong><span class="tag">${esc(p.method)}</span><span class="tag">${esc(p.estimand)}</span><span class="meta">${esc(p.sampling_plan_id)} · единица: ${esc(p.unit)}</span><span class="small">Исход: ${esc(p.outcome)} · n: ${esc(p.planned_n||'не задано')}</span>${p.bias_warning?`<span class="small">⚠ ${esc(p.bias_warning)}</span>`:''}${p.analysis_warning?`<span class="small">⚠ ${esc(p.analysis_warning)}</span>`:''}</div>`).join(''):'<div class="empty">Планы выборки пока не созданы.</div>';
  const audit=state.audit;
  $('#auditSummary').innerHTML=`<div class="definition"><b>Проверено утверждений:</b> ${audit.claims.length}. <b>Сохранено противоречий:</b> ${audit.contradictions.length}. Аудит не ранжирует ветви и не объявляет истину.</div>`;
  $('#auditList').innerHTML=audit.claims.length?audit.claims.map(a=>`<div class="item"><strong>${esc(a.claim_id)}</strong><span class="tag ${a.gaps.length?'warn':'good'}">${esc(a.status)}</span><span class="small">${a.gaps.length?'Незакрытые поля: '+a.gaps.map(esc).join(', '):'Пробелы в заданных полях не выявлены'}</span></div>`).join(''):'<div class="empty">Нет утверждений для аудита.</div>';
  $('#verifyDetail').innerHTML=`<span class="tag ${state.integrity.ok?'good':'bad'}">${state.integrity.ok?'CHAIN_OK':'CHAIN_ERROR'}</span><span class="meta">${esc(state.integrity.head||state.integrity.reason||'')}</span>`;
}
async function refresh(){state=await api('/api/state');state.audit=await api('/api/audit');render()}
function wire(formId,url,mapper){$(formId).addEventListener('submit',async e=>{e.preventDefault();try{const d=formObject(e.currentTarget);await api(url,mapper?mapper(d):d);e.currentTarget.reset();await refresh();toast('Запись сохранена в журнале.')}catch(err){toast(err.message,true)}})}
wire('#forkForm','/api/forks');
wire('#claimForm','/api/claims',d=>({branch_id:d.branch_id,statement:d.statement,kind:d.kind,context:Object.fromEntries(['scope','conditions','relations','transformations','history','scale','measurement','boundary'].map(k=>[k,d[k]||'']))}));
wire('#sourceForm','/api/sources');
wire('#evidenceForm','/api/evidence');
wire('#contradictionForm','/api/contradictions');
wire('#samplingForm','/api/sampling-plans',d=>({...d,planned_n:d.planned_n?Number(d.planned_n):null}));
wire('#hypothesisForm','/api/hypotheses',d=>({claim_id:d.claim_id,domain:d.domain,assumptions:{notes:d.assumptions_text||''}}));
wire('#revisionForm','/api/hypotheses/revise',d=>{const r=(state.hypothesis_reports||[]).find(x=>x.hypothesis_id===d.hypothesis_id);return {hypothesis_id:d.hypothesis_id,previous_model_hash:r.latest_model_hash,statement:d.statement,domain:d.domain,assumptions:{notes:d.assumptions_text||''}}});
wire('#testForm','/api/tests',d=>{const v=(state.hypothesis_reports||[]).flatMap(r=>r.versions.map(x=>({hypothesis_id:r.hypothesis_id,model_hash:x.model_hash,version:x.version}))).find(x=>`${x.hypothesis_id}|${x.model_hash}`===d.version_key);return {...v,title:d.title,description:d.description,expected_outcome:d.expected_outcome,method:d.method,cost:d.cost?Number(d.cost):null}});
wire('#observationForm','/api/observations',d=>{const t=(state.tests||[]).find(x=>x.test_id===d.test_id);return {...d,test_hash:t.test_hash,source_id:d.source_id||null}});
wire('#scalarMeasurementForm','/api/scalar-measurements',d=>{
  const metric=(scalarRegistry?.metrics||[]).find(m=>m.id===d.metric_id);
  let value=d.value.trim();
  if(metric?.value_type==='numeric' && value!=='') value=Number(value);
  else if(value==='') value=null;
  return {...d,value,source_id:d.source_id||null,numerator:d.numerator===''?null:Number(d.numerator),denominator:d.denominator===''?null:Number(d.denominator)};
});
$$('.tab').forEach(b=>b.addEventListener('click',()=>{$$('.tab').forEach(x=>x.classList.toggle('active',x===b));$$('.tabpane').forEach(x=>x.classList.toggle('active',x.id===`tab-${b.dataset.tab}`))}));
$('#refreshAudit').addEventListener('click',async()=>{try{await refresh();toast('Аудит обновлён.')}catch(e){toast(e.message,true)}});
refresh().catch(e=>toast(e.message,true));
function scalarFrameworkLabel(metric){
  const ids=metric.frameworks||[];
  return ids.map(id=>scalarRegistry?.frameworks.find(f=>f.id===id)).filter(Boolean).map(f=>`${f.publisher} · ${f.version}`).join(' / ');
}
function renderScalarMetricHelp(){
  const id=$('#scalarMetricSelect')?.value;
  const m=(scalarRegistry?.metrics||[]).find(x=>x.id===id);
  const box=$('#scalarMetricHelp');
  if(!box)return;
  if(!m){box.textContent='Выберите запись каталога.';return;}
  box.innerHTML=`<b>${esc(m.title)}</b><div class="small">${esc(scalarFrameworkLabel(m))}</div><p>${esc(m.definition)}</p><p><b>Процедура:</b> ${esc(m.procedure)}</p><p><b>Формула / шкала:</b> ${esc(m.formula)}</p><p class="small"><b>Ограничение:</b> ${esc(m.guardrail)}</p><div class="small">Тип результата: ${esc(m.value_type)} · применимость: ${m.contexts.map(esc).join(', ')}</div>`;
  if($('#scalarUnit')){const generic=['единица измеряемой величины','задаётся измеряемой характеристикой']; if(!$('#scalarUnit').value) $('#scalarUnit').value=generic.includes(m.unit_default)?'':(m.unit_default||''); $('#scalarUnit').placeholder=generic.includes(m.unit_default)?'Укажите фактическую единицу измерения':(m.unit_default||'Укажите фактическую единицу/шкалу');}
}
function renderScalarCatalog(){
  if(!scalarRegistry)return;
  const q=($('#scalarMetricSearch')?.value||'').trim().toLowerCase();
  const ctx=$('#scalarContextFilter')?.value||'';
  const rows=scalarRegistry.metrics.filter(m=>{
    const fw=(m.frameworks||[]).map(id=>scalarRegistry.frameworks.find(x=>x.id===id)?.title||'').join(' ');
    const hay=[m.id,m.title,m.family,m.definition,m.procedure,m.guardrail,fw].join(' ').toLowerCase();
    return (!q||hay.includes(q))&&(!ctx||m.contexts.includes(ctx));
  });
  $('#scalarMetricCount').textContent=`${rows.length} / ${scalarRegistry.metrics.length}`;
  $('#scalarMetricList').innerHTML=rows.map(m=>{
    const fw=(m.frameworks||[]).map(id=>scalarRegistry.frameworks.find(x=>x.id===id)).filter(Boolean);
    const links=fw.map(f=>`<a href="${esc(f.url)}" target="_blank" rel="noopener noreferrer">${esc(f.publisher)} · ${esc(f.version)}</a>`).join(' · ');
    return `<div class="item"><strong>${esc(m.title)}</strong><span class="tag">${esc(m.family)}</span><span class="meta">${esc(m.id)} · ${esc(m.value_type)} · ${esc(m.unit_default||'единица задаётся контекстом')}</span><span class="small">${esc(m.definition)}</span><span class="small"><b>Метод:</b> ${esc(m.procedure)}</span><span class="small"><b>Не делать:</b> ${esc(m.guardrail)}</span><span class="small">${links}</span><button type="button" class="button secondary" data-select-scalar="${esc(m.id)}">Выбрать это измерение</button></div>`;
  }).join('')||'<div class="empty">Для выбранного фильтра совпадений нет.</div>';
  $$('[data-select-scalar]').forEach(btn=>btn.addEventListener('click',()=>{
    $('#scalarMetricSelect').value=btn.dataset.selectScalar;
    $('#scalarUnit').value='';
    renderScalarMetricHelp();
    $('#scalarMeasurementForm').scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'start'});
  }));
}
async function loadScalarRegistry(){
  try{
    scalarRegistry=await api('/api/scalar-metrics');
    options($('#scalarMetricSelect'),scalarRegistry.metrics,'id',m=>`${m.id} · ${m.title}`,'Выберите метрику');
    renderScalarCatalog();renderScalarMetricHelp();
  }catch(e){$('#scalarMetricList').textContent=`Не удалось загрузить реестр: ${e.message}`;}
}
$('#scalarMetricSearch').addEventListener('input',renderScalarCatalog);
$('#scalarContextFilter').addEventListener('change',renderScalarCatalog);
$('#scalarMetricSelect').addEventListener('change',()=>{ $('#scalarUnit').value=''; renderScalarMetricHelp(); });
loadScalarRegistry();
let matrixItems=[];
function textField(v){return Array.isArray(v)?v.join(' · '):(v??'');}
function renderMatrix(){
  const q=($('#matrixSearch').value||'').trim().toLowerCase();
  const part=$('#matrixPart').value;
  const filtered=matrixItems.filter(r=>{
    const hay=[r.title,r.part?.[1],...Object.values(r.fields||{}).flat(),r.v021_enrichment?.mechanism_enrichment,r.v021_enrichment?.operations_enrichment,r.v021_enrichment?.methods_enrichment,r.v021_enrichment?.failure_enrichment].join(' ').toLowerCase();
    return (!q||hay.includes(q))&&(!part||r.part?.[1]===part);
  });
  $('#matrixCount').textContent=`${filtered.length} / 90`;
  $('#matrixList').innerHTML=filtered.map(r=>{
    const f=r.fields||{},e=r.v021_enrichment||{};
    const renderField=(name,val)=>`<div class="small"><b>${name}:</b> ${esc(textField(val)||'НЕ ЗАПОЛНЕНО В ИСХОДНОЙ МАТРИЦЕ')}</div>`;
    return `<details class="item"><summary><b>${String(r.n).padStart(2,'0')}. ${esc(r.title)}</b> <span class="tag">${esc(r.phase||'')}</span> <span class="meta">${esc(e.operator_candidate||'оператор не назначен')}</span></summary><div class="item-content">${renderField('Механизм · v0.2',f.mechanism)}${renderField('Операции · v0.2',f.operations)}${renderField('Методы · v0.2',f.methods)}${renderField('Выход · v0.2',f.output)}${renderField('Скаляры · v0.2',f.scalars)}${renderField('Отказ · v0.2',f.failure)}${renderField('Ограничения · v0.2',f.limits)}<hr><span class="tag warn">Дополнение v0.2.1 · отдельный источник</span>${renderField('Механизм',e.mechanism_enrichment)}${renderField('Операции',e.operations_enrichment)}${renderField('Методы',e.methods_enrichment)}${renderField('Выход',e.output_enrichment)}${renderField('Типичный отказ',e.failure_enrichment)}<span class="meta">${esc(e.source||'')}</span></div></details>`;
  }).join('')||'<div class="empty">Совпадений нет.</div>';
}
async function loadMatrix(){
  try{
    const m=await api('/api/matrix'); matrixItems=m.items;
    const parts=[...new Set(matrixItems.map(r=>r.part?.[1]).filter(Boolean))];
    options($('#matrixPart'),parts.map(x=>({id:x,name:x})),'id',x=>x.name,'Все разделы');
    $('#matrixAudit').textContent=`Исходных записей: ${m.audit.records}. Заполненность v0.2: ${Object.entries(m.audit.fields_filled).map(([k,v])=>`${k} ${v}/90`).join(' · ')}. Дополнения v0.2.1 не перезаписывают исходные поля.`;
    renderMatrix();
  }catch(e){$('#matrixList').textContent=e.message;}
}
$('#matrixSearch').addEventListener('input',renderMatrix);
$('#matrixPart').addEventListener('change',renderMatrix);
loadMatrix();
