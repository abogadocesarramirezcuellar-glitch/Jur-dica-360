"""Prueba local de la configuración inicial, sin credenciales ni expedientes reales."""
import os, sys, threading, urllib.request, urllib.error, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
for key in ('VJ_ACCESS_SHA256','VJ_SESSION_SECRET','VJ_GOOGLE_CLIENT_ID','VJ_DB','VJ_WRITE_TOKEN'):
    os.environ.pop(key,None)
os.environ['VJ_ALLOWED_EMAIL']='test@example.gmail.com'.replace('@example.','@')
os.environ['VJ_ORIGIN']='https://example.test'
import server
http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
base=f'http://127.0.0.1:{http.server_address[1]}'
def get(path,headers=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(base+path,headers=headers or {}),timeout=5) as r:return r.status,json.load(r)
    except urllib.error.HTTPError as e:return e.code,json.load(e)
try:
    origin={'Origin':'https://example.test'}
    assert get('/health')[1]=={'status':'available','auth':False,'storage':False}
    assert get('/api/auth/config',origin)==(200,{'client_id':'','access_key':False})
    assert get('/api/snapshot',origin)[0]==401
    assert get('/api/books',origin)[0]==401
    assert get('/api/auth/me',origin)[0]==401
    assert get('/api/auth/config',{'Origin':'https://other.test'})[0]==503
    print('PASS: configuration, no unauthorized access, no storage in setup mode')
finally:
    http.shutdown();http.server_close()
