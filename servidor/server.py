"""API privada. Requiere HTTPS en proxy y volumen persistente."""
import hmac,json,os,sqlite3,re,datetime
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from contextlib import contextmanager
READ=os.getenv('VJ_READ_TOKEN','');WRITE=os.getenv('VJ_WRITE_TOKEN','');ORIGIN=os.getenv('VJ_ORIGIN','');DB=os.getenv('VJ_DB','');MAX=16*1024*1024
READY=len(READ)>=32 and len(WRITE)>=32 and READ!=WRITE and ORIGIN.startswith('https://') and bool(DB)
@contextmanager
def db():
    con=sqlite3.connect(DB,timeout=30)
    try:
        with con:
            con.execute('CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY AUTOINCREMENT,corte TEXT NOT NULL UNIQUE,payload TEXT NOT NULL)')
            yield con
    finally:con.close()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,status,data):
        b=json.dumps(data,ensure_ascii=False).encode('utf-8');self.send_response(status)
        for k,v in {'Content-Type':'application/json; charset=utf-8','Content-Length':str(len(b)),'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Vary':'Origin','Referrer-Policy':'no-referrer'}.items():self.send_header(k,v)
        if READY and self.headers.get('Origin')==ORIGIN:
            self.send_header('Access-Control-Allow-Origin',ORIGIN);self.send_header('Access-Control-Allow-Headers','Authorization, Content-Type');self.send_header('Access-Control-Allow-Methods','GET, OPTIONS')
        self.end_headers();self.wfile.write(b)
    def authorized(self,token):return READY and hmac.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+token).encode())
    def do_OPTIONS(self):self.reply(200 if READY and self.headers.get('Origin')==ORIGIN else 403,{})
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/health':return self.reply(200 if READY else 503,{'status':'configured' if READY else 'setup'})
        if path!='/api/snapshot':return self.reply(404,{'error':'not found'})
        if not self.authorized(READ):return self.reply(401,{'error':'unauthorized'})
        with db() as c:row=c.execute('SELECT payload FROM snapshots ORDER BY id DESC LIMIT 1').fetchone()
        self.reply(200,json.loads(row[0]) if row else {'cases':[],'corte':None})
    def do_POST(self):
        if urlsplit(self.path).path!='/api/snapshot':return self.reply(404,{'error':'not found'})
        if not self.authorized(WRITE):return self.reply(401,{'error':'unauthorized'})
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=MAX:return self.reply(413,{'error':'invalid size'})
            self.connection.settimeout(30);raw=self.rfile.read(n)
            if len(raw)!=n:raise ValueError()
            data=json.loads(raw);rows=data['cases'];cut=data['corte']
            if not isinstance(rows,list) or not rows or not isinstance(cut,str) or len(cut)>64:raise ValueError()
            stamp=datetime.datetime.fromisoformat(cut)
            if stamp.tzinfo is None:raise ValueError()
            keys=[r['radicado'] for r in rows]
            if any(not isinstance(r,str) or not re.fullmatch(r'[0-9]{23}',r) for r in keys) or len(keys)!=len(set(keys)):raise ValueError()
            payload=json.dumps(data,ensure_ascii=False,sort_keys=True)
            with db() as c:
                c.execute('BEGIN IMMEDIATE');prev=c.execute('SELECT corte,payload FROM snapshots ORDER BY id DESC LIMIT 1').fetchone()
                if prev and stamp<datetime.datetime.fromisoformat(prev[0]):return self.reply(409,{'error':'stale snapshot'})
                if prev and cut==prev[0] and payload!=prev[1]:return self.reply(409,{'error':'conflicting revision'})
                c.execute('INSERT OR IGNORE INTO snapshots(corte,payload) VALUES(?,?)',(cut,payload))
            self.reply(200,{'accepted':len(rows),'corte':cut})
        except (ValueError,TypeError,KeyError,AttributeError,TimeoutError):self.reply(400,{'error':'invalid snapshot'})
if __name__=='__main__':
    if READY:
        Path(DB).parent.mkdir(parents=True,exist_ok=True)
        with db() as c:pass
    ThreadingHTTPServer(('0.0.0.0',int(os.getenv('PORT','8080'))),Handler).serve_forever()
