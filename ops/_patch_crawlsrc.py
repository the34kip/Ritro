import subprocess
p = "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/hooks.server.ts"
s = open(p, encoding="utf-8").read()
s = s.replace("const key = `${url.searchParams.get(MAINT_QUERY) ?? ''}|${request.headers.get('cookie') ?? ''}`;", "const ck = `${url.searchParams.get(MAINT_QUERY) ?? ''}|${request.headers.get('cookie') ?? ''}`;")
s = s.replace("const hit = maintCache.get(key);", "const hit = maintCache.get(ck);")
s = s.replace("maintCache.set(key, { value, at: Date.now() });", "maintCache.set(ck, { value, at: Date.now() });")
open(p, "w", encoding="utf-8").write(s)
subprocess.run(["git", "config", "user.name", "pally-sync"], check=True)
subprocess.run(["git", "config", "user.email", "pally-sync@users.noreply.github.com"], check=True)
subprocess.run(["git", "add", p], check=True)
r = subprocess.run(["git", "commit", "-m", "fix: hooks maintenance cache key name"])
if r.returncode == 0:
    subprocess.run(["git", "push", "origin", "HEAD:main"], check=True)
