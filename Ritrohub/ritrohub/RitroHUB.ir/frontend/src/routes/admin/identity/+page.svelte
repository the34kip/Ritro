<script lang="ts">
  /**
   * /admin/identity — the site-content panel: brand words, the home headline, the three ad
   * slots, the donation link, the navigation JSON and the footer lines. Every save is a
   * draft; publishing is a separate press, so the live site never changes by accident.
   *
   * The palette is not editable here on purpose: the owner locked black, white and one
   * off-white. The background card (release35) is the one appearance setting the site reads:
   * a picture (upload or gallery link) or one of the code-drawn presets, at 0–60% opacity,
   * optionally pixelated, stored in content.appearance and drawn by SiteBackground in the
   * root layout. The «نویز پیکسلی» preset takes its random seed from the server per request.
   */
  import { onMount } from 'svelte';
  import Seo from '$lib/components/Seo.svelte';
  import { page } from '$app/state';
  import MediaPanel from '$lib/components/admin/MediaPanel.svelte';
  import AdminShell from '$lib/components/admin/AdminShell.svelte';
  import Switch from '$lib/components/Switch.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { api, defaultSiteContent, resolveBackground, resolveAccent, accentInk, accentIconFilter, type BackgroundPreset, type SiteContent } from '$lib/api';
  import SiteBackground from '$lib/components/SiteBackground.svelte';
  import { faDate } from '$lib/dates';
  import AdStrip from '$lib/components/AdStrip.svelte';

  let content = $state<SiteContent>(structuredClone(defaultSiteContent));
  let history = $state<any[]>([]);
  let published = $state<any>(null);
  let draftId = $state<number | null>(null);
  let note = $state('');
  let navText = $state(JSON.stringify(content.navigation, null, 2));
  let message = $state('');
  let error = $state('');
  let busy = $state(false);

  const BG_PRESETS: { id: BackgroundPreset; label: string }[] = [
    { id: 'plain', label: 'ساده' },
    { id: 'checker', label: 'شطرنجی' },
    { id: 'dots', label: 'نقطه‌چین' },
    { id: 'scanlines', label: 'خط‌اسکن' },
    { id: 'grid', label: 'شبکهٔ پیکسلی' },
    { id: 'glow', label: 'مه پیکسلی' },
    { id: 'image', label: 'تصویر' },
    { id: 'noise', label: 'نویز پیکسلی' }
  ];
  let appearance = $derived(resolveBackground(content.appearance));
  let bgSeed = $derived(Number((page.data as { bgSeed?: number } | undefined)?.bgSeed) || 1);
  // Release 80: site accent colour.
  const ACCENT_PALETTE = [
    { value: '#d64545', label: 'قرمز (پیش‌فرض)' }, { value: '#e0e0e0', label: 'سفید گرم' },
    { value: '#C9A227', label: 'طلایی' },
    { value: '#8FA3AD', label: 'فولادی' },
    { value: '#A85D5D', label: 'آجری' },
    { value: '#8E7CC3', label: 'بنفش' }
  ];
  let currentAccent = $derived(resolveAccent(content.appearance));
  let currentAccentInk = $derived(accentInk(currentAccent));
  function normalizeAppearance(raw: unknown): SiteContent['appearance'] {
    const source = raw && typeof raw === 'object' ? { ...(raw as Record<string, unknown>) } : {};
    // Release 108: the old palette-lock keys are no longer edited here; drop them so an old
    // stored draft cannot fail the server's appearance check and block the accent save.
    for (const legacy of ['background', 'surface', 'textureOpacity', 'radius']) delete source[legacy];
    const extras = source;
    const resolved = resolveBackground(extras as Parameters<typeof resolveBackground>[0]);
    return {
      ...extras,
      background_preset: resolved.preset,
      background_image: resolved.image,
      background_opacity: resolved.opacity,
      pixelated: resolved.pixelated,
      accent: resolveAccent(extras as Parameters<typeof resolveAccent>[0])
    };
  }
  function normalizeContent(raw: any): SiteContent {
    const base = raw && typeof raw === 'object' ? raw : defaultSiteContent;
    const rest = { ...base } as Record<string, unknown>;
    delete rest.hero;
    return {
      ...rest,
      appearance: normalizeAppearance(base.appearance),
      ads: normalizeAds(base.ads)
    } as SiteContent;
  }
  function updateAccent(value: string) {
    const hex = /^#[0-9a-fA-F]{6}$/.test(value) ? value.toLowerCase() : currentAccent;
    content = { ...content, appearance: { ...normalizeAppearance(content.appearance), accent: hex } };
    draftId = null;
  }
  function updateAppearance(patch: Partial<{ background_preset: BackgroundPreset; background_image: string; background_opacity: number; pixelated: boolean }>) {
    content = { ...content, appearance: { ...normalizeAppearance(content.appearance), ...patch } };
    draftId = null;
  }

  onMount(async () => {
    try {
      const result = await api<any>('/api/admin/site-content');
      history = result.history ?? [];
      published = result.published;
      if (result.draft) {
        content = result.draft.content;
        draftId = result.draft.id;
      } else if (result.published) {
        content = result.published.content;
      } else {
        content = result.default_content;
      }
      content = normalizeContent(content);
      navText = JSON.stringify(content.navigation, null, 2);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'این صفحه فقط برای مدیر کله';
    }
  });

  async function save() {
    busy = true;
    error = '';
    message = '';
    try {
      const parsedNav = JSON.parse(navText);
      if (!Array.isArray(parsedNav)) throw new Error('ساختار منو باید آرایه باشه');
      content = { ...content, navigation: parsedNav };
      const result = await api<any>('/api/admin/site-content/drafts', {
        method: 'POST',
        body: JSON.stringify({ content, note })
      });
      draftId = result.id;
      message = 'پیش‌نویس ذخیره شد';
      return true;
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'ذخیره نشد؛ یه بار دیگه بزن';
      return false;
    } finally {
      busy = false;
    }
  }

  async function publish() {
    if (!draftId && !(await save())) return;
    if (!draftId) return;
    busy = true;
    error = '';
    try {
      await api(`/api/admin/site-content/${draftId}/publish`, { method: 'POST' });
      message = 'نسخهٔ جدید منتشر شد';
      published = { content };
      history = await api<any>('/api/admin/site-content').then((result) => result.history);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'منتشر نشد؛ یه بار دیگه بزن';
    } finally {
      busy = false;
    }
  }

  async function restore(id: number) {
    busy = true;
    error = '';
    try {
      const result = await api<any>(`/api/admin/site-content/${id}/restore`, { method: 'POST' });
      content = normalizeContent(result.content);
      navText = JSON.stringify(content.navigation, null, 2);
      draftId = result.id;
      message = `نسخهٔ ${id} برگشت به پیش‌نویس؛ برای اعمالش انتشار رو بزن`;
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'برنگشت؛ یه بار دیگه بزن';
    } finally {
      busy = false;
    }
  }

  function updateBrand(key: string, value: string) {
    content = { ...content, brand: { ...content.brand, [key]: value } };
    draftId = null;
  }
  function updateHome(key: string, value: string) {
    content = { ...content, home: { ...content.home, [key]: value } };
    draftId = null;
  }
  function updateFooter(key: string, value: string) {
    content = { ...content, footer: { ...content.footer, [key]: value } };
    draftId = null;
  }
  type AdSlot = {
    image_url: string; url: string; title?: string; text?: string; order?: number;
    active: boolean; published?: boolean; weight?: number; starts_at?: string; ends_at?: string;
  };
  // Release 75: up to eight ads in one version. The strip draws three at a time and picks
  // them by weight; an ad can also have a start/end window (empty = always on).
  const MAX_ADS = 8;
  function normalizeAds(raw: unknown): AdSlot[] {
    const list = Array.isArray(raw) ? (raw as AdSlot[]) : [];
    const count = Math.max(3, Math.min(MAX_ADS, list.length || 3));
    return Array.from({ length: count }, (_, index) => {
      const weight = Number(list[index]?.weight);
      return {
        image_url: String(list[index]?.image_url ?? ''),
        url: String(list[index]?.url ?? ''),
        title: String(list[index]?.title ?? ''),
        text: String(list[index]?.text ?? ''),
        order: Number.isFinite(Number(list[index]?.order)) ? Number(list[index]?.order) : index,
        active: Boolean(list[index]?.active ?? false),
        published: Boolean(list[index]?.published ?? false),
        weight: Number.isFinite(weight) && weight > 0 ? Math.min(100, Math.round(weight)) : 10,
        starts_at: String(list[index]?.starts_at ?? ''),
        ends_at: String(list[index]?.ends_at ?? '')
      };
    });
  }
  type AdKey = 'image_url' | 'url' | 'title' | 'text' | 'order' | 'active' | 'published' | 'weight' | 'starts_at' | 'ends_at';
  function updateAd(index: number, key: AdKey, value: string | boolean | number) {
    const ads = normalizeAds(content.ads);
    const next = key === 'order' ? Math.max(0, Math.min(9, Number(value) || 0))
      : key === 'weight' ? Math.max(1, Math.min(100, Math.round(Number(value) || 10)))
      : value;
    ads[index] = { ...ads[index], [key]: next };
    content = { ...content, ads };
    draftId = null;
  }
  function addAdSlot() {
    const ads = normalizeAds(content.ads);
    if (ads.length >= MAX_ADS) return;
    ads.push({ image_url: '', url: '', title: '', text: '', order: ads.length, active: false, published: true, weight: 10, starts_at: '', ends_at: '' });
    content = { ...content, ads };
    draftId = null;
  }
  function removeAdSlot(index: number) {
    const ads = normalizeAds(content.ads);
    if (index < 3 || ads.length <= 3) return;
    ads.splice(index, 1);
    content = { ...content, ads };
    draftId = null;
  }
  function updateDonation(key: 'url' | 'label' | 'enabled', value: string | boolean) {
    content = { ...content, donation: { ...(content.donation ?? defaultSiteContent.donation!), [key]: value } };
    draftId = null;
  }
  function updateLink(key: 'telegram' | 'support' | 'contactEmail', value: string) {
    content = { ...content, links: { ...(content.links ?? defaultSiteContent.links!), [key]: value } };
    draftId = null;
  }
  // Release 48: the optional footer trust badge (نماد اعتماد), its picture and its link.
  function updateTrust(key: 'trust_badge_image' | 'trust_badge_url', value: string) {
    content = { ...content, [key]: value };
    draftId = null;
  }
  async function uploadTrustBadge(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    error = ''; message = '';
    try {
      const form = new FormData();
      form.append('file', file);
      const result = await api<any>('/api/admin/site-content/trust-badge', { method: 'POST', body: form });
      updateTrust('trust_badge_image', result.image_url);
      message = 'تصویر نماد اعتماد ذخیره شد؛ برای اعمال روی سایت «انتشار تغییرات» رو بزن';
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'تصویر نماد بارگذاری نشد؛ PNG، JPG، WebP یا SVG تا ۵۱۲ کیلوبایت';
    } finally { input.value = ''; }
  }

  async function uploadBackgroundImage(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    error = ''; message = '';
    try {
      const form = new FormData();
      form.append('file', file);
      const result = await api<any>('/api/admin/site-content/bg-image', { method: 'POST', body: form });
      updateAppearance({ background_image: result.image_url, background_preset: 'image' });
      message = 'تصویر پس‌زمینه ذخیره شد؛ برای اعمال روی سایت «انتشار تغییرات» رو بزن';
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'تصویر پس‌زمینه بارگذاری نشد؛ PNG، JPG یا WebP تا ۵ مگابایت';
    } finally { input.value = ''; }
  }

  async function uploadBrandLogo(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    error = ''; message = '';
    try {
      const form = new FormData();
      form.append('file', file);
      const result = await api<any>('/api/admin/site-content/brand-logo', { method: 'POST', body: form });
      updateBrand('logo', result.image_url);
      message = 'لوگو ذخیره شد؛ برای اعمال روی سایت «انتشار تغییرات» رو بزن';
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'لوگو بارگذاری نشد؛ PNG، JPG، WebP یا SVG تا ۵۱۲ کیلوبایت';
    } finally { input.value = ''; }
  }

  async function uploadAdImage(index: number, event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    error = ''; message = '';
    try {
      const form = new FormData();
      form.append('file', file);
      const result = await api<any>('/api/admin/site-content/ad-image', { method: 'POST', body: form });
      updateAd(index, 'image_url', result.image_url);
      message = result.frames > 1
        ? `گیف ذخیره شد و به WebP متحرک تبدیل شد (${Number(result.frames).toLocaleString('fa-IR')} فریم، ${Math.round((result.bytes ?? 0) / 1024).toLocaleString('fa-IR')} کیلوبایت).`
        : 'تصویر تبلیغ به WebP تبدیل شد و آماده‌ست';
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'تصویر بارگذاری نشد؛ یه بار دیگه بزن';
    } finally {
      input.value = '';
    }
  }
  let mediaTab = $derived(page.url.searchParams.get('tab') === 'media');
</script>

<Seo
  title="انتشار هویت سایت | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست‌وجو نمی‌آید."
  path="/admin/identity"
  robots={ROBOTS_PRIVATE}
/>

<AdminShell section="identity" title="سایت و تبلیغات"
  description="متن‌ها و تنظیمات این بخش نسخه‌به‌نسخه ذخیره می‌شن. ذخیرهٔ پیش‌نویس سایت زنده رو تغییر نمی‌ده؛ با انتشار، نسخهٔ انتخاب‌شده عمومیه می‌شه.">
  <nav class="admin-tabs" aria-label="بخش‌های سایت">
    <a class="chip" class:active={!mediaTab} href="/admin/identity">سایت و تبلیغات</a>
    <a class="chip" class:active={mediaTab} href="/admin/identity?tab=media">گالری تصاویر</a>
  </nav>
{#if mediaTab}
    <MediaPanel />
  {:else}

  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if message}<p class="success" role="status">{message}</p>{/if}

  <div class="split">
    <div class="simple-card">
      <h2>لوگو و نام سایت</h2>
      <p class="muted small">اسم سایت و لوگوی بالای صفحه؛ خالی بمونه همون قبلی می‌مونه. لوگو PNG یا SVG تا ۵۱۲ کیلوبایت.</p>
      <div class="field"><label for="brand-name">نام سایت</label><input id="brand-name" value={content.brand.name} maxlength="80" placeholder="Ritrohub" oninput={(event) => updateBrand('name', event.currentTarget.value)} /></div>
      <div class="field">
        <label for="brand-logo-upload">بارگذاری لوگو (PNG / SVG)</label>
        <input id="brand-logo-upload" type="file" accept="image/png,image/svg+xml,.png,.svg" onchange={uploadBrandLogo} />
        <input id="brand-logo" dir="ltr" value={content.brand.logo} maxlength="500" placeholder="/data/uploads/brand/… یا https://…" oninput={(event) => updateBrand('logo', event.currentTarget.value)} aria-label="آدرس لوگو" />
        {#if content.brand.logo}
          <div class="brand-preview"><img decoding="async" src={content.brand.logo} alt="پیش‌نمایش لوگو" loading="lazy" /></div>
        {:else}
          <p class="muted small">لوگویی انتخاب نشده؛ همان نشان فعلی نشان داده می‌شه.</p>
        {/if}
      </div>
      <div class="field"><label for="brand-tagline">شعار</label><input id="brand-tagline" value={content.brand.tagline} oninput={(event) => updateBrand('tagline', event.currentTarget.value)} /></div>
      <div class="field"><label for="brand-description">توضیح برند</label><textarea id="brand-description" rows="3" value={content.brand.description} oninput={(event) => updateBrand('description', event.currentTarget.value)}></textarea></div>
    </div>

    <div class="simple-card">
      <h2>محتوای صفحهٔ اصلی</h2>
      <div class="field"><label for="home-eyebrow">خط بالای تیتر</label><input id="home-eyebrow" dir="ltr" value={content.home.eyebrow} oninput={(event) => updateHome('eyebrow', event.currentTarget.value)} /></div>
      <div class="field"><label for="home-title">تیتر اصلی</label><textarea id="home-title" rows="3" value={content.home.title} oninput={(event) => updateHome('title', event.currentTarget.value)}></textarea></div>
      <div class="field"><label for="home-description">توضیح</label><textarea id="home-description" rows="4" value={content.home.description} oninput={(event) => updateHome('description', event.currentTarget.value)}></textarea></div>
      <div class="field"><label for="home-primary">متن دکمهٔ اصلی</label><input id="home-primary" value={content.home.primaryCta} oninput={(event) => updateHome('primaryCta', event.currentTarget.value)} /></div>
      <div class="field"><label for="home-secondary">متن دکمهٔ دوم</label><input id="home-secondary" value={content.home.secondaryCta} oninput={(event) => updateHome('secondaryCta', event.currentTarget.value)} /></div>
    </div>
  </div>

  <div class="simple-card bg-card">
    <h2>پس‌زمینهٔ سایت</h2>
    <p class="muted small">یکی از مدل‌های زیر رو انتخاب کن یا تصویر خودت رو بذار. همین پس‌زمینه به‌صورت لایهٔ ثابت پشت محتوای همهٔ صفحه‌های سایت می‌شینه و بیننده فقط مدل انتخاب‌شده رو می‌بینه.</p>
    <div class="bg-presets" role="radiogroup" aria-label="مدل پس‌زمینهٔ سایت">
      {#each BG_PRESETS as preset (preset.id)}
        <label class="bg-preset" class:is-active={appearance.preset === preset.id}>
          <input type="radio" name="bg-preset" value={preset.id}
            checked={appearance.preset === preset.id}
            onchange={() => updateAppearance({ background_preset: preset.id })} />
          <span class="bg-swatch" aria-hidden="true">
            <SiteBackground preset={preset.id} image={appearance.image} opacity={appearance.opacity}
              pixelated={appearance.pixelated} seed={bgSeed} />
          </span>
          <span class="bg-preset-label">{preset.label}</span>
        </label>
      {/each}
    </div>

    {#if appearance.preset === 'image'}
      <div class="field">
        <label for="bg-image-upload">بارگذاری تصویر پس‌زمینه (PNG / JPG / WebP تا ۵ مگابایت)</label>
        <input id="bg-image-upload" type="file" accept="image/png,image/jpeg,image/webp,.png,.jpg,.jpeg,.webp" onchange={uploadBackgroundImage} />
        <input id="bg-image-url" dir="ltr" value={appearance.image} maxlength="2048"
          placeholder="/data/uploads/gallery/… یا https://…"
          oninput={(event) => updateAppearance({ background_image: event.currentTarget.value })}
          aria-label="آدرس تصویر پس‌زمینه" />
        <p class="muted small">لینک هر تصویر رو می‌شه از <a href="/admin/identity?tab=media">گالری تصاویر</a> کپی کرد و همین‌جا چسبوند. خالی بمونه، تصویر پیش‌فرض پیکسلی سایت (bg-pixel-124) با همین شدت و حالت پیکسلی نمایش داده می‌شه.</p>
      </div>
    {/if}

    <div class="field">
      <label for="bg-opacity">شدت پس‌زمینه (۰ تا ۶۰٪)</label>
      <div class="bg-slider-row">
        <input id="bg-opacity" type="range" min="0" max="60" step="1" value={appearance.opacity}
          oninput={(event) => updateAppearance({ background_opacity: Math.max(0, Math.min(60, Number(event.currentTarget.value) || 0)) })} />
        <span class="num bg-opacity-value">{appearance.opacity.toLocaleString('fa-IR')}٪</span>
      </div>
      <p class="muted small">صفر یعنی پس‌زمینهٔ سیاه ساده.</p>
    </div>

    <label class="check bg-check">
      <input type="checkbox" checked={appearance.pixelated}
        onchange={(event) => updateAppearance({ pixelated: event.currentTarget.checked })} />
      پس‌زمینهٔ پیکسلی (بدون نرم‌کردن)
    </label>

    <div class="bg-live">
      <h3>پیش‌نمایش پس‌زمینه</h3>
      <div class="bg-live-box">
        <SiteBackground preset={appearance.preset} image={appearance.image} opacity={appearance.opacity}
          pixelated={appearance.pixelated} seed={bgSeed} />
        <div class="bg-live-content">
          <span class="eyebrow">پیش‌نمایش</span>
          <p class="bg-live-title">محتوای سایت روی همین پس‌زمینه</p>
          <span class="btn">دکمهٔ نمونه</span>
        </div>
      </div>
      <p class="muted small">کارت‌ها و محتوای سایت همون‌طور که هستن بالای این لایه می‌مونن.</p>
    </div>
  </div>

  <div class="simple-card accent-card">
    <h2>رنگ اکسنت سایت</h2>
    <p class="muted small">این رنگ از طریق متغیر --accent روی همهٔ سایت اعمال می‌شه: لینک‌ها، hover و فوکوس، دکمه‌ها و نشانه‌ها. پیش‌فرض قرمز (#d64545) است و هر رنگی که ذخیره کنی همان روی سایت می‌نشیند؛ رنگ متن و آیکون روی دکمه‌های رنگی هم بر اساس روشنایی همان رنگ انتخاب می‌شه (روشن ← مشکی، تیره ← سفید).</p>
    <div class="accent-row">
      <div class="accent-swatches" role="radiogroup" aria-label="رنگ اکسنت سایت">
        {#each ACCENT_PALETTE as item (item.value)}
          <button type="button" class="accent-swatch" class:is-active={currentAccent.toLowerCase() === item.value.toLowerCase()}
            style={`background:${item.value}`} title={item.label} aria-label={item.label}
            onclick={() => updateAccent(item.value)}></button>
        {/each}
      </div>
      <div class="field accent-custom">
        <label for="accent-hex">کد رنگ دلخواه (HEX)</label>
        <div class="accent-hex-row">
          <input id="accent-color" type="color" value={currentAccent} oninput={(event) => updateAccent(event.currentTarget.value)} aria-label="انتخابگر رنگ اکسنت سایت" />
          <input id="accent-hex" dir="ltr" value={currentAccent} maxlength="7" placeholder="#ffffff"
            oninput={(event) => { const value = event.currentTarget.value.trim(); if (/^#[0-9a-fA-F]{6}$/.test(value)) updateAccent(value); }} />
        </div>
      </div>
    </div>
    <div class="accent-preview" style={`--accent:${currentAccent};--accent-ink:${currentAccentInk};--accent-icon-filter:${accentIconFilter(currentAccentInk)}`}>
      <span class="eyebrow">پیش‌نمایش زنده</span>
      <p class="accent-preview-title">عنوان نمونه روی پس‌زمینهٔ مشکی</p>
      <p class="muted small">متن نمونه با <a href="#accent-hex" onclick={(event) => event.preventDefault()}>لینک اکسنت</a></p>
      <span class="btn accent-btn">دکمهٔ نمونه</span>
    </div>
  </div>

  <div class="simple-card">
    <h2>نوار تبلیغاتی</h2>
    <p class="muted">جایگاه‌های بالای صفحه (همان Ritro Bar در خانه)؛ هر جایگاه عنوان، یک خط متن، لینک، تصویر اختیاری، ترتیب نمایش، وزن نمایش، بازهٔ زمانی اختیاری و کلید فعال/منتشر دارد. روی سایت هر بار سه تبلیغ بر اساس وزن انتخاب و هر ۲۰ ثانیه عوض می‌شن؛ جایگاه خالی یا خارج از بازه دیده نمی‌شه و وقتی هیچ تبلیغی فعال نباشه نوار اصلا کشیده نمی‌شه.</p>
    <p class="muted small">لینک‌ها باید http یا https باشند. تصویر: png، jpg یا webp تا ۴ مگابایت، یا گیف تا ۶ مگابایت (گیف به WebP متحرک تبدیل می‌شه). تصویر لینکی https هم موقع ذخیره روی سرور کپی و WebP می‌شه.</p>
    {#each content.ads ?? [] as ad, index (index)}
      <div class="ad-editor">
        <div class="ad-editor-head">
          <strong>جایگاه {index + 1}</strong>
          <span class="row-sub">ترتیب: {ad?.order ?? index} · وزن: {ad?.weight ?? 10}</span>
          {#if index >= 3}
            <button class="link-btn" type="button" onclick={() => removeAdSlot(index)}>حذف این جایگاه</button>
          {/if}
        </div>
        <div class="split">
          <div class="field">
            <label for={`ad-title-${index}`}>عنوان</label>
            <input id={`ad-title-${index}`} value={ad?.title ?? ''} maxlength="80" oninput={(event) => updateAd(index, 'title', event.currentTarget.value)} placeholder="مثلاً جشنوارهٔ تخفیف" />
          </div>
          <div class="field">
            <label for={`ad-text-${index}`}>متن کوتاه</label>
            <input id={`ad-text-${index}`} value={ad?.text ?? ''} maxlength="160" oninput={(event) => updateAd(index, 'text', event.currentTarget.value)} placeholder="یک خط توضیح" />
          </div>
        </div>
        <div class="split">
          <div class="field">
            <label for={`ad-url-${index}`}>لینک مقصد (http/https)</label>
            <input id={`ad-url-${index}`} dir="ltr" type="url" value={ad?.url ?? ''} oninput={(event) => updateAd(index, 'url', event.currentTarget.value)} placeholder="https://…" />
          </div>
          <div class="split ad-numbers">
            <div class="field">
              <label for={`ad-order-${index}`}>ترتیب نمایش</label>
              <input id={`ad-order-${index}`} type="number" min="0" max="9" value={ad?.order ?? index} oninput={(event) => updateAd(index, 'order', event.currentTarget.value)} />
            </div>
            <div class="field">
              <label for={`ad-weight-${index}`}>وزن نمایش (۱ تا ۱۰۰)</label>
              <input id={`ad-weight-${index}`} type="number" min="1" max="100" value={ad?.weight ?? 10} oninput={(event) => updateAd(index, 'weight', event.currentTarget.value)} />
            </div>
          </div>
        </div>
        <div class="split">
          <div class="field">
            <label for={`ad-start-${index}`}>شروع نمایش (اختیاری)</label>
            <input id={`ad-start-${index}`} type="date" dir="ltr" value={ad?.starts_at ?? ''} oninput={(event) => updateAd(index, 'starts_at', event.currentTarget.value)} />
          </div>
          <div class="field">
            <label for={`ad-end-${index}`}>پایان نمایش (اختیاری)</label>
            <input id={`ad-end-${index}`} type="date" dir="ltr" value={ad?.ends_at ?? ''} oninput={(event) => updateAd(index, 'ends_at', event.currentTarget.value)} />
          </div>
        </div>
        <div class="field">
          <label for={`ad-image-${index}`}>تصویر (اختیاری)</label>
          <input id={`ad-image-${index}`} type="file" accept="image/gif,image/webp,image/png,image/jpeg" onchange={(event) => uploadAdImage(index, event)} />
          <input dir="ltr" value={ad?.image_url ?? ''} maxlength="2048" oninput={(event) => updateAd(index, 'image_url', event.currentTarget.value)} placeholder="/data/ads/banner.webp یا https://…" aria-label={`آدرس تصویر تبلیغ ${index + 1}`} />
          {#if ad?.image_url}
            <div class="ad-preview"><img src={ad.image_url} alt={`پیش‌نمایش تبلیغ ${index + 1}`} loading="lazy" decoding="async" /></div>
          {/if}
        </div>
        <div class="ad-toggles">
          <div class="check">
            <Switch checked={ad?.active ?? false} label="فعال (نشون بده)" onchange={(value) => updateAd(index, 'active', value)} />
          </div>
          <div class="check">
            <Switch checked={ad?.published ?? false} label="منتشر کن" onchange={(value) => updateAd(index, 'published', value)} />
          </div>
        </div>
      </div>
    {/each}
    <div class="ad-actions">
      <button class="btn secondary small" type="button" onclick={addAdSlot} disabled={(content.ads ?? []).length >= MAX_ADS}>افزودن جایگاه تبلیغ</button>
      <span class="row-sub">{(content.ads ?? []).length} از {MAX_ADS} جایگاه</span>
    </div>
    <div class="ad-live">
      <h3>پیش‌نمایش زندهٔ نوار</h3>
      {#if (content.ads ?? []).some((ad: any) => ad?.active && ad?.published !== false && (ad?.image_url || ad?.title || ad?.text))}
        <AdStrip ads={content.ads ?? []} />
      {:else}
        <p class="muted small">هنوز جایگاه فعال و منتشرشده‌ای با تصویر یا متن نیست؛ روی سایت نوار نمایش داده نمی‌شه.</p>
      {/if}
    </div>
    <div class="field">
      <label for="donation-url">لینک حمایت (HTTPS)</label>
      <input id="donation-url" dir="ltr" type="url" value={content.donation?.url ?? ''} oninput={(event) => updateDonation('url', event.currentTarget.value)} placeholder="https://donito.me/ritro" />
    </div>
    <div class="check">
      <Switch checked={content.donation?.enabled ?? false} label="لینک حمایت از Ritrohub نشون داده بشه"
              onchange={(value) => updateDonation('enabled', value)} />
    </div>
  </div>

  <div class="simple-card">
    <h2>کانال، ارتباط و حذف محتوا</h2>
    <p class="muted">همین سه مقدار روی صفحهٔ «دربارهٔ ریتروهاب» نشون داده می‌شن. هر فیلدی که خالی باشه،
      بلوکش روی سایت می‌ره کنار؛ هیچ آدرس یا هندل جای‌گزینی از خودمون نمی‌سازیم.</p>
    <div class="field">
      <label for="links-telegram">کانال تلگرام (HTTPS)</label>
      <input id="links-telegram" dir="ltr" type="url" value={content.links?.telegram ?? ''} oninput={(event) => updateLink('telegram', event.currentTarget.value)} placeholder="https://t.me/ritro_peak" />
      <p class="muted small">{content.links?.telegram?.trim() ? 'هندل کانال زیر لینک نوشته می‌شه' : 'خالی بمونه، بلوک کانال روی صفحهٔ درباره نمی‌آد'}</p>
    </div>
    <div class="field">
      <label for="links-support">لینک پشتیبانی (اختیاری، HTTPS)</label>
      <input id="links-support" dir="ltr" type="url" value={content.links?.support ?? ''} oninput={(event) => updateLink('support', event.currentTarget.value)} placeholder="https://…" />
    </div>
    <div class="field">
      <label for="links-email">ایمیل تماس و حذف محتوا (اختیاری)</label>
      <input id="links-email" dir="ltr" type="email" value={content.links?.contactEmail ?? ''} oninput={(event) => updateLink('contactEmail', event.currentTarget.value)} placeholder="you@example.com" />
      <p class="muted small">{content.links?.contactEmail?.trim() ? 'درخواست حذف محتوا هم به همین آدرس می‌ره' : 'تا وقتی ایمیل خالی باشه، درخواست حذف فقط از راه کانال تلگرام گرفته می‌شه و صفحه همین رو می‌گه'}</p>
    </div>
  </div>

  <div class="simple-card">
    <h2>نماد اعتماد (اختیاری)</h2>
    <p class="muted">اگه نماد اعتماد داری، تصویرش رو بذار و لینکش رو بنویس؛ پایین فوتر، کنار برند سایت نشون داده می‌شه. هر دو خالی بمونن، این جایگاه روی سایت دیده نمی‌شه.</p>
    <div class="field">
      <label for="trust-badge-upload">بارگذاری تصویر نماد (PNG / SVG تا ۵۱۲ کیلوبایت)</label>
      <input id="trust-badge-upload" type="file" accept="image/png,image/svg+xml,.png,.svg" onchange={uploadTrustBadge} />
      <input id="trust-badge-image" dir="ltr" value={content.trust_badge_image ?? ''} maxlength="500" placeholder="/data/uploads/brand/… یا https://…" oninput={(event) => updateTrust('trust_badge_image', event.currentTarget.value)} aria-label="آدرس تصویر نماد اعتماد" />
      <p class="muted small">همون مسیر بارگذاری لوگو؛ تصویر تو /data/uploads/brand/ ذخیره می‌شه و از گالری هم می‌تونی لینک بذاری.</p>
    </div>
    <div class="field">
      <label for="trust-badge-url">لینک نماد (HTTPS)</label>
      <input id="trust-badge-url" dir="ltr" type="url" value={content.trust_badge_url ?? ''} maxlength="500" placeholder="https://…" oninput={(event) => updateTrust('trust_badge_url', event.currentTarget.value)} />
      <p class="muted small">کلیک روی نماد تو فوتر همین آدرس رو باز می‌کنه؛ خالی بمونه، نماد بدون لینک نمایش داده می‌شه.</p>
    </div>
    {#if content.trust_badge_image}
      <div class="brand-preview trust-preview"><img decoding="async" src={content.trust_badge_image} alt="پیش‌نمایش نماد اعتماد" loading="lazy" /></div>
    {:else}
      <p class="muted small">نمادی انتخاب نشده؛ جایگاه نماد اعتماد تو فوتر مخفی می‌مونه.</p>
    {/if}
  </div>

  <div class="simple-card">
    <h2>منوی سایت و فوتر</h2>
    <div class="field">
      <label for="nav-json">لینک‌ها و عنوان‌های منو (JSON)</label>
      <textarea id="nav-json" class="code-area" rows="8" value={navText} oninput={(event) => { navText = event.currentTarget.value; draftId = null; }}></textarea>
    </div>
    <div class="field"><label for="footer-description">توضیح پایین سایت</label><input id="footer-description" value={content.footer.description} oninput={(event) => updateFooter('description', event.currentTarget.value)} /></div>
    <div class="field"><label for="footer-motto">متن پایانی</label><input id="footer-motto" value={content.footer.motto} oninput={(event) => updateFooter('motto', event.currentTarget.value)} /></div>
  </div>

  <div class="simple-card">
    <h2>پیش‌نمایش</h2>
    <span class="eyebrow">{content.home.eyebrow}</span>
    <p class="display preview-title">{content.home.title}</p>
    <p class="muted">{content.home.description}</p>
    <span class="btn">{content.home.primaryCta}</span>
  </div>

  <div class="simple-card">
    <div class="field"><label for="change-note">یادداشت تغییر</label><input id="change-note" bind:value={note} placeholder="مثلاً تازه کردن شعار برند" /></div>
    <div class="save-bar">
      <span class="hint">ذخیرهٔ پیش‌نویس سایت زنده رو تغییر نمی‌ده؛ انتشار نسخهٔ انتخاب‌شده رو عمومی می‌کنه.</span>
      <div class="save-actions">
        <button class="btn secondary" type="button" onclick={save} disabled={busy}>ذخیرهٔ پیش‌نویس</button>
        <button class="btn" type="button" onclick={publish} disabled={busy}>انتشار تغییرات</button>
      </div>
    </div>
  </div>

  <h2 class="history-title">تاریخچه و برگرداندن</h2>
  {#if history.length}
    <div class="table-wrap">
      <table>
        <thead><tr><th>نسخه</th><th>وضعیت</th><th>کی ساخته شد</th><th>کاری که می‌شه کرد</th></tr></thead>
        <tbody>
          {#each history as row (row.id)}
            <tr>
              <td class="num" data-label="نسخه">#{row.id}</td>
              <td data-label="وضعیت">{row.status === 'draft' ? 'پیش‌نویس' : 'منتشرشده'}</td>
              <td data-label="کی ساخته شد">{faDate(row.created_at)}</td>
              <td data-label="کاری که می‌شه کرد">
                {#if row.status !== 'draft'}
                  <button class="text-action" type="button" onclick={() => restore(row.id)}>برگردون به پیش‌نویس</button>
                {:else}
                  —
                {/if}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {:else}
    <p class="muted">هنوز نسخه‌ای ثبت نشده</p>
  {/if}

  {/if}
</AdminShell>

<style>
.identity-page{max-width:1100px}
.identity-page h1{font-family:var(--face-display);font-size:var(--fs-h1);margin:var(--s2) 0}
.intro{font-size:var(--fs-meta);line-height:var(--lh-body);max-width:76ch;margin:0 0 var(--s4)}
.simple-card{margin-top:var(--s4)}
.ad-slot{grid-template-columns:1.6fr 1.4fr auto auto;align-items:end;border-top:0;padding-top:var(--s3);margin-top:var(--s3)}
.ad-preview{margin-top:6px;border:0;border-radius:0;overflow:hidden;aspect-ratio:7/1;background:var(--paper);max-width:min(320px,100%)}
.brand-preview{margin-top:8px;width:96px;height:96px;border:0;border-radius:0;background:var(--paper);display:grid;place-items:center;overflow:hidden}
.brand-preview.trust-preview{width:auto;height:auto;min-width:96px;min-height:96px;max-width:220px;padding:8px}
.brand-preview img{max-width:100%;max-height:100%;object-fit:contain;display:block}
.ad-editor{border:0;border-radius:0;padding:var(--s3);margin-top:var(--s3);display:grid;gap:var(--s2)}
.ad-editor-head{display:flex;align-items:center;justify-content:space-between;gap:var(--s2)}
.ad-toggles{display:flex;gap:var(--s3);flex-wrap:wrap}
.ad-live{margin-top:var(--s4);padding-top:var(--s3);border-top:0}
.ad-actions{display:flex;align-items:center;gap:var(--s3);flex-wrap:wrap;margin-top:var(--s3)}
.ad-numbers{grid-template-columns:1fr 1fr}
.ad-live h3{margin:0 0 var(--s2);font-family:var(--face-display);font-size:var(--fs-meta)}
.ad-preview img{display:block;width:100%;height:100%;object-fit:cover}
.small{font-size:var(--fs-cap)}
.ad-slot .field{margin:0}
.check{display:inline-flex;align-items:center;gap:6px;font-size:var(--fs-cap);color:var(--w-72);min-height:var(--tap)}
.check input{width:16px;height:16px;min-height:0;accent-color:var(--accent,var(--ink))}
.preview-title{white-space:pre-line;margin:var(--s2) 0}
.history-title{font-family:var(--face-display);font-size:var(--fs-h2);margin:var(--s5) 0 var(--s3)}
@media(max-width:820px){.ad-slot{grid-template-columns:1fr}}
.bg-presets{display:grid;grid-template-columns:repeat(auto-fill,minmax(122px,1fr));gap:var(--s3);margin:var(--s3) 0 var(--s4)}
.bg-preset{position:relative;display:flex;flex-direction:column;gap:6px;border:0;padding:8px;cursor:pointer}
.bg-preset.is-active{background:var(--surface-3)}
.bg-preset input{position:absolute;top:8px;inset-inline-end:8px;width:14px;height:14px;min-height:0;accent-color:var(--accent,var(--ink));margin:0}
.bg-swatch{position:relative;display:block;aspect-ratio:16/9;width:100%;border:0;background:var(--paper);overflow:hidden}
.bg-preset-label{font-size:var(--fs-cap);color:var(--w-72);line-height:1.5}
.bg-preset.is-active .bg-preset-label{color:var(--ink);font-weight:700}
.bg-check{margin-top:var(--s2)}
.bg-card .muted a{color:var(--ink);border-bottom:0}
.bg-slider-row{display:flex;align-items:center;gap:var(--s3)}
.bg-slider-row input[type=range]{flex:1;min-width:0;min-height:0;padding:0;border:0;background:transparent;accent-color:var(--accent,var(--ink))}
.bg-opacity-value{font-size:var(--fs-meta);min-width:44px;text-align:end}
.bg-live{margin-top:var(--s4);padding-top:var(--s3);border-top:0}
.bg-live h3{margin:0 0 var(--s2);font-family:var(--face-display);font-size:var(--fs-meta)}
.bg-live-box{position:relative;height:190px;overflow:hidden;border:0;background:var(--surface-2)}
.bg-live-content{position:relative;z-index:1;height:100%;display:flex;flex-direction:column;align-items:flex-start;justify-content:center;gap:var(--s2);padding:var(--s4)}
.bg-live-title{margin:0;font-family:var(--face-display);font-weight:800;font-size:var(--fs-h2);color:var(--ink)}

/* Release 80: accent picker. */
.accent-row{display:grid;grid-template-columns:1fr auto;gap:var(--s4);align-items:end;margin-top:var(--s3)}
.accent-swatches{display:flex;flex-wrap:wrap;gap:8px}
.accent-swatch{width:38px;height:38px;border:0;border-radius:0;padding:0;cursor:pointer}
.accent-custom{min-width:min(260px,100%)}
.accent-hex-row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.accent-hex-row input[type=color]{width:46px;height:40px;min-height:40px;padding:2px;border:0;border-radius:0;background:var(--paper);cursor:pointer}
.accent-hex-row input:not([type=color]){flex:1;min-width:120px;border-radius:0}
.accent-preview{margin-top:var(--s4);padding:var(--s4);background:var(--paper);border:0;border-radius:0;display:grid;gap:8px;justify-items:start}
.accent-preview .eyebrow{color:var(--accent)}
.accent-preview-title{margin:0;font-family:var(--face-display);font-size:var(--fs-h2);color:var(--ink)}
.accent-preview a{color:var(--accent)}
.accent-preview .accent-btn{background:var(--accent);color:var(--accent-ink,var(--paper));border-radius:0}
.accent-preview .accent-btn:hover{filter:brightness(1.12)}
</style>
