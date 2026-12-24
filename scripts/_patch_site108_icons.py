"""Release 108b: icon proxy fallbacks (economy image host + public image proxy) and community page economy hashes."""
import io

P = "Ritrohub/ritrohub/Ritro_backend/R.i.s.h/app/api/achievement_art.py"
s = io.open(P, encoding="utf-8").read()

old_hosts = '''_ICON_HOSTS = (
    "https://cdn.cloudflare.steamstatic.com/steamcommunity/public/images/apps/{appid}/{hash}.jpg",
    "https://steamcdn-a.akamaihd.net/steamcommunity/public/images/apps/{appid}/{hash}.jpg",
    "https://community.cloudflare.steamstatic.com/economy/image/class/{appid}/{hash}/64fx64f",
)'''
new_hosts = '''_ICON_HOSTS = (
    "https://cdn.cloudflare.steamstatic.com/steamcommunity/public/images/apps/{appid}/{hash}.jpg",
    "https://community.fastly.steamstatic.com/economy/image/{hash}/64fx64f",
    "https://community.cloudflare.steamstatic.com/economy/image/{hash}/64fx64f",
    "https://steamcdn-a.akamaihd.net/steamcommunity/public/images/apps/{appid}/{hash}.jpg",
    "https://wsrv.nl/?url=c{iurl}%2Fsteamcommunity%2Fpublic%2Fimages%2Fapps%2F{appid}%2F{hash}.jpg&w=64&h=64&output=jpg",
)
_IURL = "dn.cloudflare.steamstatic.com"'''
if old_hosts in s:
    s = s.replace(old_hosts, new_hosts, 1)
elif "wsrv.nl" not in s:
    raise SystemExit("hosts anchor missing")

old_call = '        url = template.format(appid=appid, hash=icon_hash)'
new_call = '        url = template.format(appid=appid, hash=icon_hash, iurl=_IURL)'
if old_call in s:
    s = s.replace(old_call, new_call, 1)

old_comm = '''    pattern = re.compile(r'<img[^>]+src="[^"]*/apps/' + str(appid) + r'/([0-9a-fA-F]{8,64})\\.jpg"')'''
new_comm = '''    pattern = re.compile(r'<img[^>]+src="[^"]*(?:/apps/' + str(appid) + r'/|/economy/image/)([0-9a-fA-F]{8,64})(?:\\.jpg|/)')'''
if old_comm in s:
    s = s.replace(old_comm, new_comm, 1)
elif "/economy/image/" not in s:
    raise SystemExit("community regex anchor missing")

io.open(P, "w", encoding="utf-8").write(s)
print("icon patch ok")
