"""Private editable TSV inventory. Identifiers are strings, never numbers."""
import base64,csv,io,hashlib,re,datetime,json
from pgstore import connect
HEAD=['ITEM','PROCESO','JUZGADO','DEMANDANTE','DEMANDADO','RADICADO','ESTADO A LA FECHA']
GROUPS=('procesos','liquidaciones')
def revision(raw):return hashlib.sha256(raw).hexdigest()
def decode(raw):
    try:s=raw.decode('utf-8-sig')
    except UnicodeDecodeError:s=raw.decode('cp1252')
    rows=list(csv.reader(io.StringIO(s,newline=''),delimiter='\t'))
    if not rows or rows[0]!=HEAD or any(len(r)!=7 for r in rows):raise ValueError('Estructura de listado inválida')
    return rows
def encode(rows):
    s=io.StringIO(newline='');csv.writer(s,delimiter='\t',lineterminator='\r\n').writerows(rows)
    return s.getvalue().encode('utf-8')
def descriptor(group,raw,writable,updated_at=None):
    return {'group':group,'name':'LISTADO DE '+('PROCESOS' if group=='procesos' else 'LIQUIDACIONES PATRIMONIALES')+'.txt','base64':base64.b64encode(raw).decode('ascii'),'revision':revision(raw),'writable':writable,'updated_at':updated_at.isoformat() if updated_at else None}
def schema(cur):
    cur.execute('CREATE TABLE IF NOT EXISTS juridica360_inventory (grupo text PRIMARY KEY, contenido bytea NOT NULL, updated_at timestamptz NOT NULL DEFAULT now())')
    cur.execute('CREATE TABLE IF NOT EXISTS juridica360_inventory_audit (id bigserial PRIMARY KEY, grupo text NOT NULL, accion text NOT NULL, anterior bytea NOT NULL, posterior bytea NOT NULL, actor text NOT NULL, fecha timestamptz NOT NULL DEFAULT now())')
def read_books(url,seeds):
    if not url:return [descriptor(g,r,False) for g,r in seeds.items()]
    with connect(url) as con,con.cursor() as cur:
        schema(cur)
        for group,raw in seeds.items():
            decode(raw);cur.execute('INSERT INTO juridica360_inventory(grupo,contenido) VALUES (%s,%s) ON CONFLICT DO NOTHING',(group,raw))
        cur.execute('SELECT grupo,contenido,updated_at FROM juridica360_inventory ORDER BY grupo')
        return [descriptor(g,bytes(r),True,t) for g,r,t in cur.fetchall() if g in GROUPS]
class Conflict(Exception):pass
def apply(rows,body):
    action=body.get('action')
    if action not in ('create','edit','delete','delete_group'):raise ValueError('Acción inválida')
    if action=='delete_group':
        numbers=body.get('rows')
        if body.get('confirm') is not True or not isinstance(numbers,list) or not numbers or len(numbers)!=len(set(numbers)) or any(type(n) is not int or n<2 or n>len(rows) or not any(v.strip() for v in rows[n-1]) for n in numbers):raise ValueError('Filas de eliminación inválidas')
        for n in sorted(numbers,reverse=True):del rows[n-1]
        return rows
    row=body.get('row')
    if action!='create' and (type(row) is not int or row<2 or row>len(rows) or not any(v.strip() for v in rows[row-1])):raise ValueError('Fila no disponible')
    if action=='delete':
        if body.get('confirm') is not True:raise ValueError('Confirme eliminación')
        del rows[row-1];return rows
    values=body.get('values')
    if not isinstance(values,list) or len(values)!=7 or any(not isinstance(v,str) or len(v)>8000 or '\n' in v or '\r' in v or '\t' in v for v in values):raise ValueError('Campos inválidos')
    if not all(values[i].strip() for i in (0,1,2,3,5)):raise ValueError('Complete ítem, clase, despacho, demandante y radicado')
    rad=values[5]
    exact=bool(re.fullmatch(r'[0-9]{23}',rad) and '1900'<=rad[12:16]<=str(datetime.date.today().year) and rad[16:21]!='00000')
    if not exact and not(action=='edit' and rad==rows[row-1][5]):raise ValueError('Ingrese el número exacto de 23 dígitos, con consecutivo judicial distinto de cero')
    if action=='edit':rows[row-1]=values
    else:rows.append(values)
    return rows
def change(url,seeds,body,actor):
    group=body.get('group')
    if group not in GROUPS or group not in seeds:raise ValueError('Listado inválido')
    with connect(url) as con,con.cursor() as cur:
        schema(cur)
        cur.execute('INSERT INTO juridica360_inventory(grupo,contenido) VALUES (%s,%s) ON CONFLICT DO NOTHING',(group,seeds[group]))
        cur.execute('SELECT contenido FROM juridica360_inventory WHERE grupo=%s FOR UPDATE',(group,))
        raw=bytes(cur.fetchone()[0])
        if body.get('revision')!=revision(raw):raise Conflict('El listado cambió. Actualice y repita.')
        new=encode(apply(decode(raw),body))
        if len(new)>120000:raise ValueError('Listado supera el límite')
        cur.execute('UPDATE juridica360_inventory SET contenido=%s,updated_at=now() WHERE grupo=%s RETURNING updated_at',(new,group))
        updated=cur.fetchone()[0]
        cur.execute('INSERT INTO juridica360_inventory_audit(grupo,accion,anterior,posterior,actor) VALUES (%s,%s,%s,%s,%s)',(group,body['action'],raw,new,actor))
        return descriptor(group,new,True,updated)

def verify_persistence(url,seeds):
    """Check seeded inventories and exercise SQL transaction in a temporary table."""
    books=read_books(url,seeds)
    if len(books)!=2 or not all(b['writable'] for b in books):return False
    with connect(url) as con,con.cursor() as cur:
        cur.execute('SELECT count(*) FROM juridica360_inventory WHERE grupo IN (%s,%s)',GROUPS)
        if cur.fetchone()[0]!=2:return False
        cur.execute('CREATE TEMP TABLE j360_crud_smoke (id text PRIMARY KEY, radicado text NOT NULL) ON COMMIT DROP')
        value='00000000000020260000100'
        cur.execute('INSERT INTO j360_crud_smoke VALUES (%s,%s)',('test',value))
        cur.execute('SELECT radicado FROM j360_crud_smoke WHERE id=%s',('test',))
        if cur.fetchone()[0]!=value:return False
        changed='00000000000020260000200'
        cur.execute('UPDATE j360_crud_smoke SET radicado=%s WHERE id=%s',(changed,'test'))
        cur.execute('SELECT radicado FROM j360_crud_smoke WHERE id=%s',('test',))
        if cur.fetchone()[0]!=changed:return False
        cur.execute('DELETE FROM j360_crud_smoke WHERE id=%s',('test',))
        cur.execute('SELECT count(*) FROM j360_crud_smoke')
        return cur.fetchone()[0]==0


def validate_replacement(raw):
    rows=decode(raw)
    seen=set()
    if len(rows)<2:raise ValueError('Word vacío')
    for row in rows[1:]:
        rad=row[5]
        if not all(row[i].strip() for i in (0,1,2,3,5)) or not re.fullmatch(r'[0-9]{23}',rad) or rad[16:21]=='00000' or not '1900'<=rad[12:16]<=str(datetime.date.today().year) or rad in seen:
            raise ValueError('Inventario Word inválido')
        seen.add(rad)
    return len(seen)

def migrate_word(url,seeds,raw,expected,actor):
    """One-time explicit replacement of the general inventory, with original bytes audited.
    A changed baseline is never silently overwritten. Liquidaciones remain untouched."""
    count=validate_replacement(raw)
    key='word_revision:'+revision(raw)
    with connect(url) as con,con.cursor() as cur:
        schema(cur)
        cur.execute('INSERT INTO juridica360_inventory(grupo,contenido) VALUES (%s,%s) ON CONFLICT DO NOTHING',('procesos',seeds['procesos']))
        cur.execute('SELECT contenido FROM juridica360_inventory WHERE grupo=%s FOR UPDATE',('procesos',))
        old=bytes(cur.fetchone()[0])
        cur.execute('SELECT 1 FROM juridica360_inventory_audit WHERE grupo=%s AND accion=%s LIMIT 1',('procesos',key))
        if cur.fetchone():return 'ALREADY_APPLIED',count
        if revision(old)!=expected:
            return 'BASELINE_CHANGED',count
        cur.execute('UPDATE juridica360_inventory SET contenido=%s,updated_at=now() WHERE grupo=%s',(raw,'procesos'))
        cur.execute('INSERT INTO juridica360_inventory_audit(grupo,accion,anterior,posterior,actor) VALUES (%s,%s,%s,%s,%s)',('procesos',key,old,raw,actor))
        return 'APPLIED',count


def validate_liquidaciones_word(raw):
    """Accept the literal source, including a nonstandard digit count, but never normalize it."""
    rows=decode(raw)
    seen=set()
    items=set()
    exact=0
    if len(rows)<2:raise ValueError('Word vacío')
    for row in rows[1:]:
        rad=row[5]
        if not all(row[i].strip() for i in (0,1,2,3,5)) or not re.fullmatch(r'[0-9]{1,40}',rad) or rad in seen or row[0] in items:
            raise ValueError('Inventario Word de liquidaciones inválido')
        seen.add(rad)
        items.add(row[0])
        if len(rad)==23 and rad[16:21]!='00000' and '1900'<=rad[12:16]<=str(datetime.date.today().year):exact+=1
    return len(seen),exact

def migrate_liquidaciones_word(url,seeds,raw,expected,actor):
    """One-time audited replacement of liquidaciones only; protect concurrent edits."""
    count,exact=validate_liquidaciones_word(raw)
    key='word_revision:'+revision(raw)
    group='liquidaciones'
    with connect(url) as con,con.cursor() as cur:
        schema(cur)
        cur.execute('INSERT INTO juridica360_inventory(grupo,contenido) VALUES (%s,%s) ON CONFLICT DO NOTHING',(group,seeds[group]))
        cur.execute('SELECT contenido FROM juridica360_inventory WHERE grupo=%s FOR UPDATE',(group,))
        old=bytes(cur.fetchone()[0])
        cur.execute('SELECT 1 FROM juridica360_inventory_audit WHERE grupo=%s AND accion=%s LIMIT 1',(group,key))
        if cur.fetchone():return 'ALREADY_APPLIED',count,exact
        if revision(old)!=expected:return 'BASELINE_CHANGED',count,exact
        cur.execute('UPDATE juridica360_inventory SET contenido=%s,updated_at=now() WHERE grupo=%s',(raw,group))
        cur.execute('INSERT INTO juridica360_inventory_audit(grupo,accion,anterior,posterior,actor) VALUES (%s,%s,%s,%s,%s)',(group,key,old,raw,actor))
        return 'APPLIED',count,exact
