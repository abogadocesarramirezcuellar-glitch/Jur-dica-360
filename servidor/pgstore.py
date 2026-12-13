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

def load_snapshot(url,raw):
    incoming=validated_cut(raw)
    with connect(url) as con:
        with con.cursor() as cur:
            cur.execute('CREATE TABLE IF NOT EXISTS juridica360_cuts (corte timestamptz PRIMARY KEY, payload jsonb NOT NULL)')
            if incoming is not None:
                cur.execute('INSERT INTO juridica360_cuts(corte,payload) VALUES (%s,%s::jsonb) ON CONFLICT (corte) DO NOTHING',(incoming['corte'],json.dumps(incoming,ensure_ascii=False)))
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
