"""Account page fix: bidi-safe Persian stat text and safe image URLs."""
import io, sys

P = "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/routes/account/+page.svelte"
A = "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/lib/api.ts"

REPL = [
  ('<span>نقش: {user.role}</span>', '<span>نقش: <bdi dir="ltr">{user.role}</bdi></span>'),
  ('{#if user.avatar_url && !avatarFailed}\n              <img src={user.avatar_url}',
   '{#if safeMediaUrl(user.avatar_url) && !avatarFailed}\n              <img src={safeMediaUrl(user.avatar_url)}'),
  ('{#if user.avatar_url && !avatarFailed}<img src={user.avatar_url}',
   '{#if safeMediaUrl(user.avatar_url) && !avatarFailed}<img src={safeMediaUrl(user.avatar_url)}'),
  ('<span class="stm-xp-pts">{faNum(level.xp)} امتیاز</span>',
   '<span class="stm-xp-pts"><bdi>{faNum(level.xp)}</bdi> امتیاز</span>'),
  ('<span class="stm-xp-next">تا لول {faNum(level.level + 1)}: {faNum(Math.max(0, (level.next_level_xp ?? 0) - level.xp))} امتیاز دیگه</span>',
   '<span class="stm-xp-next">تا لول <bdi>{faNum(level.level + 1)}</bdi>، <bdi>{faNum(Math.max(0, (level.next_level_xp ?? 0) - level.xp))}</bdi> امتیاز دیگه</span>'),
  ('<strong>لول {faNum(level.level)}</strong>', '<strong>لول <bdi>{faNum(level.level)}</bdi></strong>'),
  ('<div><dt>کتابخانه</dt><dd>{faNum(libraryItems.length)}</dd></div>',
   '<div><dt>کتابخانه</dt><dd><bdi>{faNum(libraryItems.length)}</bdi></dd></div>'),
  ("<div><dt>اچیومنت باز</dt><dd>{achievements ? `${faNum(achievements.unlocked)} / ${faNum(achievements.total)}` : '—'}</dd></div>",
   '<div><dt>اچیومنت باز</dt><dd>{#if achievements}<bdi dir="ltr">{faNum(achievements.unlocked)} / {faNum(achievements.total)}</bdi>{:else}—{/if}</dd></div>'),
  ("<div><dt>بازی‌های اچیومنت‌دار</dt><dd>{achievements ? faNum(achievements.games_count) : '—'}</dd></div>",
   '<div><dt>بازی‌های اچیومنت‌دار</dt><dd>{#if achievements}<bdi>{faNum(achievements.games_count)}</bdi>{:else}—{/if}</dd></div>'),
  ('<span class="level-xp">{faNum(level.xp)} امتیاز</span>',
   '<span class="level-xp"><bdi>{faNum(level.xp)}</bdi> امتیاز</span>'),
  ('<p class="level-hint">تا لول {faNum(level.level + 1)}: {faNum(Math.max(0, (level.next_level_xp ?? 0) - level.xp))} امتیاز دیگه</p>',
   '<p class="level-hint">تا لول <bdi>{faNum(level.level + 1)}</bdi>، <bdi>{faNum(Math.max(0, (level.next_level_xp ?? 0) - level.xp))}</bdi> امتیاز دیگه</p>'),
  ('<p class="xp-cap-hint">سقف امروز: {faNum(xpSummary.daily_cap)} امتیاز · امروز {faNum(xpSummary.today_xp)} امتیاز</p>',
   '<p class="xp-cap-hint">سقف امروز: <bdi>{faNum(xpSummary.daily_cap)}</bdi> امتیاز · امروز <bdi>{faNum(xpSummary.today_xp)}</bdi> امتیاز</p>'),
  ('<span class="ach-total">{faNum(achievements.unlocked)} از {faNum(achievements.total)} باز شده</span>',
   '<span class="ach-total"><bdi>{faNum(achievements.unlocked)}</bdi> از <bdi>{faNum(achievements.total)}</bdi> باز شده</span>'),
  ('<span class="ach-count">{faNum(game.unlocked)} / {faNum(game.total)} · {faNum(game.percent)}٪</span>',
   '<span class="ach-count"><bdi dir="ltr">{faNum(game.unlocked)} / {faNum(game.total)}</bdi> · <bdi>{faNum(game.percent)}٪</bdi></span>'),
  ('<p class="muted">تا {faNum(appearanceData.options.pinned_max)} بازی از کتابخانه‌ات را انتخاب کن تا در صفحهٔ عمومی پروفایل نمایش داده شود.</p>',
   '<p class="muted">تا <bdi>{faNum(appearanceData.options.pinned_max)}</bdi> بازی از کتابخانه‌ات را انتخاب کن تا در صفحهٔ عمومی پروفایل نمایش داده شود.</p>'),
  ('فعال تا {faDate(token.expires_at)}', 'فعال تا <bdi>{faDate(token.expires_at)}</bdi>'),
  ('</style>', '  bdi{unicode-bidi:isolate}\n</style>'),
]

s = io.open(P, encoding="utf-8").read()
changed = 0
for old, new in REPL:
    if new in s:
        continue
    if old not in s:
        print("MISS:", old[:70], file=sys.stderr)
        continue
    s = s.replace(old, new)
    changed += 1
io.open(P, "w", encoding="utf-8").write(s)

a = io.open(A, encoding="utf-8").read()
old_ok = "if (text.startsWith('/data/') || text.startsWith('/assets/') || /^https:\\/\\//i.test(text)) return text;"
new_ok = "if (text.startsWith('/data/') || text.startsWith('/assets/') || text.startsWith('/api/') || /^https:\\/\\//i.test(text)) return text;"
if new_ok not in a:
    if old_ok not in a:
        raise SystemExit("api.ts anchor missing")
    a = a.replace(old_ok, new_ok, 1)
    io.open(A, "w", encoding="utf-8").write(a)
    print("api.ts patched")
print("patched", changed, "account replacements")
