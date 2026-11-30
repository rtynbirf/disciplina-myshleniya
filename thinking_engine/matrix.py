import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def load_matrix():
    p = ROOT / 'data' / 'practices90.json'
    rows = json.loads(p.read_text(encoding='utf-8'))
    if not isinstance(rows, list) or len(rows) != 90:
        raise ValueError('expected exactly 90 original practice records')
    ids = [r.get('n') for r in rows]
    if ids != list(range(1, 91)):
        raise ValueError('practice IDs must be unique and ordered 1..90')
    return rows

def load_enrichment():
    p = ROOT / 'data' / 'v021_enrichment.json'
    rows = json.loads(p.read_text(encoding='utf-8'))
    if len(rows) != 90 or [r.get('practice_n') for r in rows] != list(range(1, 91)):
        raise ValueError('expected 90 ordered v0.2.1 enrichment records')
    return {r['practice_n']: r for r in rows}

def merged_matrix():
    enrich = load_enrichment()
    return [{**row, 'v021_enrichment': enrich[row['n']]} for row in load_matrix()]

def audit_matrix():
    rows = load_matrix()
    fields = ('mechanism','operations','methods','output','scalars','failure','limits')
    counts = {f: sum(bool(r.get('fields',{}).get(f)) for r in rows) for f in fields}
    return {'records': len(rows), 'fields_filled': counts,
            'note': 'Заполненность исходной машинной матрицы v0.2; дополнения v0.2.1 хранятся отдельно и не переписывают источник.'}
