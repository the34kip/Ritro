import os, sys, json, urllib.request
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M

IDS = [24, 25, 26, 27, 109, 110, 112, 113, 115]

def emit(tag, obj):
    print("OFD " + tag + " " + json.dumps(obj, ensure_ascii=False, default=str), flush=True)

def tail(u, n=70):
    return (u or "")[-n:]

db = SessionLocal()
info = {}
try:
    from app.services import github_images as gi
    info['images_repo'] = gi.repo(); info['images_branch'] = gi.branch(); info['images_base'] = gi.base_url()
    info['images_token'] = bool(gi.token())
    info['uploads_ok'] = os.path.isdir("/app/site/data/uploads")
    try:
        import PIL; info['pil'] = PIL.__version__
    except Exception as e:
        info['pil'] = 'ERR '+repr(e)
except Exception as e:
    info['gi_err'] = repr(e)
info['env_keys'] = sorted([k for k in os.environ if any(s in k.upper() for s in ('GITHUB','TOKEN','UPLOAD','FRONTEND'))])
info['frontend_dir'] = os.getenv('FRONTEND_DIR') or '/app/site'
emit('INFO', info)

co = []
for c in db.query(M.Company).order_by(M.Company.id).all():
    co.append({'id': c.id, 'name': c.name, 'en': c.name_en, 'slug': c.slug, 'logo': (c.logo or '')[-60:]})
emit('COMPANIES', co)

ss = []
for s in db.query(M.SourceSite).order_by(M.SourceSite.id).all():
    ss.append({'id': s.id, 'name': s.name, 'url': s.url, 'logo': (s.logo or '')[-60:], 'kind': s.kind, 'platform': s.platform})
emit('SOURCES', ss)

rows_out = []
for lid in IDS:
    r = db.get(M.DownloadListing, lid)
    if not r:
        emit('LISTING', {'id': lid, 'missing': True}); continue
    eds = db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == lid).order_by(M.ListingEdition.sort_order, M.ListingEdition.id).all()
    d = {'id': lid, 'title': r.title, 'slug': r.slug, 'kind': r.kind, 'status': r.status,
         'version': r.version, 'latest': r.latest_version, 'size': r.file_size_label, 'fmt': r.file_format,
         'pw': r.archive_password, 'appid': r.steam_appid, 'company_id': r.company_id,
         'companies': r.companies, 'images': r.images, 'gallery_media': r.gallery_media,
         'parts': [{'l': (p.get('label') or '')[:45], 'u': tail(p.get('url'))} for p in (r.download_parts or [])],
         'parts_n': len(r.download_parts or []),
         'eds': [{'id': e.id, 'title': e.title, 'version': e.version, 'size': e.size_label, 'def': e.is_default,
                  'parts_n': len(e.download_parts or []), 'pw': e.archive_password} for e in eds],
         'src': r.source_site_url, 'src_name': r.source_site_name, 'src_id': r.source_id,
         'tags': r.tags, 'published': bool(r.published_at)}
    emit('LISTING', d)
    rows_out.append(d)

# par30 parse
from app.services import link_import as li
for d in rows_out:
    url = d.get('src') or ''
    out = {'id': d['id'], 'src': url}
    try:
        raw, ct, final = li.fetch_page(url, timeout=15)
        p = li.read_par30_post(raw, ct or '', url)
        out['title'] = p.get('title')
        out['pw'] = p.get('archive_password')
        out['meta'] = p.get('metadata')
        out['desc_len'] = len(p.get('description') or '')
        out['groups'] = [{'v': (g.get('version_number') or '')[:40], 'crack': g.get('crack')[:30], 'size': g.get('size'),
                          'label': (g.get('label') or '')[:60], 'n': len(g.get('urls') or []),
                          'urls': [tail(u, 80) for u in (g.get('urls') or [])]} for g in (p.get('download_groups') or [])]
        out['parts_n'] = len(p.get('download_parts') or [])
        out['version'] = (p.get('version') or '')[:60]
    except Exception as e:
        out['err'] = type(e).__name__ + ':' + str(e)[:120]
    emit('PAR30', out)

# steam
for d in rows_out:
    appid = d.get('appid')
    if not appid: continue
    out = {'id': d['id'], 'appid': appid}
    try:
        u = f"https://store.steampowered.com/api/appdetails?appids={appid}&l=en&cc=us"
        req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=15) as resp:
            j = json.loads(resp.read().decode('utf-8', 'replace'))
        v = (j.get(str(appid)) or {})
        if v.get('success'):
            x = v.get('data') or {}
            out.update({'name': x.get('name'), 'dev': x.get('developers'), 'pub': x.get('publishers'),
                        'release': (x.get('release_date') or {}).get('date'),
                        'header': x.get('header_image'),
                        'capsule': x.get('capsule_imagev5') or x.get('capsule_image'),
                        'lib': (x.get('library_600x900_2x') or x.get('library_600x900') or None),
                        'ss': [(s.get('path_thumbnail') or '')[:0] + tail(s.get('path_full'), 80) for s in (x.get('screenshots') or [])][:6]})
        else:
            out['success'] = False
    except Exception as e:
        out['err'] = type(e).__name__ + ':' + str(e)[:100]
    emit('STEAM', out)

# what files exist locally under uploads/listings (count + sample)
try:
    ldir = os.path.join('/app/site/data/uploads/listings')
    files = sorted(os.listdir(ldir)) if os.path.isdir(ldir) else []
    emit('LOCALFILES', {'dir': ldir, 'n': len(files), 'sample': files[:15]})
except Exception as e:
    emit('LOCALFILES', {'err': repr(e)})

db.close()
print('DUMP_DONE', flush=True)
