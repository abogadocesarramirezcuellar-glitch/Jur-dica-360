"""Agente local: inventario de Excel y vigilancia CPNU. No modifica el original."""
import datetime as dt, hashlib, io, json, re, sys, time, unicodedata, os
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
from openpyxl import load_workbook
ROOT=Path(__file__).resolve().parent
TZ=ZoneInfo('America/Bogota')
BASE='https://consultaprocesos.ramajudicial.gov.co:448/api/v2'
PORTAL='https://consultaprocesos.ramajudicial.gov.co/Procesos/NumeroRadicacion'

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFD',str(s or '').lower()) if unicodedata.category(c)!='Mn').strip()

def rad(s):
    if not isinstance(s,str): return None
    s=re.sub(r'[\s-]','',s.strip())
    return s if re.fullmatch(r'[0-9]{23}',s) and 1900<=int(s[12:16])<=dt.datetime.now(TZ).year else None

def read_inventory(raw,sheet=''):
    book=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
    found={}; invalid=duplicates=sources=0
    try:
        for ws in ([book[sheet]] if sheet else book.worksheets):
            it=iter(ws.values); col=None; headers=[]
            for idx,row in enumerate(it):
                labels=list(row)
                headers=[norm(x) for x in row]
                cols=[i for i,x in enumerate(headers) if 'radicado' in x or 'radicacion' in x]
                if len(cols)==1: col=cols[0];sources+=1;break
                if len(cols)>1: raise ValueError('Columnas de radicación ambiguas')
                if idx>=49: break
            if col is None: continue
            court=next((i for i,x in enumerate(headers) if x in ('juzgado','despacho','despacho judicial')),None)
            client=next((i for i,x in enumerate(headers) if x in ('cliente','clientes','nombre del cliente','nombre cliente','representado','representada','poderdante','nombre del representado','nombre de la representada')),None)
            for line,row in enumerate(it,start=idx+2):
                if not any(x is not None and str(x).strip() for x in row):continue
                r=rad(row[col] if col<len(row) else None)
                if not r: invalid+=1;continue
                fields=[{'campo':str(labels[i] or f'Columna {i+1}') if i<len(labels) else f'Columna {i+1}','valor':str(v)} for i,v in enumerate(row) if v is not None and str(v).strip()]
                ficha={'hoja':ws.title,'fila':line,'campos':fields}
                name=str(row[client] or '').strip() if client is not None and client<len(row) else ''
                if r in found:
                    duplicates+=1; prior=found[r];prior['fichas'].append(ficha)
                    if name and prior.get('cliente') and norm(name)!=norm(prior['cliente']):prior['cliente_conflicto']=True;prior['cliente']=''
                    elif name and not prior.get('cliente') and not prior.get('cliente_conflicto'):prior['cliente']=name
                    continue
                found[r]={'radicado':r,'cliente':name,'cliente_conflicto':False,'fichas':[ficha],'despacho':str(row[court] or '') if court is not None and court<len(row) else ''}
    finally:book.close()
    if not sources or not found:raise ValueError('Sin inventario válido; conservar corte anterior')
    return found,invalid,duplicates

def get_pages(session,endpoint,key,params=None):
    out=[];p=1
    while p<=100:
        response=session.get(BASE+endpoint,params={**(params or {}),'pagina':p},timeout=30,allow_redirects=False)
        if response.status_code in (401,403,429):raise PermissionError('Fuente restringida o limitada; detener consultas')
        if response.status_code!=200:raise ValueError('Respuesta inesperada')
        data=response.json()
        if not isinstance(data,dict) or not isinstance(data.get(key),list):raise ValueError('Formato no verificado')
        rows=data[key];out.extend(rows);paging=data.get('paginacion')
        if not isinstance(paging,dict) or not isinstance(paging.get('cantidadPaginas'),int):raise ValueError('Paginación no verificable')
        if paging.get('pagina') not in (None,p):raise ValueError('Página inesperada')
        if p>=paging['cantidadPaginas']:
            if isinstance(paging.get('cantidadRegistros'),int) and len(out)!=paging['cantidadRegistros']:raise ValueError('Conteo incompleto')
            return out
        if not rows:raise ValueError('Página vacía inesperada')
        p+=1;time.sleep(1)
    raise ValueError('Límite de páginas alcanzado')

def query(session,r):
    # Rutas candidatas, no contrato API oficial confirmado. No eludir controles.
    processes=get_pages(session,'/Procesos/Consulta','procesos',{'numero':r,'SoloActivos':'false'})
    exact=[p for p in processes if isinstance(p,dict) and p.get('llaveProceso')==r]
    if len(exact)!=1:raise LookupError('Coincidencia no inequívoca')
    p=exact[0];pid=p.get('idProceso')
    if not isinstance(pid,int):raise ValueError('Identificador desconocido')
    events=get_pages(session,f'/Proceso/Actuaciones/{pid}','actuaciones')
    if any(not isinstance(e,dict) or e.get('llaveProceso')!=r or not e.get('idRegActuacion') for e in events):raise ValueError('Identidad de actuación no verificable')
    return str(p.get('despacho') or ''),[{'id':str(e['idRegActuacion']),'fecha':str(e.get('fechaActuacion') or '')[:10],'registro':str(e.get('fechaRegistro') or '')[:10],'titulo':str(e.get('actuacion') or ''),'fecha_final_publicada':str(e.get('fechaFinal') or '')[:10]} for e in events]

def write_atomic(path,data):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8');os.replace(tmp,path)

def main(force=False):
    cfg=json.loads((ROOT/'config.json').read_text(encoding='utf-8-sig'))
    specs=cfg.get('archivos') or [{'listado':'procesos','archivo':cfg['archivo'],'hoja':cfg.get('hoja','')}]
    books=[]
    for spec in specs:
        group=spec['listado']
        if group not in ('procesos','liquidaciones') or any(b[0]==group for b in books):raise ValueError('Fuente inválida o repetida')
        path=Path(spec.get('carpeta',cfg['carpeta']))/spec['archivo'];raw=path.read_bytes()
        books.append((group,path,raw,hashlib.sha256(raw).hexdigest(),spec.get('hoja','')))
    fingerprint=hashlib.sha256(json.dumps([(g,h) for g,p,r,h,s in books]).encode()).hexdigest()
    state_path=ROOT/'estado.privado.json';old=json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {}
    now=dt.datetime.now(TZ);today=now.date().isoformat()
    due=force or (now.weekday() in (0,2,4) and now.hour>=8 and old.get('ultimo_intento')!=today)
    changed=fingerprint!=old.get('huella')
    if not (due or changed or old.get('pendiente')):return
    current={};invalid=duplicates=0;fuentes={}
    for group,path,raw,digest,sheet in books:
        records,bad,dup=read_inventory(raw,sheet);invalid+=bad;duplicates+=dup
        fuentes[group]={'archivo':path.name,'total':len(records),'invalidas':bad,'duplicadas':dup,'corte':now.isoformat()}
        for radicado,item in records.items():
            for ficha in item['fichas']:ficha['listado']=group
            item['listados']=[group]
            if radicado not in current:current[radicado]=item;continue
            prior=current[radicado];prior['listados'].append(group);prior['fichas'].extend(item['fichas'])
            if item.get('cliente_conflicto') or prior.get('cliente_conflicto') or (item['cliente'] and prior['cliente'] and norm(item['cliente'])!=norm(prior['cliente'])):prior['cliente']='';prior['cliente_conflicto']=True
            elif not prior['cliente']:prior['cliente']=item['cliente']
            if not prior['despacho']:prior['despacho']=item['despacho']
    if any(hashlib.sha256(p.read_bytes()).hexdigest()!=h for g,p,r,h,s in books):raise RuntimeError('Excel cambió durante lectura; reintentar')
    prev={c['radicado']:c for c in old.get('cases',[])};known=old.get('known',{});history=old.get('historial',[])
    rows=[];news=0;blocked=False
    with requests.Session() as session:
        session.headers.update({'Accept':'application/json','User-Agent':'Juridica360/2.1'})
        for r,base in current.items():
            row={**prev.get(r,{}),**base}
            row.setdefault('verificacion','No verificado');row.setdefault('gestion','Pendiente de consulta CPNU')
            if due:
                row.update(verificacion='No verificado',vencimiento='',gestion='Consulta pendiente')
                if blocked:row['gestion']='No intentado: fuente restringida o limitada'
                else:
                    try:
                        court,events=query(session,r);ids={e['id'] for e in events};old_ids=set(known.get(r,[]))
                        n=len(ids-old_ids) if r in known else 0;news+=n;known[r]=sorted(ids|old_ids)
                        last=max(events,key=lambda e:(e['fecha'],e['registro'],e['id']),default={})
                        row.update(despacho=court or row.get('despacho',''),actuacion=last.get('titulo',''),fecha=last.get('fecha',''),verificacion='Parcial',gestion=(f'{n} novedades detectadas; validar notificación y término' if n else 'Historial público recuperado; verificar expediente y estados'),consulta=now.isoformat(),fuente=PORTAL,actuaciones=events)
                    except PermissionError as e:blocked=True;row['gestion']=str(e)
                    except (requests.RequestException,ValueError,LookupError) as e:row['gestion']='Consulta sin verificar: '+type(e).__name__
                    time.sleep(2)
            rows.append(row)
    if due:history=(history+[{'fecha':today,'total':len(rows),'parciales':sum(c['verificacion']=='Parcial' for c in rows),'novedades':news}])[-366:]
    result={'corte':now.isoformat(),'cases':rows,'fuentes':fuentes,'historial':history,'inventario':{'altas':len(set(current)-set(prev)),'bajas':len(set(prev)-set(current)),'invalidas':invalid,'duplicadas':duplicates},'ultima_consulta':today if due else old.get('ultimo_intento'),'novedades':news if due else old.get('novedades')}
    if old.get('pendiente') and not (due or changed):
        result={k:old[k] for k in ('corte','cases','fuentes','historial','inventario','ultima_consulta','novedades')}
    state={**result,'huella':fingerprint,'known':known,'ultimo_intento':today if due else old.get('ultimo_intento'),'pendiente':True}
    write_atomic(state_path,state)
    server=cfg['servidor'].rstrip('/')
    if not server.startswith('https://') or len(cfg['token_escritura'])<32:raise ValueError('Configure HTTPS y token privado')
    res=requests.post(server+'/api/snapshot',json=result,headers={'Authorization':'Bearer '+cfg['token_escritura']},timeout=60,allow_redirects=False)
    if res.status_code!=200 or res.json().get('accepted')!=len(result['cases']) or res.json().get('corte')!=result['corte']:raise ValueError('Sin confirmación de sincronización')
    state['pendiente']=False;write_atomic(state_path,state)
    print('Sincronización confirmada:',len(result['cases']),'expedientes')

if __name__=='__main__':
    try:main('--consultar-ahora' in sys.argv)
    except Exception as e:print('Ejecución no completada:',type(e).__name__,file=sys.stderr);sys.exit(1)
