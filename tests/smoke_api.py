"""Reproducible localhost HTTP smoke test; starts a temporary server."""
import json, socket, subprocess, sys, tempfile, time, urllib.request, urllib.error, zipfile, io
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def main():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
    with tempfile.TemporaryDirectory() as home:
        proc=subprocess.Popen([sys.executable,str(ROOT/'run.py'),'--home',home,'--port',str(port)],cwd=ROOT,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        base=f'http://127.0.0.1:{port}'
        def request(path,payload=None,host=None):
            headers={'Host':host or f'127.0.0.1:{port}'}
            data=None
            if payload is not None:
                data=json.dumps(payload,ensure_ascii=False).encode(); headers['Content-Type']='application/json'
            req=urllib.request.Request(base+path,data=data,headers=headers)
            with urllib.request.urlopen(req,timeout=3) as r: return r.status,r.read(),dict(r.headers)
        try:
            for _ in range(40):
                try: request('/api/state'); break
                except Exception: time.sleep(.1)
            else: raise RuntimeError('server did not start')
            _,html,headers=request('/')
            assert b'UNI = 1' in html and 'Content-Security-Policy' in headers
            _,js,_=request('/assets/app.js'); assert b'hypothesis_reports' in js
            _,raw,_=request('/api/matrix'); assert len(json.loads(raw)['items'])==90
            _,raw,_=request('/api/scalar-metrics'); registry=json.loads(raw); assert len(registry['metrics'])==24 and len(registry['frameworks'])==15
            _,raw,_=request('/api/forks',{'name':'smoke fork','description':'api smoke'}); fork=json.loads(raw)['payload']['branch_id']
            ctx={k:'recorded' for k in ['scope','conditions','relations','transformations','history','scale','measurement','boundary']}
            _,raw,_=request('/api/claims',{'branch_id':fork,'statement':'A','kind':'hypothesis','context':ctx}); a=json.loads(raw)['payload']['claim_id']
            _,raw,_=request('/api/claims',{'branch_id':fork,'statement':'not A','kind':'hypothesis','context':ctx}); b=json.loads(raw)['payload']['claim_id']
            request('/api/contradictions',{'claim_a':a,'claim_b':b,'description':'contradiction preserved'})
            _,raw,_=request('/api/sources',{'name':'fixture','source_label':'smoke','content':'evidence'}); sid=json.loads(raw)['payload']['source_id']
            request('/api/evidence',{'claim_id':a,'source_id':sid,'relation':'supports','dependency_group':'study-x','method':'direct inspection'})
            scalar={
                'metric_id':'SRE-AVAILABILITY-SLI-01','object_scope':'smoke API service',
                'variant':'all eligible requests','value':99.9,'unit':'%', 'status':'MEASURED',
                'method':'100 * good / total','procedure_version':'smoke-v1','time_window':'24h',
                'conditions':'local fixture','relations':'one API operation per event',
                'transformations':'none','history':'build smoke','scale':'all eligible requests',
                'boundary':'test endpoint only','uncertainty':'synthetic fixture only',
                'numerator':999,'denominator':1000,'dependency_group':'smoke-fixture-1',
                'source_id':sid,'target_or_comparator':'','target_basis':''
            }
            request('/api/scalar-measurements',scalar)
            _,raw,_=request('/api/state'); assert len(json.loads(raw)['scalar_measurements'])==1
            _,raw,_=request('/api/hypotheses',{'claim_id':a,'domain':'smoke-domain','assumptions':{'note':'initial'}}); hyp=json.loads(raw)['payload']
            _,raw,_=request('/api/tests',{'hypothesis_id':hyp['hypothesis_id'],'model_hash':hyp['model_hash'],'title':'smoke test','description':'test','expected_outcome':'yes','method':'inspection'}); test=json.loads(raw)['payload']
            request('/api/observations',{'test_id':test['test_id'],'test_hash':test['test_hash'],'outcome':'yes','source_id':sid,'dependency_group':'study-x','method':'direct observation'})
            request('/api/hypotheses/revise',{'hypothesis_id':hyp['hypothesis_id'],'previous_model_hash':hyp['model_hash'],'statement':'revised statement'})
            _,raw,_=request('/api/state'); current=json.loads(raw); report=current['hypothesis_reports'][0]
            assert report['latest_version']==2 and len(report['versions'][0]['observations'])==1 and len(report['versions'][1]['observations'])==0
            status,raw,_=request('/api/verify'); assert json.loads(raw)['ok'] is True
            _,raw,_=request('/api/export.zip'); z=zipfile.ZipFile(io.BytesIO(raw)); assert 'events.json' in z.namelist()
            try:
                request('/api/state',host='evil.example')
                raise AssertionError('bad Host was accepted')
            except urllib.error.HTTPError as e:
                assert e.code==403
            print('API_SMOKE_PASS')
        finally:
            proc.terminate()
            try: proc.wait(timeout=3)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait()

if __name__=='__main__': main()
