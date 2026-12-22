<script lang="ts">
  import Seo from '$lib/components/Seo.svelte';
  import Switch from '$lib/components/Switch.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { page } from '$app/state';
  import { onMount } from 'svelte';
  import { api, safeMediaUrl, type AppearanceOptions, type ProfileAppearance } from '$lib/api';
  import { adultBlurred } from '$lib/adult.svelte';
  import SteamList from '$lib/components/SteamList.svelte';
  import type { LibraryItem } from '$lib/api';
  
  let user = $state<any>(null);
  let error = $state('');
  // Avatar URLs come from GitHub/Steam; when that host is unreachable the glyph stays.
  let avatarFailed = $state(false);
  let loading = $state(true);
  let tab = $state<'library' | 'profile' | 'security'>('library');
  let libraryItems = $state<LibraryItem[]>([]);
  let libraryError = $state('');
  let libraryBusy = $state('');

  async function loadLibrary() {
    try {
      const r = await api<{ items: LibraryItem[] }>('/api/account/library');
      libraryItems = r.items ?? [];
      libraryError = '';
    } catch (e) {
      libraryError = e instanceof Error ? e.message : 'کتابخانه نیامد';
    }
  }

  type AchievementItem = { api_name: string; unlocked: boolean; unlocked_at: string | null; icon_hash: string; icon_url: string };
  type AchievementGame = { appid: number; game_title: string; total: number; unlocked: number; percent: number; achievements: AchievementItem[] };
  type AchievementSummary = { total: number; unlocked: number; percent: number; games_count: number; games: AchievementGame[] };
  let achievements = $state<AchievementSummary | null>(null);
  let achievementsError = $state('');

  async function loadAchievements() {
    try {
      achievements = await api<AchievementSummary>('/api/account/achievements');
      achievementsError = '';
    } catch (e) {
      achievementsError = e instanceof Error ? e.message : 'دستاوردها نیومد';
    }
  }

  async function removeFromLibrary(slug: string) {
    if (libraryBusy) return;
    libraryBusy = slug;
    try {
      await api(`/api/downloads/${encodeURIComponent(slug)}/library`, { method: 'POST' });
      libraryItems = libraryItems.filter((item: any) => item.slug !== slug);
    } catch (e) {
      libraryError = e instanceof Error ? e.message : 'از کتابخانه برداشته نشد';
    } finally {
      libraryBusy = '';
    }
  }
  let locale = $derived((page.data as any).locale === 'en' ? 'en' : 'fa');
  let isStaff = $derived(Boolean(user && ['content_admin', 'admin', 'owner'].includes(user.role)));

  onMount(async () => {
    try {
      const r = await api<{ user: any }>('/api/account/profile');
      user = r.user;
      await Promise.all([loadDevices(), loadTokens(), loadLevel(), loadXp(), loadAppearance(), loadLibraryGames(), loadLibrary(), loadAchievements()]);
    } catch (e) {
      error = e instanceof Error ? e.message : 'برای دیدن حسابت وارد شو';
    } finally {
      loading = false;
    }
  });

  type LevelBlock = {
    xp: number; level: number; achievements: number; games: number;
    show_level: boolean; level_start_xp?: number; next_level_xp?: number;
  };
  let level = $state<LevelBlock | null>(null);
  let levelError = $state('');
  let savingLevelVisibility = $state(false);
  const faNum = (value: number) => Number(value || 0).toLocaleString('fa-IR');
  let levelProgress = $derived.by(() => {
    if (!level || !level.xp) return 0;
    const start = Number(level.level_start_xp ?? 0);
    const next = Number(level.next_level_xp ?? 0);
    if (next <= start) return 100;
    return Math.max(0, Math.min(100, Math.round(((level.xp - start) / (next - start)) * 100)));
  });

  async function loadLevel() {
    try {
      level = await api<LevelBlock>('/api/account/level');
    } catch (e) {
      levelError = e instanceof Error ? e.message : 'اطلاعات لول نیومد';
    }
  }

  type XpEvent = { id: number; kind: string; kind_label: string; points: number; created_at: string | null };
  type XpSummary = {
    xp: number; level: number; level_start_xp: number; next_level_xp: number;
    daily_cap: number; today_xp: number; events: XpEvent[];
  };
  let xpSummary = $state<XpSummary | null>(null);
  let xpError = $state('');

  async function loadXp() {
    try {
      xpSummary = await api<XpSummary>('/api/account/xp');
    } catch (e) {
      xpError = e instanceof Error ? e.message : 'امتیازها نیومد';
    }
  }

  async function saveLevelVisibility(next: boolean) {
    if (!level) return;
    savingLevelVisibility = true;
    levelError = '';
    try {
      level = await api<LevelBlock>('/api/account/level', {
        method: 'PATCH',
        body: JSON.stringify({ show_level: next })
      });
    } catch (e) {
      levelError = e instanceof Error ? e.message : 'تنظیم نمایش لول ذخیره نشد';
    } finally {
      savingLevelVisibility = false;
    }
  }

  type Device = { id: number; label: string; current: boolean; last_seen_label: string };
  let devices = $state<Device[]>([]);
  let devicesError = $state('');

  async function loadDevices() {
    try {
      const r = await api<{ items: Device[] }>('/api/account/devices');
      devices = r.items ?? [];
    } catch (e) {
      devicesError = e instanceof Error ? e.message : 'فهرست دستگاه‌ها نیومد';
    }
  }

  async function revokeDevice(id: number) {
    try {
      await api(`/api/account/devices/${id}`, { method: 'DELETE' });
      await loadDevices();
    } catch (e) {
      devicesError = e instanceof Error ? e.message : 'خروج از دستگاه انجام نشد';
    }
  }

  type ApiToken = {
    id: number; name: string; prefix: string; scopes: string[];
    created_at: string | null; last_used_at: string | null;
    expires_at: string | null; status: string;
  };
  let tokens = $state<ApiToken[]>([]);
  let tokensError = $state('');
  let tokenName = $state('');
  let creatingToken = $state(false);
  let newToken = $state('');
  let copiedToken = $state(false);
  let copyTimer: ReturnType<typeof setTimeout> | undefined;

  function faDate(iso: string | null | undefined): string {
    if (!iso) return '—';
    try {
      return new Intl.DateTimeFormat('fa-IR', { year: 'numeric', month: 'short', day: 'numeric' }).format(new Date(iso));
    } catch {
      return '—';
    }
  }

  async function loadTokens() {
    try {
      const r = await api<{ items: ApiToken[] }>('/api/account/tokens');
      tokens = r.items ?? [];
    } catch (e) {
      tokensError = e instanceof Error ? e.message : 'فهرست توکن‌ها نیومد';
    }
  }

  async function createToken() {
    const name = tokenName.trim();
    if (!name) {
      tokensError = 'اسم دستگاه رو بنویس؛ مثلاً «لپ‌تاپ ویندوز».';
      return;
    }
    creatingToken = true;
    tokensError = '';
    try {
      const r = await api<{ token: string; item: ApiToken }>('/api/account/tokens', {
        method: 'POST',
        body: JSON.stringify({ name, days: 180 })
      });
      newToken = r.token;
      tokenName = '';
      copiedToken = false;
      await loadTokens();
    } catch (e) {
      tokensError = e instanceof Error ? e.message : 'ساخت توکن انجام نشد';
    } finally {
      creatingToken = false;
    }
  }

  async function revokeToken(id: number) {
    tokensError = '';
    try {
      await api(`/api/account/tokens/${id}`, { method: 'DELETE' });
      await loadTokens();
    } catch (e) {
      tokensError = e instanceof Error ? e.message : 'لغو توکن انجام نشد';
    }
  }

  async function copyToken() {
    try {
      await navigator.clipboard.writeText(newToken);
      copiedToken = true;
      if (copyTimer) clearTimeout(copyTimer);
      copyTimer = setTimeout(() => (copiedToken = false), 2500);
    } catch {
      tokensError = 'کپی نشد؛ خودت انتخابش کن و کپی بگیر.';
    }
  }

  // Release 81: the profile look — avatar, bio and pinned games for everyone; banner
  // and colours for a Pro account (the server refuses the fancy fields otherwise).
  type AppearanceState = { appearance: ProfileAppearance; is_pro: boolean; options: AppearanceOptions };
  let appearanceData = $state<AppearanceState | null>(null);
  let appearanceDraft = $state<ProfileAppearance>({});
  let appearanceError = $state('');
  let appearanceNotice = $state('');
  let appearanceSaving = $state(false);
  let appearanceUploading = $state('');
  let libraryGames = $state<{ id: number; title: string; cover: string; is_adult?: boolean }[]>([]);

  async function loadAppearance() {
    try {
      const r = await api<{ appearance: ProfileAppearance; is_pro: boolean; options: AppearanceOptions }>('/api/account/appearance');
      appearanceData = { appearance: r.appearance ?? {}, is_pro: Boolean(r.is_pro), options: r.options };
      appearanceDraft = { ...(r.appearance ?? {}), pinned: [...(r.appearance?.pinned ?? [])] };
    } catch (e) {
      appearanceError = e instanceof Error ? e.message : 'ظاهر پروفایل نیامد';
    }
  }

  async function loadLibraryGames() {
    try {
      const r = await api<{ items: any[] }>('/api/account/library?limit=200');
      libraryGames = (r.items ?? [])
        .filter((item) => ['game', 'featured'].includes(String(item.kind || '')))
        .map((item) => ({ id: Number(item.id), title: String(item.title || ''), cover: String(item.cover || ''), is_adult: Boolean(item.is_adult) }));
    } catch { libraryGames = []; }
  }

  async function uploadAppearanceImage(event: Event, kind: 'avatar' | 'banner') {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    appearanceUploading = kind; appearanceError = ''; appearanceNotice = '';
    try {
      const form = new FormData();
      form.append('file', file);
      form.append('kind', kind);
      const r = await api<{ image_url: string }>('/api/account/appearance/image', { method: 'POST', body: form });
      appearanceDraft = { ...appearanceDraft, [kind]: r.image_url };
      await saveAppearance();
    } catch (e) {
      appearanceError = e instanceof Error ? e.message : 'بارگذاری تصویر انجام نشد';
    } finally {
      appearanceUploading = '';
      input.value = '';
    }
  }

  function pickColor(field: 'accent' | 'background', value: string) {
    const next = appearanceDraft[field] === value ? '' : value;
    appearanceDraft = { ...appearanceDraft, [field]: next };
  }

  function togglePinned(id: number) {
    const max = appearanceData?.options.pinned_max ?? 6;
    const current = [...(appearanceDraft.pinned ?? [])];
    const index = current.indexOf(id);
    if (index >= 0) current.splice(index, 1);
    else if (current.length < max) current.push(id);
    else return;
    appearanceDraft = { ...appearanceDraft, pinned: current };
  }

  async function saveAppearance() {
    if (!appearanceData) return;
    appearanceSaving = true; appearanceError = ''; appearanceNotice = '';
    try {
      const r = await api<{ appearance: ProfileAppearance; message: string; is_pro: boolean }>('/api/account/appearance', {
        method: 'PATCH', body: JSON.stringify(appearanceDraft)
      });
      appearanceDraft = { ...r.appearance, pinned: [...(r.appearance?.pinned ?? [])] };
      appearanceData = { ...appearanceData, appearance: r.appearance, is_pro: Boolean(r.is_pro) };
      appearanceNotice = r.message || 'ظاهر پروفایل ذخیره شد.';
      avatarFailed = false;
      try {
        const fresh = await api<{ user: any }>('/api/account/profile');
        user = fresh.user;
      } catch { /* keep the current header */ }
    } catch (e) {
      appearanceError = e instanceof Error ? e.message : 'ذخیره ظاهر انجام نشد';
    } finally {
      appearanceSaving = false;
    }
  }

  async function logout() {
    await api('/api/auth/logout', { method: 'POST' });
    location.href = '/';
  }
</script>

<Seo
  title="پروفایل و حساب من در ریتروهاب"
  description="پروفایل، سطح و تنظیمات حساب کاربری من در ریترو؛ این صفحه خصوصی است و در نتایج جست‌وجو نمی‌آید."
  path="/account"
  robots={ROBOTS_PRIVATE}
/>



<section class="page-wrap account-page">
  <header class="page-head">
    <span class="eyebrow">ACCOUNT</span>
    <h1>{locale === 'en' ? 'My account' : 'حساب من'}</h1>
  </header>

  {#if loading}
    <div class="empty-state">داره میاد…</div>
  {:else if user}
    <div class="account-head simple-card">
      <div class="avatar">
        {#if user.avatar_url && !avatarFailed}<img src={user.avatar_url} alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror={() => (avatarFailed = true)} />{:else}<img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/user.png" width="30" height="30" alt="" aria-hidden="true" style="image-rendering:pixelated" />{/if}
      </div>
      <div class="who">
        <h2><bdi dir="auto">{user.display_name || user.username}</bdi></h2>
        <p class="muted">نقش: {user.role}{#if user.is_trusted} · کاربر ویژه{/if}</p>
        {#if user.public_id}<a class="link-btn" href={`/member/${user.public_id}`}>پروفایل من</a>{/if}
      </div>
      <div class="account-actions">
        {#if isStaff}<a class="btn secondary small" href="/admin"><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/shield.png" width="16" height="16" alt="" aria-hidden="true" style="image-rendering:pixelated" />پنل مدیریت</a>{/if}
        <button class="btn secondary small" onclick={logout}><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/logout.png" width="16" height="16" alt="" aria-hidden="true" style="image-rendering:pixelated" />خروج</button>
      </div>
    </div>

    <div class="tabs" role="tablist" aria-label="بخش‌های حساب">
      <button class="tab" class:active={tab === 'library'} role="tab" aria-selected={tab === 'library'} type="button" onclick={() => (tab = 'library')}>کتابخانه</button>
      <button class="tab" class:active={tab === 'profile'} role="tab" aria-selected={tab === 'profile'} type="button" onclick={() => (tab = 'profile')}>پروفایل</button>
      <button class="tab" class:active={tab === 'security'} role="tab" aria-selected={tab === 'security'} type="button" onclick={() => (tab = 'security')}>امنیت</button>
    </div>

    {#if tab === 'library'}
      <div class="account-panel">
        <div class="section-head">
          <div class="titles"><h2>کتابخانهٔ من</h2></div>
          <a class="more" href="/account/library">صفحهٔ کتابخانه</a>
        </div>
        {#if libraryError}<p class="error">{libraryError}</p>{/if}
        {#if libraryItems.length}
          <SteamList items={libraryItems as any} {locale} signedIn onToggle={removeFromLibrary} />
        {:else}
          <div class="empty-state ic-bookmark"><span>هنوز چیزی ذخیره نکردی؛ از دایرکتوری نشانک بزن.</span><a class="btn" href="/downloads">دیدن دانلود‌ها</a></div>
        {/if}
      </div>
    {:else if tab === 'profile'}
      <div class="account-panel">
        {#if level}
          <div class="level-block" id="level-block">
            <h2 class="profile-title">پروفایل</h2>
            {#if level.xp > 0}
              <div class="level-line">
                <strong>لول {faNum(level.level)}</strong>
                <span class="level-xp">{faNum(level.xp)} امتیاز</span>
              </div>
              <div class="level-bar" role="progressbar" aria-label="پیشرفت تا لول بعد" aria-valuemin="0" aria-valuemax="100" aria-valuenow={levelProgress}>
                <span style={`width:${levelProgress}%`}></span>
              </div>
              <p class="level-hint">تا لول {faNum(level.level + 1)}: {faNum(Math.max(0, (level.next_level_xp ?? 0) - level.xp))} امتیاز دیگه</p>
            {:else}
              <p class="level-empty">هنوز امتیازی ثبت نشده</p>
            {/if}
            <div class="level-toggle">
              <Switch checked={level.show_level} disabled={savingLevelVisibility} label="نمایش لول در صفحهٔ عمومی"
                      onchange={(value) => saveLevelVisibility(value)} />
            </div>
            {#if levelError}<p class="error">{levelError}</p>{/if}
          </div>
        {:else if levelError}
          <p class="error">{levelError}</p>
        {/if}

        {#if level && xpSummary}
          <div class="xp-history simple-card">
            <h3 class="xp-history-title">آخرین امتیازها</h3>
            {#if xpSummary.events.length}
              <ul>
                {#each xpSummary.events as event (event.id)}
                  <li>
                    <span class="xp-event-label">{event.kind_label}</span>
                    <span class="xp-points" dir="ltr">+{faNum(event.points)}</span>
                    <time class="xp-event-date" datetime={event.created_at ?? undefined}>{faDate(event.created_at)}</time>
                  </li>
                {/each}
              </ul>
            {:else}
              <p class="level-empty">هنوز امتیازی ثبت نشده</p>
            {/if}
            <p class="xp-cap-hint">سقف امروز: {faNum(xpSummary.daily_cap)} امتیاز · امروز {faNum(xpSummary.today_xp)} امتیاز</p>
          </div>
        {:else if xpError}
          <p class="error">{xpError}</p>
        {/if}

        <div class="achievements-block simple-card" id="achievements">
          <div class="section-head">
            <div class="titles"><h2>اچیومنت‌ها</h2></div>
            {#if achievements && achievements.total > 0}
              <span class="ach-total">{faNum(achievements.unlocked)} از {faNum(achievements.total)} باز شده</span>
            {/if}
          </div>
          {#if achievementsError}<p class="error">{achievementsError}</p>{/if}
          {#if achievements && achievements.games.length}
            <div class="ach-games">
              {#each achievements.games as game (game.appid)}
                <article class="ach-game">
                  <header class="ach-game-head">
                    <h3><bdi dir="auto">{game.game_title}</bdi></h3>
                    <span class="ach-count">{faNum(game.unlocked)} / {faNum(game.total)} · {faNum(game.percent)}٪</span>
                  </header>
                  <div class="ach-bar" role="progressbar" aria-label={`پیشرفت اچیومنت‌های ${game.game_title}`} aria-valuemin="0" aria-valuemax="100" aria-valuenow={game.percent}>
                    <span style={`width:${game.percent}%`}></span>
                  </div>
                  <ul class="ach-list">
                    {#each game.achievements as item (item.api_name)}
                      <li class="ach-item" class:is-locked={!item.unlocked} title={item.api_name}>
                        {#if safeMediaUrl(item.icon_url)}
                          <img src={safeMediaUrl(item.icon_url)} alt="" width="40" height="40" loading="lazy" decoding="async" referrerpolicy="no-referrer" />
                        {:else}
                          <span class="ach-icon-blank" aria-hidden="true">{item.api_name.slice(0, 1).toUpperCase()}</span>
                        {/if}
                        <span class="ach-name" dir="ltr">{item.api_name}</span>
                      </li>
                    {/each}
                  </ul>
                </article>
              {/each}
            </div>
          {:else if !achievementsError}
            <p class="muted">هنوز اچیومنتی ثبت نشده؛ لانچر ریتروهاب اچیومنت‌های بازی‌های نصب‌شده را از حساب می‌فرستد.</p>
          {/if}
        </div>

        {#if appearanceData}
          <div class="appearance-editor simple-card">
            <h2>ظاهر پروفایل</h2>
            <p class="muted">آواتار، بیو و بازی‌های پین‌شده برای همه حساب‌هاست؛ بنر و رنگ‌ها برای حساب پرو.</p>
            {#if appearanceError}<p class="error" role="alert">{appearanceError}</p>{/if}
            {#if appearanceNotice}<p class="success" role="status">{appearanceNotice}</p>{/if}

            <div class="ap-grid">
              <div class="ap-card">
                <h3>آواتار</h3>
                <div class="ap-avatar">
                  {#if safeMediaUrl(appearanceDraft.avatar)}<img src={safeMediaUrl(appearanceDraft.avatar)} alt="" />{:else}<img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/user.png" width="26" height="26" alt="" aria-hidden="true" style="image-rendering:pixelated" />{/if}
                </div>
                <div class="ap-row">
                  <label class="btn small secondary ap-file">
                    {appearanceUploading === 'avatar' ? 'داره بارگذاری می‌کنه…' : 'تغییر آواتار'}
                    <input type="file" accept="image/png,image/jpeg,image/webp,image/gif"
                           onchange={(e) => uploadAppearanceImage(e, 'avatar')} disabled={appearanceUploading !== ''} />
                  </label>
                  {#if appearanceDraft.avatar}
                    <button class="btn small secondary" type="button" onclick={() => (appearanceDraft = { ...appearanceDraft, avatar: '' })}>برداشتن آواتار</button>
                  {/if}
                </div>
              </div>

              <div class="ap-card">
                <h3>بنر</h3>
                {#if appearanceData.is_pro}
                  <div class="ap-banner">
                    {#if safeMediaUrl(appearanceDraft.banner)}<img src={safeMediaUrl(appearanceDraft.banner)} alt="" />{:else}<span>بنری انتخاب نشده</span>{/if}
                  </div>
                  <div class="ap-row">
                    <label class="btn small secondary ap-file">
                      {appearanceUploading === 'banner' ? 'داره بارگذاری می‌کنه…' : 'تغییر بنر'}
                      <input type="file" accept="image/png,image/jpeg,image/webp,image/gif"
                             onchange={(e) => uploadAppearanceImage(e, 'banner')} disabled={appearanceUploading !== ''} />
                    </label>
                    {#if appearanceDraft.banner}
                      <button class="btn small secondary" type="button" onclick={() => (appearanceDraft = { ...appearanceDraft, banner: '' })}>برداشتن بنر</button>
                    {/if}
                  </div>
                {:else}
                  <p class="ap-lock">{appearanceData.options.pro_message || 'بنر و رنگ‌های پروفایل فقط برای حساب پرو بازه.'}</p>
                {/if}
              </div>
            </div>

            <div class="field">
              <label for="ap-bio">بیو کوتاه</label>
              <textarea id="ap-bio" rows="2" maxlength={appearanceData.options.bio_max}
                        value={appearanceDraft.bio ?? ''}
                        oninput={(e) => (appearanceDraft = { ...appearanceDraft, bio: (e.currentTarget as HTMLTextAreaElement).value })}></textarea>
            </div>

            {#if appearanceData.is_pro}
              <div class="ap-colors">
                <div class="ap-color-group">
                  <h3>رنگ اکسنت</h3>
                  <div class="ap-swatches">
                    {#each appearanceData.options.accents as color (color.value)}
                      <button type="button" class="ap-swatch" class:active={(appearanceDraft.accent || '') === color.value}
                              style={`background:${color.value}`} title={color.label} aria-label={color.label}
                              onclick={() => pickColor('accent', color.value)}></button>
                    {/each}
                    <button type="button" class="ap-clear" onclick={() => (appearanceDraft = { ...appearanceDraft, accent: '' })}>پیش‌فرض</button>
                  </div>
                </div>
                <div class="ap-color-group">
                  <h3>رنگ زمینه</h3>
                  <div class="ap-swatches">
                    {#each appearanceData.options.backgrounds as color (color.value)}
                      <button type="button" class="ap-swatch" class:active={(appearanceDraft.background || '') === color.value}
                              style={`background:${color.value}`} title={color.label} aria-label={color.label}
                              onclick={() => pickColor('background', color.value)}></button>
                    {/each}
                    <button type="button" class="ap-clear" onclick={() => (appearanceDraft = { ...appearanceDraft, background: '' })}>پیش‌فرض</button>
                  </div>
                </div>
              </div>
            {/if}

            <div class="ap-pinned">
              <h3>بازی‌های محبوب پین‌شده</h3>
              <p class="muted">تا {faNum(appearanceData.options.pinned_max)} بازی از کتابخانه‌ات را انتخاب کن تا در صفحهٔ عمومی پروفایل نمایش داده شود.</p>
              {#if libraryGames.length}
                <div class="ap-games">
                  {#each libraryGames as game (game.id)}
                    {@const gameHidden = adultBlurred(game.is_adult, game.cover)}
                    <button type="button" class="ap-game" class:active={(appearanceDraft.pinned ?? []).includes(game.id)}
                            onclick={() => togglePinned(game.id)} title={game.title}>
                      <span class="ap-game-cover" class:adult-host={gameHidden}>
                        {#if safeMediaUrl(game.cover)}<img class:adult-blur={gameHidden} src={safeMediaUrl(game.cover)} alt="" loading="lazy" />{/if}
                        {#if gameHidden}<span class="adult-badge">محتوای +۱۸</span>{/if}
                      </span>
                      <span class="ap-game-name">{game.title}</span>
                    </button>
                  {/each}
                </div>
              {:else}
                <p class="muted">هنوز بازی‌ای در کتابخانه‌ات نیست؛ اول یک بازی را با نشانک ذخیره کن.</p>
              {/if}
            </div>

            <div class="ap-actions">
              <button class="btn" type="button" onclick={saveAppearance} disabled={appearanceSaving}>
                {appearanceSaving ? 'داره ذخیره می‌کنه…' : 'ذخیرهٔ ظاهر پروفایل'}
              </button>
            </div>
          </div>
        {/if}
      </div>
    {:else}
      <div class="account-panel">
        <div class="devices simple-card">
          <h2>دستگاه‌های فعال</h2>
          <p class="muted">تا یک سال می‌مونی، مگه اینکه خودت از این‌جا خارج بشی. اگه دستگاه‌ی رو نمی‌شناسی، همین‌جا بندازش بیرون</p>
          {#if devicesError}<p class="error">{devicesError}</p>{/if}
          <ul>
            {#each devices as device (device.id)}
              <li>
                <div><strong>{device.label || 'دستگاه ناشناس'}</strong><span class="muted">{device.current ? 'همین دستگاه' : device.last_seen_label}</span></div>
                <button class="btn small" disabled={device.current} onclick={() => revokeDevice(device.id)}>خروج از این دستگاه</button>
              </li>
            {:else}
              <li class="muted empty-li"><img decoding="async" class="empty-px empty-px-sm" src="/assets/icons/pixel/user.png" alt="" aria-hidden="true" loading="lazy" /><span>دستگاهی ثبت نشده</span></li>
            {/each}
          </ul>
        </div>

        <div class="tokens simple-card">
          <h2>اتصال به لانچر و برنامه‌ها</h2>
          <p class="muted">برای ورود لانچر ریتروهاب به حسابت یک توکن بساز و در بخش حساب لانچر بچسبان. هر توکن ۱۸۰ روز اعتبار داره و هر وقت بخوای می‌تونی لغوش کنی.</p>
          {#if newToken}
            <div class="token-once">
              <p>این توکن فقط همین یک بار نمایش داده می‌شه؛ جای امن نگهش دار. اگه گم شد، لغوش کن و یکی تازه بساز.</p>
              <div class="token-box" dir="ltr">
                <code>{newToken}</code>
                <button class="btn small" type="button" onclick={copyToken}>
                  {#if copiedToken}<img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/check.png" width="14" height="14" alt="" aria-hidden="true" style="image-rendering:pixelated" /> کپی شد{:else}<img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/copy.png" width="14" height="14" alt="" aria-hidden="true" style="image-rendering:pixelated" /> کپی{/if}
                </button>
              </div>
            </div>
          {/if}
          <form class="token-form" onsubmit={(e) => { e.preventDefault(); createToken(); }}>
            <label for="token-name">اسم دستگاه</label>
            <div class="token-form-row">
              <input id="token-name" type="text" maxlength="40" placeholder="مثلاً لپ‌تاپ ویندوز" bind:value={tokenName} />
              <button class="btn" type="submit" disabled={creatingToken}>
                {creatingToken ? 'داره ساخته می‌شه…' : 'ساخت توکن تازه'}
              </button>
            </div>
          </form>
          {#if tokensError}<p class="error">{tokensError}</p>{/if}
          <ul class="token-list">
            {#each tokens as token (token.id)}
              <li>
                <div>
                  <strong>{token.name || 'دستگاه بی‌نام'}</strong>
                  <span class="token-meta">پیشوند: <code dir="ltr">{token.prefix}…</code> · ساخته‌شده: {faDate(token.created_at)} · آخرین استفاده: {token.last_used_at ? faDate(token.last_used_at) : 'هنوز استفاده نشده'}</span>
                  <span class="token-meta">
                    {#if token.status === 'active'}فعال تا {faDate(token.expires_at)}{:else if token.status === 'revoked'}لغو شده{:else}منقضی شده{/if}
                  </span>
                </div>
                {#if token.status === 'active'}
                  <button class="btn small secondary" onclick={() => revokeToken(token.id)}>لغو</button>
                {/if}
              </li>
            {:else}
              <li class="muted empty-li"><img decoding="async" class="empty-px empty-px-sm" src="/assets/icons/pixel/folder.png" alt="" aria-hidden="true" loading="lazy" /><span>هنوز توکنی ساخته نشده</span></li>
            {/each}
          </ul>
        </div>
      </div>
    {/if}
    {#if error}<div class="error">{error}</div>{/if}
  {:else}
    <div class="empty-state ic-user"><p>{error}</p><a class="btn" href="/auth">وارد شو</a></div>
  {/if}
</section>

<style>
  .account-page{display:grid;gap:var(--s4)}
  .account-head{display:flex;align-items:center;gap:var(--s4);flex-wrap:wrap}
  .avatar{width:64px;height:64px;flex:none;overflow:hidden;background:var(--surface-3);display:grid;place-items:center}
  .avatar img{width:100%;height:100%;object-fit:cover}
  .who{min-width:0;flex:1;display:grid;gap:2px}
  .who h2{font-size:var(--fs-h2)}
  .who p{margin:0}
  .account-actions{display:flex;gap:var(--s2);flex-wrap:wrap}
  .account-panel{display:grid;gap:var(--s4)}
  .profile-title{margin:0 0 var(--s2)}
  .level-line{display:flex;align-items:baseline;justify-content:space-between;gap:var(--s2);margin-bottom:var(--s2)}
  .level-bar{height:6px;background:var(--surface-3);overflow:hidden}
  .level-bar span{display:block;height:100%;background:var(--accent)}
  .level-hint,.level-empty{margin:var(--s2) 0 0;font-size:var(--fs-cap);color:var(--w-56)}
  .level-toggle{margin-top:var(--s3)}
  .xp-history ul,.devices ul,.token-list{list-style:none;margin:0;padding:0;display:grid;gap:var(--s2)}
  .xp-history li,.devices li,.token-list li{display:flex;align-items:center;justify-content:space-between;gap:var(--s3);flex-wrap:wrap;padding:var(--s3);background:var(--surface-2)}
  .xp-history li{justify-content:flex-start}
  .xp-points{color:var(--accent);font-weight:700}
  .xp-event-date,.xp-cap-hint,.token-meta{font-size:var(--fs-cap);color:var(--w-56)}
  .appearance-editor{display:grid;gap:var(--s3)}
  .ap-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:var(--s3)}
  .ap-card{display:grid;gap:var(--s2);padding:var(--s3);background:var(--surface-3)}
  .ap-avatar,.ap-banner{width:100%;height:96px;background:var(--paper);overflow:hidden;display:grid;place-items:center;color:var(--w-38)}
  .ap-avatar img,.ap-banner img{width:100%;height:100%;object-fit:cover}
  .ap-row{display:flex;gap:var(--s2);flex-wrap:wrap}
  .ap-file{position:relative;overflow:hidden}
  .ap-file input{position:absolute;inset:0;opacity:0;cursor:pointer}
  .ap-colors{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:var(--s3)}
  .ap-swatches{display:flex;flex-wrap:wrap;gap:var(--s2);align-items:center}
  .ap-swatch{width:28px;height:28px;flex:none}
  .ap-swatch.active{outline:2px solid var(--accent);outline-offset:2px}
  .ap-games{display:grid;grid-template-columns:repeat(auto-fill,minmax(96px,1fr));gap:var(--s2)}
  .ap-game{display:grid;gap:4px;text-align:start;padding:6px;background:var(--surface-3)}
  .ap-game.active{outline:2px solid var(--accent)}
  .ap-game-cover{display:block;aspect-ratio:2/3;overflow:hidden;background:var(--paper)}
  .ap-game-cover img{width:100%;height:100%;object-fit:cover}
  .ap-game-name{font-size:var(--fs-cap);color:var(--text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .token-box{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap;margin-top:var(--s2)}
  .token-box code{font-size:var(--fs-cap);word-break:break-all;color:var(--ink)}
  .token-form{display:grid;gap:var(--s2);margin:var(--s3) 0}
  .token-form-row{display:flex;gap:var(--s2);flex-wrap:wrap}
  .token-form-row input{flex:1 1 200px}
  .link{padding:var(--s2) var(--s4)}
  .achievements-block{display:grid;gap:var(--s3)}
  .ach-total{font-size:var(--fs-cap);color:var(--accent);font-weight:700}
  .ach-games{display:grid;gap:var(--s3)}
  .ach-game{display:grid;gap:var(--s2);padding:var(--s3);background:var(--surface-3)}
  .ach-game-head{display:flex;align-items:baseline;justify-content:space-between;gap:var(--s2);flex-wrap:wrap}
  .ach-game-head h3{margin:0;font-size:var(--fs-meta);color:var(--ink)}
  .ach-count{font-size:var(--fs-cap);color:var(--accent);font-weight:700}
  .ach-bar{height:5px;background:var(--surface-2);overflow:hidden}
  .ach-bar span{display:block;height:100%;background:var(--accent)}
  .ach-list{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(110px,1fr));gap:var(--s2)}
  .ach-item{display:flex;align-items:center;gap:6px;min-width:0;font-size:var(--fs-cap);color:var(--text)}
  .ach-item img{width:40px;height:40px;flex:none;object-fit:contain;background:var(--paper)}
  .ach-item.is-locked{opacity:.45}
  .ach-item.is-locked img{filter:grayscale(1)}
  .ach-icon-blank{width:40px;height:40px;flex:none;display:grid;place-items:center;background:var(--paper);color:var(--w-56);font-family:var(--face-display);font-weight:800}
  .ach-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
  @media (max-width:700px){
    .ap-grid,.ap-colors{grid-template-columns:1fr}
  }
</style>
