"""Release 108: Steam-style profile header for /account (hero, avatar frame, level + XP, tabs)."""
import io

P = "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/routes/account/+page.svelte"
s = io.open(P, encoding="utf-8").read()

HERO = '''
    <header class="stm-hero" style={`--stm-accent:${appearanceData?.is_pro && appearanceDraft.accent ? appearanceDraft.accent : 'var(--accent)'}`}>
      <div class="stm-hero-art" aria-hidden="true">
        {#if appearanceData?.is_pro && safeMediaUrl(appearanceDraft.banner)}
          <img src={safeMediaUrl(appearanceDraft.banner)} alt="" />
        {:else}
          <span class="stm-hero-preset"></span>
        {/if}
      </div>
      <div class="stm-hero-in">
        <div class="stm-ava-wrap">
          <span class="stm-ava" class:is-pro={appearanceData?.is_pro}>
            {#if user.avatar_url && !avatarFailed}
              <img src={user.avatar_url} alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror={() => (avatarFailed = true)} />
            {:else}
              <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/user.png" width="34" height="34" alt="" aria-hidden="true" />
            {/if}
          </span>
          {#if level}<span class="stm-ava-level" title={`لول ${faNum(level.level)}`}><b>{faNum(level.level)}</b></span>{/if}
        </div>
        <div class="stm-hero-who">
          <span class="stm-kicker">پروفایل من</span>
          <h1><bdi dir="auto">{user.display_name || user.username}</bdi></h1>
          <p class="stm-hero-meta">
            <span>نقش: {user.role}</span>
            {#if user.is_trusted}<span>· کاربر ویژه</span>{/if}
            {#if user.public_id}<a href={`/member/${user.public_id}`}>دیدن پروفایل عمومی</a>{/if}
          </p>
        </div>
        <div class="stm-hero-actions">
          {#if isStaff}<a class="btn secondary small" href="/admin"><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/shield.png" width="16" height="16" alt="" aria-hidden="true" />پنل مدیریت</a>{/if}
          <button class="btn secondary small" onclick={logout}><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/logout.png" width="16" height="16" alt="" aria-hidden="true" />خروج</button>
        </div>
      </div>
      <div class="stm-hero-strip">
        {#if level}
          <div class="stm-xp">
            <div class="stm-xp-row">
              <strong>لول {faNum(level.level)}</strong>
              <span class="stm-xp-pts">{faNum(level.xp)} امتیاز</span>
              <span class="stm-xp-next">تا لول {faNum(level.level + 1)}: {faNum(Math.max(0, (level.next_level_xp ?? 0) - level.xp))} امتیاز دیگه</span>
            </div>
            <div class="stm-xp-bar" role="progressbar" aria-label="پیشرفت تا لول بعد" aria-valuemin="0" aria-valuemax="100" aria-valuenow={levelProgress}>
              <span style={`width:${levelProgress}%`}></span>
            </div>
          </div>
        {/if}
        <dl class="stm-quick">
          <div><dt>کتابخانه</dt><dd>{faNum(libraryItems.length)}</dd></div>
          <div><dt>اچیومنت باز</dt><dd>{achievements ? `${faNum(achievements.unlocked)} / ${faNum(achievements.total)}` : '—'}</dd></div>
          <div><dt>بازی‌های اچیومنت‌دار</dt><dd>{achievements ? faNum(achievements.games_count) : '—'}</dd></div>
        </dl>
      </div>
    </header>
'''

CSS = '''
  .account-head{display:none}
  .stm-hero{position:relative;overflow:hidden;background:#0d0d0d;display:grid}
  .stm-hero-art{position:absolute;inset:0}
  .stm-hero-art img{width:100%;height:100%;object-fit:cover;filter:brightness(.62)}
  .stm-hero-preset{position:absolute;inset:0;background:linear-gradient(180deg,#1a1a1a,#0a0a0a 70%,#050505)}
  .stm-hero-preset:after{content:"";position:absolute;inset:0;background:radial-gradient(120% 90% at 18% 0%,rgba(255,255,255,.12),transparent 60%)}
  .stm-hero-in{position:relative;z-index:1;display:flex;align-items:flex-end;gap:var(--s4);flex-wrap:wrap;padding:var(--s5) var(--s4) var(--s3);min-height:140px}
  .stm-ava-wrap{position:relative;width:104px;height:104px;flex:none}
  .stm-ava{display:grid;place-items:center;width:104px;height:104px;overflow:hidden;background:#141414;border:3px solid var(--accent)}
  .stm-ava.is-pro{border-color:var(--stm-accent)}
  .stm-ava img{width:100%;height:100%;object-fit:cover}
  .stm-ava-level{position:absolute;inset-inline-end:-8px;inset-block-end:-8px;min-width:34px;height:34px;display:grid;place-items:center;padding:0 6px;background:var(--accent);color:var(--accent-ink);font-family:var(--face-display);font-weight:800;border:3px solid #0d0d0d}
  .stm-hero-who{flex:1;min-width:180px;display:grid;gap:2px}
  .stm-kicker{font-size:11px;letter-spacing:.14em;color:var(--w-56);text-transform:uppercase}
  .stm-hero-who h1{margin:0;font-family:var(--face-display);font-size:var(--fs-h2);line-height:1.25;color:#fff}
  .stm-hero-meta{margin:0;display:flex;flex-wrap:wrap;gap:6px;font-size:var(--fs-cap);color:#bdbdbd}
  .stm-hero-meta a{color:var(--accent)}
  .stm-hero-actions{display:flex;gap:var(--s2);flex-wrap:wrap;align-items:center}
  .stm-hero-strip{position:relative;z-index:1;display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:var(--s4);align-items:center;padding:var(--s3) var(--s4);background:rgba(0,0,0,.72)}
  .stm-xp{display:grid;gap:6px}
  .stm-xp-row{display:flex;align-items:baseline;gap:var(--s3);flex-wrap:wrap;font-size:var(--fs-cap)}
  .stm-xp-row strong{font-family:var(--face-display);font-size:var(--fs-meta);color:#fff}
  .stm-xp-pts{color:var(--accent);font-weight:700}
  .stm-xp-next{color:var(--w-56);margin-inline-start:auto}
  .stm-xp-bar{height:8px;background:#1c1c1c;overflow:hidden}
  .stm-xp-bar span{display:block;height:100%;background:var(--accent)}
  .stm-quick{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:0}
  .stm-quick div{padding:8px 10px;background:var(--surface-2);min-width:0}
  .stm-quick dt{font-size:11px;color:var(--w-56);line-height:1.5}
  .stm-quick dd{margin:0;font-family:var(--face-display);font-weight:800;font-size:var(--fs-h3);color:var(--ink)}
  .account-jump{position:sticky;top:0;z-index:5;background:var(--surface-2);padding:2px;gap:2px;flex-wrap:nowrap;overflow-x:auto}
  .account-jump .tab{flex:1 1 auto;text-align:center;background:transparent;color:var(--w-72);min-height:38px;display:inline-flex;align-items:center;justify-content:center}
  .account-jump .tab:hover{background:var(--surface-3);color:var(--ink)}
  @media (max-width:760px){.stm-hero-strip{grid-template-columns:1fr}.stm-quick{grid-template-columns:repeat(3,minmax(0,1fr))}}
'''

if "stm-hero" not in s:
    anchor = "  {:else if user}\n"
    if anchor not in s:
        raise SystemExit("user anchor missing")
    s = s.replace(anchor, anchor + HERO, 1)
    if "</style>" not in s:
        raise SystemExit("style close missing")
    s = s.replace("</style>", CSS + "</style>", 1)
    io.open(P, "w", encoding="utf-8").write(s)
    print("account patched")
print("ACCOUNT_OK")
