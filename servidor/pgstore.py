"""Almacenamiento histórico opcional: sin credenciales en código ni datos en logs."""
import json,datetime,re

def validated_cut(raw):
    if not raw or len(raw)>16*1024*1024:return None
    try:
        d=json.loads(raw)
        stamp=datetime.datetime.fromisoformat(d['corte'])
        if stamp.tzinfo is None or not isinstance(d['cases'],list):return None
        keys=[x['radicado'] for x in d['cases']]
        if any(not isinstance(k,str) or not re.fullmatch(r'[0-9]{23}',k) for k in keys) or len(keys)!=len(set(keys)):return None
        return d
    except (ValueError,TypeError,KeyError,AttributeError):return None

def connect(url):
    import psycopg
    return psycopg.connect(url,connect_timeout=5,options='-c statement_timeout=5000')

def merge_cut(previous,incoming):
    if not previous:return incoming
    old={r['radicado']:r for r in previous.get('cases',[])}
    output=[]
    for r in incoming['cases']:
        prior=old.get(r['radicado'],{})
        item=dict(r)
        previous_events={str(e['id']):e for e in prior.get('actuaciones',[]) if isinstance(e,dict) and e.get('id')}
        events=dict(previous_events)
        current_events={str(e['id']):e for e in r.get('actuaciones',[]) if isinstance(e,dict) and e.get('id')}
        events.update(current_events)
        item['actuaciones']=sorted(events.values(),key=lambda e:(str(e.get('fecha','')),str(e.get('registro','')),str(e.get('id',''))),reverse=True)
        if prior.get('verificacion')=='Parcial' and r.get('verificacion')!='Parcial':
            for key in ('actuacion','fecha','fuente','tipo_evidencia','despacho'):
                if prior.get(key):item[key]=prior[key]
            item['verificacion']='Parcial'
            item['resultado_consulta']=r.get('resultado_consulta') or r.get('gestion') or 'Sin evidencia nueva en este corte'
            item['ultima_evidencia']=prior.get('ultima_evidencia') or prior.get('consulta') or previous.get('corte')
        elif r.get('verificacion')=='Parcial':
            item['ultima_evidencia']=r.get('ultima_evidencia') or r.get('consulta') or incoming['corte']
        output.append(item)
    return {**incoming,'cases':output}

def load_snapshot(url,raw):
    incoming=validated_cut(raw)
    with connect(url) as con:
        with con.cursor() as cur:
            cur.execute('CREATE TABLE IF NOT EXISTS juridica360_cuts (corte timestamptz PRIMARY KEY, payload jsonb NOT NULL)')
            if incoming is not None:
                cur.execute('SELECT corte,payload FROM juridica360_cuts ORDER BY corte DESC LIMIT 1')
                last=cur.fetchone()
                if not last or datetime.datetime.fromisoformat(incoming['corte'])>last[0]:
                    merged=merge_cut(last[1] if last else None,incoming)
                    cur.execute('INSERT INTO juridica360_cuts(corte,payload) VALUES (%s,%s::jsonb) ON CONFLICT (corte) DO NOTHING',(incoming['corte'],json.dumps(merged,ensure_ascii=False)))
            cur.execute('SELECT payload FROM juridica360_cuts ORDER BY corte DESC LIMIT 1')
            row=cur.fetchone()
            return row[0] if row else None

def probe(url):
    if not url:return False
    try:
        with connect(url) as con:
            with con.cursor() as cur:
                cur.execute('SELECT 1')
                return cur.fetchone()==(1,)
    except Exception:return False
