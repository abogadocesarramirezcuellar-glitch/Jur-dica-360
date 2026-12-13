import json
from pgstore import validated_cut
good={'corte':'2026-12-12T20:55:00-05:00','cases':[{'radicado':'41001418900720250126300'}]}
assert validated_cut(json.dumps(good))==good
assert validated_cut(json.dumps({**good,'cases':[good['cases'][0]]*2})) is None
assert validated_cut(json.dumps({**good,'corte':'2026-12-12T20:55:00'})) is None
assert validated_cut(json.dumps({**good,'cases':[{'radicado':'123'}]})) is None
print('PASS: validation before persistent storage')
