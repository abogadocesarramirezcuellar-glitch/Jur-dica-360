from inventory_store import decode,encode,apply,HEAD,revision
r=['1','Ejecutivo','Juzgado','A','B','41001400300620100000000','']
raw=encode([HEAD,r]);assert decode(raw)==[HEAD,r]
assert apply(decode(raw),{'action':'edit','row':2,'values':r})[1]==r
try:apply(decode(raw),{'action':'create','values':r});raise AssertionError('accepted zero consecutive')
except ValueError:pass
v=r[:];v[5]='41001418900720250126300'
assert apply(decode(raw),{'action':'create','values':v})[-1]==v
assert apply(decode(raw),{'action':'delete','row':2,'confirm':True})==[HEAD]
assert revision(raw)!=revision(encode([HEAD,v]))
print('PASS: literal TSV, CRUD validation, deletion confirmation')

assert apply([HEAD,r,r[:]],{'action':'delete_group','rows':[2,3],'confirm':True})==[HEAD]

from inventory_store import validate_replacement
assert validate_replacement(encode([HEAD,v]))==1
for bad in ([HEAD,r],[HEAD,v,v],[HEAD]):
    try:validate_replacement(encode(bad));raise AssertionError('invalid replacement accepted')
    except ValueError:pass
print('PASS: Word migration rejects incomplete and duplicate identifiers')

from inventory_store import validate_liquidaciones_word
literal=v[:];literal[0]='2';literal[5]='0000012345678202600123400'
assert len(literal[5])==24
assert validate_liquidaciones_word(encode([HEAD,v,literal]))==(2,1)
assert decode(encode([HEAD,literal]))[1][5]==literal[5]
try:validate_liquidaciones_word(encode([HEAD,v,v]));raise AssertionError('duplicate accepted')
except ValueError:pass
print('PASS: literal liquidation import; nonstandard digit count preserved separately')
