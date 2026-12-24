"""Release 108 patch: achievements API routes, member friends, game achievements (AWNext shape)."""
import io


def edit(path, pairs):
    with io.open(path, encoding="utf-8") as f:
        s = f.read()
    for old, new in pairs:
        if new in s:
            continue
        if old not in s:
            raise SystemExit("ANCHOR NOT FOUND in %s: %r" % (path, old[:80]))
        s = s.replace(old, new, 1)
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(s)
    print("patched", path)


R = "Ritrohub/ritrohub/"
edit(R + "Ritro_backend/R.i.s.h/app/main.py", [
    ("from app.api import (\n    account,\n    achievements,",
     "from app.api import (\n    account,\n    achievement_art,\n    achievements,"),
    ("app.include_router(achievements.router)\n",
     "app.include_router(achievements.router)\napp.include_router(achievement_art.router)\n"),
])

FRIENDS_BLOCK = """    friends_list: list[dict] = []
    friends_total = 0
    try:
        from app.api.launcher_social import Friend
        friend_rows = (db.query(Friend)
                         .filter(Friend.status == "accepted",
                                 or_(Friend.requester_id == row.id, Friend.addressee_id == row.id))
                         .all())
        friends_total = len(friend_rows)
        for fr in friend_rows[:24]:
            other_id = fr.addressee_id if fr.requester_id == row.id else fr.requester_id
            other = db.get(User, other_id)
            if other is None or not getattr(other, "is_active", True) or not other.public_id:
                continue
            other_look = profile_service.public_user_appearance(getattr(other, "profile_appearance", None))
            if not pro_service.is_pro(other):
                for key in profile_service.PRO_ONLY_FIELDS:
                    other_look.pop(key, None)
            friends_list.append({
                "public_id": other.public_id,
                "display_name": other.display_name or other.username,
                "avatar_url": str(other_look.get("avatar") or (other.steam_avatar_url or other.google_avatar_url or other.github_avatar_url or "")),
                "url": site_urls.member_path(other.public_id),
            })
    except Exception:
        friends_list = []
        friends_total = 0
    payload = {
        "public_id": row.public_id,"""

edit(R + "Ritro_backend/R.i.s.h/app/api/downloads.py", [
    ('    payload = {\n        "public_id": row.public_id,', FRIENDS_BLOCK),
    ('        "achievements": achievement_service.profile_block(db, row.id),\n    }',
     '        "achievements": achievement_service.profile_block(db, row.id),\n        "friends": friends_list,\n        "friends_total": int(friends_total),\n    }'),
])

LP = R + "RitroHUB.ir/frontend/src/lib/components/ListingPage.svelte"
SCRIPT_BLOCK = """  let steamStoreUrl = $derived<string>(String(steam?.store_url || (steam?.appid ? `https://store.steampowered.com/app/${steam.appid}/` : '')).trim());
  // Release 108: achievement definitions for the game (AWNext field shape), fetched
  // from our own API which proxies the icons - no Steam CDN link in the page.
  type GameAchDef = { name: string; displayName: string; description: string; hidden: boolean; icon: string; icongray: string };
  let gameAch = $state<GameAchDef[]>([]);
  let gameAchLoadedFor = '';
  $effect(() => {
    const appid = String((listing as any)?.steam_appid ?? (steam as any)?.appid ?? (steam as any)?.app_id ?? '').replace(/\\D/g, '');
    if (!appid || gameAchLoadedFor === appid) return;
    gameAchLoadedFor = appid;
    fetch(`/api/achievements/game/${appid}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => { if (data && Array.isArray(data.achievements)) gameAch = data.achievements; })
      .catch(() => {});
  });"""

MARKUP_OLD = """        <a class="steam-store-link" href={steamStoreUrl} target="_blank" rel="noopener noreferrer">صفحه در استیم</a>
      </div>
    {/if}
"""
MARKUP_NEW = """        <a class="steam-store-link" href={steamStoreUrl} target="_blank" rel="noopener noreferrer">صفحه در استیم</a>
      </div>
    {/if}

    {#if gameAch.length}
      <div class="steam-facts game-achievements" aria-labelledby="game-ach-title">
        <header class="steam-facts-head">
          <span class="eyebrow dsk-eyebrow">ACHIEVEMENTS</span>
          <h3 id="game-ach-title">اچیومنت‌های بازی <span class="game-ach-count">{fa(gameAch.length)} مورد</span></h3>
        </header>
        <ul class="game-ach-list">
          {#each gameAch as ach (ach.name)}
            <li class="game-ach-item" class:is-hidden={ach.hidden}>
              <span class="game-ach-ico">
                {#if ach.icon}<img src={ach.icon} alt="" width="48" height="48" loading="lazy" decoding="async" />{:else}<span aria-hidden="true">{(ach.displayName || ach.name || '?').slice(0, 1)}</span>{/if}
              </span>
              <span class="game-ach-text">
                <b dir="auto">{ach.hidden ? 'اچیومنت پنهان' : (ach.displayName || ach.name)}</b>
                {#if ach.description && !ach.hidden}<small dir="auto">{ach.description}</small>{/if}
              </span>
            </li>
          {/each}
        </ul>
      </div>
    {/if}
"""

STYLE_NEW = """  .game-ach-count{font-size:var(--fs-cap);color:var(--w-56);font-weight:400;margin-inline-start:8px}
  .game-ach-list{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px}
  .game-ach-item{display:flex;align-items:center;gap:10px;min-width:0;padding:8px;background:var(--surface-2)}
  .game-ach-ico{width:48px;height:48px;flex:none;display:grid;place-items:center;overflow:hidden;background:#0a0a0a;font-family:var(--face-display);font-weight:800;color:var(--w-56)}
  .game-ach-ico img{width:100%;height:100%;object-fit:contain}
  .game-ach-text{display:grid;gap:2px;min-width:0}
  .game-ach-text b{font-size:var(--fs-cap);color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .game-ach-text small{font-size:11px;color:var(--w-56);line-height:1.6;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
  .game-ach-item.is-hidden .game-ach-ico img{filter:grayscale(1) brightness(.5)}
</style>"""

edit(LP, [
    ("  import { faDate } from '$lib/dates';",
     "  import { faDate } from '$lib/dates';\n  import { achIcon, achLabel, type AchItem } from '$lib/ach';"),
    ("  let steamStoreUrl = $derived<string>(String(steam?.store_url || (steam?.appid ? `https://store.steampowered.com/app/${steam.appid}/` : '')).trim());",
     SCRIPT_BLOCK),
    (MARKUP_OLD, MARKUP_NEW),
    ("</style>", STYLE_NEW),
])
print("ALL OK")
