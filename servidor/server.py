"""API privada. Requiere HTTPS en proxy y volumen persistente."""
import hmac,json,os,sqlite3,re,datetime,time,hashlib,secrets,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from contextlib import contextmanager
from pgstore import load_snapshot,probe,validated_cut
import base64
from inventory_store import read_books,change,Conflict,descriptor,verify_persistence,migrate_word,migrate_liquidaciones_word
PG_URL=os.getenv('VJ_DATABASE_URL','')
WRITE=os.getenv('VJ_WRITE_TOKEN','');ORIGIN=os.getenv('VJ_ORIGIN','');DB=os.getenv('VJ_DB','');MAX=16*1024*1024
CLIENT_ID=os.getenv('VJ_GOOGLE_CLIENT_ID','').strip();ALLOWED=os.getenv('VJ_ALLOWED_EMAIL','').strip().lower()
READY=len(WRITE)>=32 and ORIGIN.startswith('https://') and bool(DB)
AUTH_BASE=ORIGIN.startswith('https://') and bool(re.fullmatch(r'[^@\s]+@gmail\.com',ALLOWED))
AUTH_READY=AUTH_BASE and bool(re.fullmatch(r'[\w.-]+\.apps\.googleusercontent\.com',CLIENT_ID))
KEY_HASH=os.getenv('VJ_ACCESS_SHA256','').strip()
SESSION_SECRET=os.getenv('VJ_SESSION_SECRET','').strip()
KEY_READY=AUTH_BASE and bool(re.fullmatch(r'[0-9a-f]{64}',KEY_HASH)) and len(SESSION_SECRET)>=64
ATTEMPTS=[];ATTEMPT_LOCK=threading.Lock()
def text_seeds():
    seeds={}
    for group,key in [('procesos','VJ_TXT_PROCESOS'),('liquidaciones','VJ_TXT_LIQUIDACIONES')]:
        value=os.getenv(key,'')
        if value and len(value)<=180000:seeds[group]=base64.b64decode(value,validate=True)
    return seeds

def private_books():
    seeds=text_seeds()
    if seeds:
        try:return read_books(PG_URL,seeds)
        except Exception:
            if PG_URL:raise
            return [descriptor(g,r,False) for g,r in seeds.items()]
    books=[]
    for group,key,name in [('procesos','VJ_BOOK_PROCESOS','LISTADO DE PROCESOS.xlsx'),('liquidaciones','VJ_BOOK_LIQUIDACIONES','LISTADO DE LIQUIDACIÓN PATRIMONIAL.xlsx')]:
        value=os.getenv(key,'')
        if value and len(value)<=180000:
            books.append({'group':group,'name':name,'revision':hashlib.sha256(value.encode()).hexdigest(),'base64':value})
    return books

def issue_session():
    exp=int(time.time())+3600
    payload=f'{exp}.{secrets.token_hex(16)}'
    sig=hmac.new(SESSION_SECRET.encode(),(ALLOWED+'.'+payload).encode(),hashlib.sha256).hexdigest()
    return 'vj1.'+payload+'.'+sig
def verify_session(token):
    if not KEY_READY or not re.fullmatch(r'vj1\.\d{1,12}\.[0-9a-f]{32}\.[0-9a-f]{64}',token):return None
    _,exp,nonce,sig=token.split('.')
    ttl=int(exp)-int(time.time())
    expected=hmac.new(SESSION_SECRET.encode(),(ALLOWED+'.'+exp+'.'+nonce).encode(),hashlib.sha256).hexdigest()
    if ttl<=0 or ttl>3600 or not hmac.compare_digest(sig,expected):return None
    return {'authenticated':True,'email':ALLOWED,'expires_in':ttl}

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
        if AUTH_BASE and self.headers.get('Origin')==ORIGIN:
            self.send_header('Access-Control-Allow-Origin',ORIGIN);self.send_header('Access-Control-Allow-Headers','Authorization, Content-Type');self.send_header('Access-Control-Allow-Methods','GET, POST, OPTIONS')
        self.end_headers();self.wfile.write(b)
    def authorized(self,token):return READY and hmac.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+token).encode())
    def google_identity(self):
        if not AUTH_BASE or self.headers.get('Origin')!=ORIGIN:return None
        header=self.headers.get('Authorization','')
        if not header.startswith('Bearer ') or not 1<=len(header[7:])<=8192:return None
        if header[7:].startswith('vj1.'):return verify_session(header[7:])
        if not AUTH_READY:return None
        try:
            from google.oauth2 import id_token
            from google.auth.transport import requests
            claims=id_token.verify_oauth2_token(header[7:],requests.Request(),CLIENT_ID)
            if claims.get('iss') not in ('accounts.google.com','https://accounts.google.com') or claims.get('email_verified') is not True or not claims.get('sub'):return None
            email=str(claims.get('email','')).lower()
            if not hmac.compare_digest(email,ALLOWED):return None
            ttl=int(claims['exp']-time.time())
            if ttl<=0:return None
            return {'authenticated':True,'email':email,'expires_in':ttl}
        except Exception:return None
    def do_OPTIONS(self):self.reply(200 if AUTH_BASE and self.headers.get('Origin')==ORIGIN else 403,{})
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/health':return self.reply(200,{'status':'available','auth':AUTH_READY or KEY_READY,'storage':READY or probe(PG_URL)})
        if path=='/health/inventory':
            try:books=private_books()
            except Exception:return self.reply(503,{'available':False,'writable':False})
            return self.reply(200,{'available':len(books)==2,'writable':len(books)==2 and all(b.get('writable') for b in books)})
        if path=='/api/auth/config':
            if not AUTH_BASE or self.headers.get('Origin')!=ORIGIN:return self.reply(503,{'error':'auth not configured'})
            return self.reply(200,{'client_id':CLIENT_ID if AUTH_READY else '', 'access_key':KEY_READY})
        if path not in ('/api/auth/me','/api/snapshot','/api/books'):return self.reply(404,{'error':'not found'})
        identity=self.google_identity()
        if not identity:return self.reply(401,{'error':'unauthorized'})
        if path=='/api/auth/me':return self.reply(200,identity)
        if path=='/api/books':
            try:return self.reply(200,{'books':private_books()})
            except Exception:return self.reply(503,{'error':'Inventario activo temporalmente no disponible'})
        if PG_URL:
            try:
                cut=load_snapshot(PG_URL,os.getenv('VJ_CUT_JSON',''))
                if cut:
                    cut={**cut,'storage_backend':'postgresql','storage_verified':True}
                    return self.reply(200,cut)
                return self.reply(200,{'cases':[],'corte':None,'storage_backend':'postgresql','storage_verified':True})
            except Exception:pass
        if not READY:
            cut=validated_cut(os.getenv('VJ_CUT_JSON',''))
            if cut:return self.reply(200,{**cut,'storage_backend':'private_config','storage_verified':False})
            return self.reply(200,{'cases':[],'corte':None,'storage_pending':True})
        with db() as c:row=c.execute('SELECT payload FROM snapshots ORDER BY id DESC LIMIT 1').fetchone()
        self.reply(200,json.loads(row[0]) if row else {'cases':[],'corte':None})
    def do_POST(self):
        if urlsplit(self.path).path=='/api/auth/access':return self.access_login()
        if urlsplit(self.path).path=='/api/inventory':return self.change_inventory()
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
    def change_inventory(self):
        identity=self.google_identity()
        if not identity:return self.reply(401,{'error':'Sesión no autorizada'})
        if not PG_URL:return self.reply(503,{'error':'Almacenamiento permanente no conectado; no se guardó ningún cambio.'})
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=65536:return self.reply(413,{'error':'Tamaño inválido'})
            self.connection.settimeout(15)
            body=json.loads(self.rfile.read(n))
            result=change(PG_URL,text_seeds(),body,identity['email'])
            return self.reply(200,{'book':result})
        except Conflict as e:return self.reply(409,{'error':str(e)})
        except (ValueError,TypeError,KeyError,AttributeError) as e:return self.reply(400,{'error':str(e)})
        except Exception:return self.reply(503,{'error':'No se pudo confirmar el guardado en la base de datos.'})
    def access_login(self):
        if not KEY_READY or self.headers.get('Origin')!=ORIGIN:return self.reply(403,{'error':'auth unavailable'})
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=2048:return self.reply(400,{'error':'invalid request'})
            self.connection.settimeout(10)
            data=json.loads(self.rfile.read(n))
            email=data['email'];code=data['code']
            if not isinstance(email,str) or not isinstance(code,str) or len(email)>254 or len(code)>128:raise ValueError()
        except (ValueError,TypeError,KeyError,TimeoutError):return self.reply(400,{'error':'invalid request'})
        now=time.monotonic()
        with ATTEMPT_LOCK:
            ATTEMPTS[:]=[t for t in ATTEMPTS if now-t<300]
            if len(ATTEMPTS)>=30:return self.reply(429,{'error':'try later'})
            ATTEMPTS.append(now)
        code_ok=hmac.compare_digest(hashlib.sha256(code.encode()).hexdigest(),KEY_HASH)
        email_ok=hmac.compare_digest(email.strip().lower().encode(),ALLOWED.encode())
        if not (code_ok and email_ok):return self.reply(401,{'error':'unauthorized'})
        return self.reply(200,{'authenticated':True,'email':ALLOWED,'expires_in':3600,'session':issue_session()})
if __name__=='__main__':
    if PG_URL:
        word=os.getenv('VJ_WORD_PROCESOS','');expected=os.getenv('VJ_WORD_PREVIOUS_SHA','')
        if word and re.fullmatch(r'[0-9a-f]{64}',expected):
            try:
                outcome,count=migrate_word(PG_URL,text_seeds(),base64.b64decode(word,validate=True),expected,ALLOWED)
                print('J360_WORD_IMPORT='+outcome+';RECORDS='+str(count),flush=True)
            except Exception:print('J360_WORD_IMPORT=FAIL',flush=True)
        word_liq=os.getenv('VJ_WORD_LIQUIDACIONES','');expected_liq=os.getenv('VJ_WORD_LIQ_PREVIOUS_SHA','')
        if word_liq and re.fullmatch(r'[0-9a-f]{64}',expected_liq):
            try:
                outcome,count,exact=migrate_liquidaciones_word(PG_URL,text_seeds(),base64.b64decode(word_liq,validate=True),expected_liq,ALLOWED)
                print('J360_WORD_LIQ_IMPORT='+outcome+';RECORDS='+str(count)+';EXACT='+str(exact),flush=True)
            except Exception:print('J360_WORD_LIQ_IMPORT=FAIL',flush=True)
        try:load_snapshot(PG_URL,os.getenv('VJ_CUT_JSON',''))
        except Exception:pass
        try:
            print('J360_INVENTORY_DATABASE='+('PASS' if verify_persistence(PG_URL,text_seeds()) else 'FAIL'),flush=True)
        except Exception:print('J360_INVENTORY_DATABASE=FAIL',flush=True)
    if READY:
        Path(DB).parent.mkdir(parents=True,exist_ok=True)
        with db() as c:pass
    ThreadingHTTPServer(('0.0.0.0',int(os.getenv('PORT','8080'))),Handler).serve_forever()
