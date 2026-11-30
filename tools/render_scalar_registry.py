#!/usr/bin/env python3
"""Regenerate the standalone PID0 scalar-practice registry browser from canonical JSON."""
from __future__ import annotations
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data" / "scalar_practices_v0.5.json"
OUTPUT = ROOT / "visualization" / "SCALAR_REGISTRY_PID0_v0.5.0.html"
TEMPLATE = OUTPUT.read_text(encoding="utf-8")
data = json.loads(REGISTRY.read_text(encoding="utf-8"))
blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

# Keep the visual shell; all catalogue content comes from the versioned JSON source.
TEMPLATE = re.sub(
    r'<script id="registry" type="application/json">.*?</script>',
    '<script id="registry" type="application/json">' + blob + '</script>',
    TEMPLATE,
    count=1,
    flags=re.S,
)
TEMPLATE = re.sub(r'<b id="metricCount">\d+</b>', f'<b id="metricCount">{len(data["metrics"])}</b>', TEMPLATE)
TEMPLATE = re.sub(r'<b id="frameworkCount">\d+</b>', f'<b id="frameworkCount">{len(data["frameworks"])}</b>', TEMPLATE)
TEMPLATE = TEMPLATE.replace('const R=JSON.parse(document.getElementById(\'registry\').textContent);const $=s=>document.querySelector(s);',
    "const R=JSON.parse(document.getElementById('registry').textContent);const $=s=>document.querySelector(s);let selectedId=null;")
# Replace the embedded interaction script with a stable selected-item implementation.
script = r'''<script>
const R=JSON.parse(document.getElementById('registry').textContent);const $=s=>document.querySelector(s);let selectedId=null;
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function sources(m){return (m.frameworks||[]).map(id=>R.frameworks.find(x=>x.id===id)).filter(Boolean)}
function renderFrameworks(){ $('#frameworks').innerHTML=R.frameworks.map(f=>`<div class="fw"><span>${esc(f.id)} · ${esc(f.version)}</span><b>${esc(f.title)}</b><p>${esc(f.scope)}</p><a href="${esc(f.url)}" target="_blank" rel="noopener noreferrer">${esc(f.publisher)} · официальный источник ↗</a></div>`).join('') }
function show(m){selectedId=m.id;const fs=sources(m);$('#detail').innerHTML=`<div class="id">${esc(m.id)} · ${esc(m.practice_class)}</div><h2>${esc(m.title)}</h2><div>${fs.map(f=>`<span class="chip purple">${esc(f.publisher)} · ${esc(f.version)}</span>`).join('')}</div><h3>Определение</h3><p>${esc(m.definition)}</p><h3>Процедура</h3><p>${esc(m.procedure)}</p><h3>Формула / шкала</h3><div class="formula">${esc(m.formula)}</div><h3>Ограничение</h3><p>${esc(m.guardrail)}</p><h3>Тип результата и область</h3><p class="muted">${esc(m.value_type)} · ${esc(m.unit_default||'единица задаётся контекстом')}<br>${(m.contexts||[]).map(esc).join(' · ')}</p><h3>Статус происхождения</h3><p class="muted">${esc(m.definition_status)} · ${esc(m.formula_origin||'')}</p>${m.numeric_bounds?`<h3>Числовые границы</h3><p class="muted">${esc(JSON.stringify(m.numeric_bounds))} — применяются только к этой метрике.</p>`:''}${fs.map(f=>`<div class="source"><b>${esc(f.title)}</b><p class="muted">${esc(f.scope)}</p><a href="${esc(f.url)}" target="_blank" rel="noopener noreferrer">Открыть первичный источник ↗</a></div>`).join('')}`;}
function render(){const q=$('#q').value.trim().toLowerCase(),family=$('#family').value,cls=$('#class').value;const rows=R.metrics.filter(m=>{const text=[m.id,m.title,m.definition,m.procedure,m.formula,m.guardrail,sources(m).map(x=>x.title).join(' ')].join(' ').toLowerCase();return (!q||text.includes(q))&&(!family||m.family===family)&&(!cls||m.practice_class===cls)});$('#results').textContent=`Показано ${rows.length} из ${R.metrics.length} шаблонов`;
$('#items').innerHTML=rows.length?rows.map(m=>`<button type="button" class="item" data-id="${esc(m.id)}" aria-current="${m.id===selectedId?'true':'false'}"><span class="id">${esc(m.id)}</span><h3>${esc(m.title)}</h3><div><span class="chip">${esc(m.family)}</span><span class="chip purple">${esc(m.value_type)}</span><span class="chip">${esc(m.practice_class)}</span></div><div class="muted">${esc(m.definition)}</div></button>`).join(''):'<div class="empty">Нет совпадений</div>';
document.querySelectorAll('[data-id]').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('[data-id]').forEach(x=>x.setAttribute('aria-current','false'));b.setAttribute('aria-current','true');show(R.metrics.find(m=>m.id===b.dataset.id));}));
if(rows.length){const selected=rows.find(m=>m.id===selectedId)||rows[0];selectedId=selected.id;document.querySelectorAll('[data-id]').forEach(b=>b.setAttribute('aria-current',String(b.dataset.id===selectedId)));show(selected);}else{$('#detail').innerHTML='<div class="id">НЕТ СОВПАДЕНИЙ</div><h2>Паспорт практики</h2><p class="muted">Измените фильтр или поисковый запрос.</p>';selectedId=null;}}
const families=[...new Set(R.metrics.map(m=>m.family))].sort();families.forEach(x=>$('#family').insertAdjacentHTML('beforeend',`<option value="${esc(x)}">${esc(x)}</option>`));const classes=[...new Set(R.metrics.map(m=>m.practice_class))].sort();classes.forEach(x=>$('#class').insertAdjacentHTML('beforeend',`<option value="${esc(x)}">${esc(x)}</option>`));$('#q').addEventListener('input',render);$('#family').addEventListener('change',render);$('#class').addEventListener('change',render);$('#metricCount').textContent=R.metrics.length;$('#frameworkCount').textContent=R.frameworks.length;renderFrameworks();render();
</script>'''
TEMPLATE = re.sub(r'<script>\s*const R=JSON\.parse\(document\.getElementById\([\'\"]registry[\'\"]\).*?</script>', script, TEMPLATE, count=1, flags=re.S)
TEMPLATE = TEMPLATE.replace('РЕЕСТР РАБОЧИХ ПРАКТИК · v0.5.0', 'РЕЕСТР РАБОЧИХ ПРАКТИК · ' + data['registry_version'])
TEMPLATE = TEMPLATE.replace('Реестр проверено:', 'Реестр проверено:')
OUTPUT.write_text(TEMPLATE, encoding="utf-8")
print(f"WROTE {OUTPUT} ({OUTPUT.stat().st_size} bytes): {len(data['frameworks'])} frameworks / {len(data['metrics'])} metrics")
