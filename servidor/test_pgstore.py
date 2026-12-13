import json
from pgstore import validated_cut
good={'corte':'2026-12-12T20:55:00-05:00','cases':[{'radicado':'41001418900720250126300'}]}
assert validated_cut(json.dumps(good))==good
assert validated_cut(json.dumps({**good,'cases':[good['cases'][0]]*2})) is None
assert validated_cut(json.dumps({**good,'corte':'2026-12-12T20:55:00'})) is None
assert validated_cut(json.dumps({**good,'cases':[{'radicado':'123'}]})) is None
print('PASS: validation before persistent storage')

from pgstore import merge_cut
r=good['cases'][0]['radicado']
old={'corte':good['corte'],'cases':[{'radicado':r,'verificacion':'Parcial','actuacion':'Auto','fecha':'2026-12-10','actuaciones':[{'id':'a','fecha':'2026-12-10'}]}]}
new={'corte':'2026-12-13T08:00:00-05:00','cases':[{'radicado':r,'verificacion':'No verificado','gestion':'Fuente no disponible'}]}
merged=merge_cut(old,new)['cases'][0]
assert merged['verificacion']=='Parcial' and merged['actuacion']=='Auto' and merged['resultado_consulta']=='Fuente no disponible'
assert len(merged['actuaciones'])==1
assert merge_cut(old,{**new,'cases':[]})['cases']==[]
assert len(merge_cut(old,{**new,'cases':[{'radicado':r,'verificacion':'Parcial','actuaciones':[{'id':'a'},{'id':'b'}]}]})['cases'][0]['actuaciones'])==2
print('PASS: evidence retained, deduplication, active cut membership')
