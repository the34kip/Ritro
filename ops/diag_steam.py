import time, urllib.request, os, subprocess
def t(url):
    s = time.time()
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=12) as r:
            data = r.read(200)
            print('DIAG', url.split('?')[0], r.status, len(data), round(time.time()-s, 2), flush=True)
    except Exception as e:
        print('DIAG', url.split('?')[0], 'ERR', type(e).__name__, str(e)[:120], round(time.time()-s, 2), flush=True)
t('https://store.steampowered.com/api/store_item_assets?appids=1017180&cc=us&l=en')
t('https://store.steampowered.com/api/appdetails?appids=1017180&cc=us&l=english')
t('https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/1017180/library_600x900.jpg')
t('https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/steam/1017180.webp')
t('https://raw.githubusercontent.com/the34kip/ritro-images/main/covers/steam/1017180.webp')
t('https://api.github.com/repos/the34kip/ritro-images')
print('ENV', {k: bool(os.environ.get(k)) for k in ('GITHUB_IMAGES_TOKEN', 'GITHUB_TOKEN', 'GITHUB_IMAGES_REPO', 'GITHUB_IMAGES_BRANCH')}, flush=True)
print(subprocess.run(['ps', 'aux'], capture_output=True, text=True).stdout[-1200:], flush=True)
