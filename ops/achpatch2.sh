#!/bin/sh
set -e
docker ps --format '{{.Names}} {{.Status}}' | head -5
docker exec -i ritro1-api-1 python - <<'PY'
p = "/app/app/services/achievements.py"
s = open(p, encoding="utf-8").read()
if "JUNK_API_NAMES" in s:
    print("ALREADY_PATCHED")
else:
    block = 'JUNK_API_NAMES = frozenset({"checkedat","fetchedat","count","gameid","version","achieved","curprogress","maxprogress","unlocktime","miss","cpu","platinum","trophies"})\n'
    i = s.index("SCHEMA_URL = ")
    s = s[:i] + block + s[i:]
    old = "        if appid is None or not api_name:\n            continue\n"
    assert old in s
    s = s.replace(old, old + "        if api_name.lower() in JUNK_API_NAMES:\n            continue\n", 1)
    open(p, "w", encoding="utf-8").write(s)
    print("PATCHED_IN_CONTAINER")
PY
docker restart ritro1-api-1
sleep 5
docker exec ritro1-api-1 python -c "from app.services import achievements as a; rows=[{'appid':730,'api_name':k} for k in ('checkedAt','Count','platinum','Achieved','version')]+[{'appid':730,'api_name':'ACH_REAL'}]; print('ACH_PATCH_OK', [r['api_name'] for r in a.normalize_rows(rows)])"
docker exec ritro1-api-1 sha256sum /app/app/services/achievements.py
curl -sS -m 8 http://127.0.0.1:8010/api/health; echo
