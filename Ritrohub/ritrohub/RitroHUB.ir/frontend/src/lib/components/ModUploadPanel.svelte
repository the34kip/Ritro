<script lang="ts">
  /**
   * /submit — GameBanana-style mod upload panel.
   *
   * Signed-in members of an approved upload group (or staff) fill one page: game picker,
   * mod name, category tags, cover (600x900, 2:3) and wide images (banner 1280x720 and
   * gallery screenshots), links/files, size and description. Images are checked and
   * center-cropped in the browser before upload, then stored through the existing image
   * endpoint; the mod is published through POST /api/downloads/publish with kind=mod and
   * the same fields the launcher reads (game, parts/links, size, cover, gallery).
   */
  import { onMount } from 'svelte';
  import { api, ApiError } from '$lib/api';

  type Part = { label: string; size: string; url: string };
  type GameHit = { id: number; title: string; slug?: string; cover: string };
  type Shot = { url: string; name: string };

  const COVER_W = 600;
  const COVER_H = 900;
  const WIDE_W = 1280;
  const WIDE_H = 720;
  const MAX_SHOTS = 5;
  const MAX_TAGS = 8;
  const MAX_IMAGE_BYTES = 1024 * 1024;
  const MAX_IMAGE_PIXELS = 40_000_000;
  const BANNED_EXTS = ['.exe', '.scr', '.bat', '.cmd', '.msi', '.com', '.pif', '.jar'];

  let loading = $state(true);
  let user = $state<any>(null);
  let gate = $state<any>(null);
  let gateError = $state('');
  let gateBusy = $state(false);
  let groupName = $state('');
  let groupDesc = $state('');
  let groupLink = $state('');

  let title = $state('');
  let version = $state('');
  let gameId = $state<number | null>(null);
  let gameTitle = $state('');
  let gameCover = $state('');
  let gameQuery = $state('');
  let gameHits = $state<GameHit[]>([]);
  let gameBusy = $state(false);
  let gameNote = $state('');
  let gameTimer: ReturnType<typeof setTimeout> | null = null;

  let tags = $state<string[]>([]);
  let tagInput = $state('');
  let tagHits = $state<{ name: string; count?: number }[]>([]);
  let tagNote = $state('');
  let tagTimer: ReturnType<typeof setTimeout> | null = null;

  let coverUrl = $state('');
  let coverName = $state('');
  let bannerUrl = $state('');
  let bannerName = $state('');
  let shots = $state<Shot[]>([]);
  let imgBusy = $state('');
  let imgError = $state('');
  let imgNotice = $state('');

  let parts = $state<Part[]>([{ label: 'پارت ۱', size: '', url: '' }]);
  let sizeLabel = $state('');
  let body = $state('');
  let summary = $state('');
  let sourceName = $state('');
  let sourceUrl = $state('');
  let aiDeclared = $state(false);

  let busy = $state(false);
  let error = $state('');
  let fieldErrors = $state<Record<string, string>>({});
  let attempted = $state(false);
  let sent = $state<{ message: string; url: string } | null>(null);

  const SERVER_FIELD_MAP: Record<string, string> = {
    title: 'title', body: 'body', description: 'body', game_listing_id: 'game',
    images: 'cover', download_parts: 'parts', tags: 'tags', source_site_name: 'sourceName',
    source_site_url: 'sourceUrl', file_size_label: 'size', version: 'version'
  };

  onMount(async () => {
    try {
      const session = await api<{ user: any }>('/api/auth/me');
      user = session.user ?? null;
    } catch {
      user = null;
    }
    if (user) await loadGate();
    loading = false;
  });

  async function loadGate() {
    try {
      gate = await api<any>('/api/upload-groups/me');
      gateError = '';
    } catch (cause) {
      gate = null;
      gateError = cause instanceof Error ? cause.message : 'وضعیت حسابت نیامد؛ یک بار دیگر امتحان کن';
    }
  }

  async function submitGroup(event: SubmitEvent) {
    event.preventDefault();
    if (gateBusy || groupName.trim().length < 3) return;
    gateBusy = true;
    gateError = '';
    try {
      const result = await api<{ message?: string; me?: any }>('/api/upload-groups', {
        method: 'POST',
        body: JSON.stringify({ name: groupName.trim(), description: groupDesc.trim(), link: groupLink.trim() })
      });
      groupName = '';
      groupDesc = '';
      groupLink = '';
      if (result.me) gate = result.me; else await loadGate();
    } catch (cause) {
      gateError = cause instanceof Error ? cause.message : 'ثبت گروه انجام نشد؛ یک بار دیگر بزن';
    } finally {
      gateBusy = false;
    }
  }

  function onGameInput(event: Event) {
    gameQuery = (event.currentTarget as HTMLInputElement).value;
    if (gameTimer) clearTimeout(gameTimer);
    gameTimer = setTimeout(() => searchGames(gameQuery), 220);
  }

  async function searchGames(text: string) {
    gameBusy = true;
    gameNote = '';
    try {
      const result = await api<{ items: any[] }>(`/api/downloads?kind=game&limit=18&q=${encodeURIComponent(text.trim())}`);
      gameHits = (result.items ?? []).map((row) => ({
        id: Number(row.id),
        title: String(row.title ?? ''),
        slug: row.slug,
        cover: String(row.cover || (Array.isArray(row.images) ? row.images[0] : '') || '')
      }));
      if (!gameHits.length) gameNote = 'بازی‌ای با این اسم پیدا نشد';
    } catch (cause) {
      gameHits = [];
      gameNote = cause instanceof Error ? cause.message : 'فهرست بازی‌ها نیامد';
    } finally {
      gameBusy = false;
    }
  }

  function pickGame(hit: GameHit) {
    gameId = hit.id;
    gameTitle = hit.title;
    gameCover = hit.cover;
    gameQuery = '';
    gameHits = [];
    gameNote = '';
  }

  function clearGame() {
    gameId = null;
    gameTitle = '';
    gameCover = '';
    gameHits = [];
    gameNote = '';
  }

  function onTagInput(event: Event) {
    const raw = (event.currentTarget as HTMLInputElement).value;
    tagInput = raw;
    if (tagTimer) clearTimeout(tagTimer);
    const needle = raw.trim();
    if (!needle) {
      tagHits = [];
      tagNote = '';
      return;
    }
    tagTimer = setTimeout(async () => {
      try {
        const params = new URLSearchParams({ q: needle, limit: '8' });
        const payload = await api<{ items: { name: string; count?: number }[] }>(`/api/tags?${params.toString()}`);
        tagHits = (payload.items ?? []).filter((item) => !tags.some((t) => t.toLowerCase() === item.name.toLowerCase()));
        tagNote = tagHits.length ? '' : 'برچسب تازه‌ست؛ با Enter اضافه‌اش کن';
      } catch {
        tagHits = [];
        tagNote = '';
      }
    }, 220);
  }

  function addTag(raw: string) {
    const name = raw.trim().replace(/^#/, '').slice(0, 30);
    if (!name) return;
    if (tags.length >= MAX_TAGS) return;
    if (tags.some((t) => t.toLowerCase() === name.toLowerCase())) return;
    tags = [...tags, name];
    tagInput = '';
    tagHits = [];
    tagNote = '';
  }

  function onTagKey(event: KeyboardEvent) {
    if (event.key === 'Enter' || event.key === ',' || event.key === '،') {
      event.preventDefault();
      addTag(tagInput);
    } else if (event.key === 'Backspace' && !tagInput && tags.length) {
      tags = tags.slice(0, -1);
    }
  }

  function removeTag(index: number) {
    tags = tags.filter((_, i) => i !== index);
  }

  function aspectError(w: number, h: number, tw: number, th: number, label: string, guide: string): string {
    if (w * h > MAX_IMAGE_PIXELS) return 'ابعاد این عکس خیلی بزرگ است؛ یک عکس معمولی بفرست';
    if (Math.min(w, h) < Math.min(tw, th) * 0.45) {
      return `این عکس خیلی کوچک است (${w}×${h}). برای ${label} یک عکس ${guide} بفرست.`;
    }
    const diff = Math.abs((w / h) / (tw / th) - 1);
    if (diff > 0.12) {
      return `نسبت این عکس با ${label} نمی‌خواند: عکس ${w}×${h} است ولی ${label} باید ${guide} باشد. عکسی با همان نسبت بفرست تا وسطش بریده شود.`;
    }
    return '';
  }

  async function loadBitmap(file: File): Promise<ImageBitmap> {
    try {
      return await createImageBitmap(file);
    } catch {
      throw new Error('این فایل عکس خوانده نشد؛ یک عکس JPG یا PNG بفرست');
    }
  }

  async function prepareAndUpload(file: File, tw: number, th: number, label: string, guide: string, kind: 'cover' | 'gallery'): Promise<string> {
    if (!file.type.startsWith('image/')) throw new Error('فایل انتخابی باید عکس باشد');
    const bmp = await loadBitmap(file);
    const issue = aspectError(bmp.width, bmp.height, tw, th, label, guide);
    if (issue) {
      bmp.close?.();
      throw new Error(issue);
    }
    const canvas = document.createElement('canvas');
    canvas.width = tw;
    canvas.height = th;
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      bmp.close?.();
      throw new Error('پردازش عکس در مرورگر ممکن نشد');
    }
    const targetRatio = tw / th;
    const srcRatio = bmp.width / bmp.height;
    let sw = bmp.width;
    let sh = bmp.height;
    let sx = 0;
    let sy = 0;
    if (srcRatio > targetRatio) {
      sw = Math.round(bmp.height * targetRatio);
      sx = Math.round((bmp.width - sw) / 2);
    } else {
      sh = Math.round(bmp.width / targetRatio);
      sy = Math.round((bmp.height - sh) / 2);
    }
    ctx.fillStyle = '#000';
    ctx.fillRect(0, 0, tw, th);
    ctx.drawImage(bmp, sx, sy, sw, sh, 0, 0, tw, th);
    bmp.close?.();
    let blob: Blob | null = await new Promise((res) => canvas.toBlob(res, 'image/webp', 0.86));
    if (!blob) blob = await new Promise((res) => canvas.toBlob(res, 'image/jpeg', 0.88));
    if (!blob) throw new Error('ساخت عکس انجام نشد');
    if (blob.size > MAX_IMAGE_BYTES) {
      for (const q of [0.72, 0.6, 0.5]) {
        const next = await new Promise<Blob | null>((res) => canvas.toBlob(res, 'image/webp', q));
        if (next) blob = next;
        if (blob.size <= MAX_IMAGE_BYTES) break;
      }
    }
    if (blob.size > MAX_IMAGE_BYTES) throw new Error('حجم عکس هنوز بیشتر از ۱ مگابایت است؛ عکس ساده‌تری بفرست');
    const form = new FormData();
    form.append('file', blob, `${kind}.webp`);
    form.append('kind', kind);
    const result = await api<{ image_url: string }>('/api/admin/downloads/image', { method: 'POST', body: form });
    return result.image_url;
  }

  async function onCoverPick(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file) return;
    imgBusy = 'cover';
    imgError = '';
    imgNotice = '';
    try {
      coverUrl = await prepareAndUpload(file, COVER_W, COVER_H, 'کاور', '۶۰۰×۹۰۰ (نسبت ۲:۳)', 'cover');
      coverName = file.name;
      imgNotice = 'کاور برش خورد و روی ۶۰۰×۹۰۰ بارگذاری شد';
    } catch (cause) {
      imgError = cause instanceof Error ? cause.message : 'بارگذاری کاور انجام نشد';
    } finally {
      imgBusy = '';
    }
  }

  async function onBannerPick(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file) return;
    imgBusy = 'banner';
    imgError = '';
    imgNotice = '';
    try {
      bannerUrl = await prepareAndUpload(file, WIDE_W, WIDE_H, 'بنر', '۱۲۸۰×۷۲۰ (نسبت ۱۶:۹)', 'gallery');
      bannerName = file.name;
      imgNotice = 'بنر برش خورد و روی ۱۲۸۰×۷۲۰ بارگذاری شد';
    } catch (cause) {
      imgError = cause instanceof Error ? cause.message : 'بارگذاری بنر انجام نشد';
    } finally {
      imgBusy = '';
    }
  }

  async function onShotsPick(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const files = Array.from(input.files ?? []);
    input.value = '';
    if (!files.length) return;
    imgBusy = 'gallery';
    imgError = '';
    imgNotice = '';
    let added = 0;
    try {
      for (const file of files) {
        if (shots.length + added >= MAX_SHOTS) break;
        const url = await prepareAndUpload(file, WIDE_W, WIDE_H, 'تصویر گالری', '۱۲۸۰×۷۲۰ (نسبت ۱۶:۹)', 'gallery');
        shots = [...shots, { url, name: file.name }];
        added += 1;
      }
      if (added) imgNotice = `${added.toLocaleString('fa-IR')} تصویر گالری برش خورد و روی ۱۲۸۰×۷۲۰ بارگذاری شد`;
    } catch (cause) {
      imgError = cause instanceof Error ? cause.message : 'بارگذاری تصویر انجام نشد';
    } finally {
      imgBusy = '';
    }
  }

  function removeShot(index: number) {
    shots = shots.filter((_, i) => i !== index);
  }

  function addPart() {
    parts = [...parts, { label: `پارت ${(parts.length + 1).toLocaleString('fa-IR')}`, size: '', url: '' }];
  }

  function removePart(index: number) {
    if (parts.length <= 1) {
      parts = [{ label: 'پارت ۱', size: '', url: '' }];
      return;
    }
    parts = parts.filter((_, i) => i !== index);
  }

  function urlIssue(raw: string, allowHome = false): string {
    const value = raw.trim();
    if (!value) return '';
    if (/\s/.test(value)) return 'لینک نباید فاصله داشته باشد';
    let text = value;
    if (!/^[a-z][a-z0-9+.-]*:/i.test(text) && !text.startsWith('//')) {
      const head = text.split('/')[0];
      if (head.includes('.') && !head.startsWith('.')) text = 'https://' + text;
      else return 'لینک درست نیست';
    }
    let url: URL;
    try {
      url = new URL(text);
    } catch {
      return 'ساختار لینک درست نیست';
    }
    if (!['http:', 'https:'].includes(url.protocol) || !url.hostname.includes('.') || url.username || url.password) {
      return 'فقط لینک http یا https با دامنهٔ درست قبول است';
    }
    if (!allowHome && !url.pathname.replace(/\/+$/, '') && !url.search) {
      return 'لینک باید به فایل یا صفحهٔ دانلود اشاره کند، نه فقط صفحهٔ اصلی';
    }
    const low = url.pathname.toLowerCase();
    if (BANNED_EXTS.some((ext) => low.endsWith(ext))) {
      return 'لینک مستقیم فایل اجرایی ویندوز قبول نیست؛ صفحهٔ رسمی دانلود را بفرست';
    }
    return '';
  }

  function validate(): Record<string, string> {
    const out: Record<string, string> = {};
    const t = title.trim();
    if (!t) out.title = 'اسم مود را بنویس';
    else if (t.length < 3) out.title = 'اسم مود باید حداقل ۳ حرف باشد';
    if (!gameId) out.game = 'بازی مربوطه را انتخاب کن';
    if (!coverUrl) out.cover = 'عکس کاور (۶۰۰×۹۰۰، نسبت ۲:۳) لازم است';
    const cleanBody = body.trim();
    if (!cleanBody) out.body = 'توضیحات مود را بنویس';
    else if (cleanBody.length < 20) out.body = 'توضیحات باید حداقل ۲۰ کاراکتر باشد';
    const filled = parts.filter((p) => p.url.trim());
    if (!filled.length) out.parts = 'حداقل یک لینک دانلود بگذار';
    parts.forEach((part, index) => {
      const issue = urlIssue(part.url);
      if (issue) out[`part-${index}`] = issue;
    });
    const sUrl = urlIssue(sourceUrl, true);
    if (sUrl) out.sourceUrl = sUrl;
    if (gate?.is_staff && !sourceName.trim()) out.sourceName = 'سایت منبع را بنویس';
    if (sizeLabel.trim().length > 40) out.size = 'حجم حداکثر ۴۰ کاراکتر';
    return out;
  }

  const shownErrors = $derived.by(() => {
    const out: Record<string, string> = {};
    if (attempted) Object.assign(out, validate());
    for (const [key, value] of Object.entries(fieldErrors)) {
      if (value && !out[key]) out[key] = value;
    }
    return out;
  });

  function clearError(key: string) {
    if (fieldErrors[key]) {
      const next = { ...fieldErrors };
      delete next[key];
      fieldErrors = next;
    }
  }

  function resetForm() {
    title = '';
    version = '';
    gameId = null;
    gameTitle = '';
    gameCover = '';
    gameQuery = '';
    gameHits = [];
    tags = [];
    tagInput = '';
    tagHits = [];
    coverUrl = '';
    coverName = '';
    bannerUrl = '';
    bannerName = '';
    shots = [];
    parts = [{ label: 'پارت ۱', size: '', url: '' }];
    sizeLabel = '';
    body = '';
    summary = '';
    sourceName = '';
    sourceUrl = '';
    aiDeclared = false;
    attempted = false;
    fieldErrors = {};
    imgError = '';
    imgNotice = '';
  }

  async function submit(event: SubmitEvent) {
    event.preventDefault();
    attempted = true;
    error = '';
    fieldErrors = validate();
    if (Object.keys(fieldErrors).length) return;
    if (busy) return;
    busy = true;
    const cleanBody = body.trim();
    const status = gate?.is_staff ? 'approved' : 'pending';
    const cleanParts = parts
      .filter((part) => part.url.trim())
      .map((part, index) => ({
        label: part.label.trim() || `پارت ${index + 1}`,
        size: (part.size ?? '').trim().slice(0, 24),
        url: part.url.trim()
      }));
    const images = [coverUrl, ...(bannerUrl ? [bannerUrl] : []), ...shots.map((s) => s.url)].filter(Boolean).slice(0, 6);
    const payload = {
      title: title.trim(),
      kind: 'mod',
      status,
      summary: (summary.trim() || cleanBody.replace(/\s+/g, ' ').slice(0, 200)).slice(0, 240),
      description: cleanBody.slice(0, 600),
      body: cleanBody,
      version: version.trim().slice(0, 40),
      game_listing_id: gameId,
      images,
      download_parts: cleanParts,
      file_size_label: sizeLabel.trim().slice(0, 40),
      tags,
      source_site_name: sourceName.trim(),
      source_site_url: sourceUrl.trim(),
      ai_declared: aiDeclared
    };
    try {
      const result = await api<{ listing: any; message: string }>('/api/downloads/publish', {
        method: 'POST',
        body: JSON.stringify(payload)
      });
      sent = {
        message: result.message || (status === 'approved' ? 'مود منتشر شد.' : 'مود ثبت شد و در صف بررسی قرار گرفت.'),
        url: typeof result.listing?.url === 'string' ? result.listing.url : ''
      };
      resetForm();
      if (typeof window !== 'undefined') window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : 'ثبت مود انجام نشد؛ یک بار دیگر بزن';
      const field = cause instanceof ApiError ? cause.field : '';
      const mapped = SERVER_FIELD_MAP[field] ?? field;
      if (mapped) fieldErrors = { ...fieldErrors, [mapped]: message };
      else error = message;
    } finally {
      busy = false;
    }
  }
</script>

<div class="modup">
  {#if loading}
    <div class="modup-state">داره حسابت را می‌بیند…</div>
  {:else if !user}
    <div class="modup-card modup-signin">
      <h2>برای افزودن مود وارد حسابت شو</h2>
      <p>با GitHub یا Steam وارد شو؛ بعد از ورود، گروهت را ثبت و بارگذاری را شروع کن.</p>
      <a class="modup-btn" href="/auth">ورود به حساب</a>
    </div>
  {:else if gateError && !gate}
    <div class="modup-card">
      <p class="modup-err" role="alert">{gateError}</p>
      <button class="modup-btn secondary" type="button" onclick={loadGate}>تلاش دوباره</button>
    </div>
  {:else if gate && !gate.can_upload}
    <div class="modup-card modup-gate">
      {#if gate.group}
        <div class="modup-gate-head">
          <h2>{gate.group.name}</h2>
          <span class="modup-pill on={gate.group.status === 'approved'}">{gate.group.status_label}</span>
        </div>
        {#if gate.group.description}<p class="modup-muted">{gate.group.description}</p>{/if}
        {#if gate.group.status === 'rejected' && gate.group.moderation_note}
          <p class="modup-err">دلیل رد: {gate.group.moderation_note}</p>
        {/if}
      {/if}
      <p class="modup-muted">{gate.message}</p>
      {#if gate.state === 'none' || gate.state === 'rejected'}
        <form class="modup-group-form" onsubmit={submitGroup}>
          <div class="modup-field">
            <label for="modup-gname">نام گروه</label>
            <input id="modup-gname" bind:value={groupName} maxlength="80" required placeholder="مثلاً تیم مودساز آلفا" />
          </div>
          <div class="modup-field">
            <label for="modup-glink">لینک گروه (اختیاری)</label>
            <input id="modup-glink" bind:value={groupLink} maxlength="500" dir="ltr" placeholder="https://t.me/…" />
          </div>
          <div class="modup-field">
            <label for="modup-gdesc">توضیح کوتاه (اختیاری)</label>
            <textarea id="modup-gdesc" bind:value={groupDesc} maxlength="500" rows="3" placeholder="چه مودها یا پروژه‌هایی می‌سازید؟"></textarea>
          </div>
          <button class="modup-btn" type="submit" disabled={gateBusy || groupName.trim().length < 3}>
            {gateBusy ? 'داره ثبت می‌کند…' : 'فرستادن برای تأیید مدیر'}
          </button>
        </form>
      {:else if gate.state === 'pending'}
        <p class="modup-muted">گروهت در انتظار تأیید مدیر است؛ تا تأیید شود بارگذاری ممکن نیست.</p>
      {/if}
    </div>
  {:else if gate && gate.can_upload}
    {#if sent}
      <div class="modup-card modup-sent" role="status">
        <h2>ثبت شد</h2>
        <p class="modup-muted">{sent.message}</p>
        <div class="modup-actions">
          {#if sent.url}<a class="modup-btn" href={sent.url}>دیدن صفحهٔ مود</a>{/if}
          <a class="modup-btn secondary" href="/downloads?kind=mod">همهٔ مودها</a>
          <button class="modup-btn secondary" type="button" onclick={() => (sent = null)}>افزودن مود دیگر</button>
        </div>
      </div>
    {/if}

    <form class="modup-form" onsubmit={submit} novalidate>
      <header class="modup-intro">
        <p class="modup-eyebrow">MOD UPLOAD</p>
        <h2>مشخصات مود</h2>
        <p class="modup-muted">مود را با بازی مربوطه، کاور و لینک‌های دانلود ثبت کن؛ همان اطلاعاتی که سایت و لانچر نشان می‌دهند.</p>
      </header>

      <section class="modup-card">
        <h3><span class="modup-n">۱</span> بازی مربوطه</h3>
        {#if gameId}
          <div class="modup-game-chip">
            {#if gameCover}<img src={gameCover} alt="" loading="lazy" decoding="async" />{/if}
            <span class="modup-game-name">{gameTitle}</span>
            <button class="modup-linkbtn" type="button" onclick={clearGame}>تغییر</button>
          </div>
        {:else}
          <div class="modup-field" class:has-error={Boolean(shownErrors.game)}>
            <label for="modup-game">اسم بازی را جستجو کن</label>
            <input id="modup-game" type="search" value={gameQuery} oninput={onGameInput}
                   onfocus={() => { if (!gameHits.length && !gameQuery.trim()) searchGames(''); }}
                   placeholder="مثلاً Hollow Knight" autocomplete="off" />
            {#if shownErrors.game}<p class="modup-ferr" role="alert">{shownErrors.game}</p>{/if}
          </div>
          {#if gameBusy}
            <p class="modup-muted small">داره بازی‌ها را می‌گیرد…</p>
          {:else if gameHits.length}
            <ul class="modup-games" role="listbox" aria-label="بازی‌ها">
              {#each gameHits as hit (hit.id)}
                <li>
                  <button type="button" class="modup-game-row" onclick={() => pickGame(hit)}>
                    {#if hit.cover}<img src={hit.cover} alt="" loading="lazy" decoding="async" />{:else}<span class="modup-game-ph"></span>{/if}
                    <span>{hit.title}</span>
                  </button>
                </li>
              {/each}
            </ul>
          {:else if gameNote}
            <p class="modup-muted small">{gameNote}</p>
          {/if}
        {/if}
      </section>

      <section class="modup-card">
        <h3><span class="modup-n">۲</span> اسم مود</h3>
        <div class="modup-field" class:has-error={Boolean(shownErrors.title)}>
          <label for="modup-title">اسم مود</label>
          <input id="modup-title" bind:value={title} maxlength="120" oninput={() => clearError('title')}
                 placeholder="مثلاً فارسی‌ساز Hollow Knight" autocomplete="off" />
          {#if shownErrors.title}<p class="modup-ferr" role="alert">{shownErrors.title}</p>
          {:else}<span class="modup-hint">همان اسمی که کاربر در سایت و لانچر می‌بیند؛ ۳ تا ۱۲۰ حرف</span>{/if}
        </div>
        <div class="modup-field">
          <label for="modup-version">نسخه (اختیاری)</label>
          <input id="modup-version" bind:value={version} maxlength="40" dir="ltr" placeholder="v1.0" />
        </div>
      </section>

      <section class="modup-card">
        <h3><span class="modup-n">۳</span> دسته‌بندی</h3>
        <div class="modup-field">
          <label for="modup-tag">برچسب‌ها (دسته‌بندی و ژانر)</label>
          <div class="modup-tags">
            {#each tags as tag, i (tag)}
              <span class="modup-tag">{tag}<button type="button" aria-label={`حذف ${tag}`} onclick={() => removeTag(i)}>×</button></span>
            {/each}
            <input id="modup-tag" value={tagInput} oninput={onTagInput} onkeydown={onTagKey}
                   placeholder={tags.length ? 'برچسب بعدی…' : 'مثلاً ترجمه، مود گرافیکی، فارسی‌ساز'} maxlength="30" />
          </div>
          {#if tagHits.length}
            <div class="modup-suggest">
              {#each tagHits as item (item.name)}
                <button type="button" class="modup-suggest-row" onclick={() => addTag(item.name)}>
                  {item.name}{#if item.count}<span>{Number(item.count).toLocaleString('fa-IR')}</span>{/if}
                </button>
              {/each}
            </div>
          {:else if tagNote}
            <span class="modup-hint">{tagNote}</span>
          {/if}
          <span class="modup-hint">حداکثر ۸ برچسب؛ با Enter یا ویرگول اضافه می‌شوند</span>
        </div>
      </section>

      <section class="modup-card">
        <h3><span class="modup-n">۴</span> تصاویر</h3>
        <p class="modup-muted small">عکس‌ها در مرورگر بررسی و وسطشان برش می‌خورد؛ عکس با نسبت درست بفرست تا کیفیتش حفظ شود.</p>

        <div class="modup-img-grid">
          <div class="modup-img-slot">
            <div class="modup-img-head">
              <strong>کاور</strong>
              <span class="modup-size">۶۰۰×۹۰۰ · نسبت ۲:۳</span>
            </div>
            {#if coverUrl}
              <div class="modup-thumb cover">
                <img src={coverUrl} alt="کاور" loading="lazy" decoding="async" />
                <span class="modup-thumb-name">{coverName}</span>
              </div>
              <button class="modup-linkbtn" type="button" onclick={() => { coverUrl = ''; coverName = ''; }}>حذف کاور</button>
            {:else}
              <label class="modup-drop">
                <input type="file" accept="image/*" onchange={onCoverPick} disabled={imgBusy === 'cover'} />
                <span>{imgBusy === 'cover' ? 'داره برش می‌خورد و بارگذاری می‌شود…' : 'انتخاب عکس کاور'}</span>
              </label>
              <span class="modup-hint">عکس عمودی ۶۰۰×۹۰۰ (نسبت ۲:۳)</span>
            {/if}
          </div>

          <div class="modup-img-slot">
            <div class="modup-img-head">
              <strong>بنر</strong>
              <span class="modup-size">۱۲۸۰×۷۲۰ · نسبت ۱۶:۹</span>
            </div>
            {#if bannerUrl}
              <div class="modup-thumb wide">
                <img src={bannerUrl} alt="بنر" loading="lazy" decoding="async" />
                <span class="modup-thumb-name">{bannerName}</span>
              </div>
              <button class="modup-linkbtn" type="button" onclick={() => { bannerUrl = ''; bannerName = ''; }}>حذف بنر</button>
            {:else}
              <label class="modup-drop">
                <input type="file" accept="image/*" onchange={onBannerPick} disabled={imgBusy === 'banner'} />
                <span>{imgBusy === 'banner' ? 'داره برش می‌خورد و بارگذاری می‌شود…' : 'انتخاب عکس بنر'}</span>
              </label>
              <span class="modup-hint">عکس افقی ۱۲۸۰×۷۲۰ (نسبت ۱۶:۹)؛ اختیاری</span>
            {/if}
          </div>
        </div>

        <div class="modup-img-slot modup-gallery">
          <div class="modup-img-head">
            <strong>اسکرین‌شات‌ها</strong>
            <span class="modup-size">۱۲۸۰×۷۲۰ · نسبت ۱۶:۹ · تا ۵ عکس</span>
          </div>
          {#if shots.length}
            <div class="modup-shots">
              {#each shots as shot, index (shot.url)}
                <div class="modup-thumb wide">
                  <img src={shot.url} alt={`اسکرین‌شات ${index + 1}`} loading="lazy" decoding="async" />
                  <button type="button" class="modup-shot-x" aria-label="حذف عکس" onclick={() => removeShot(index)}>×</button>
                </div>
              {/each}
            </div>
          {/if}
          {#if shots.length < MAX_SHOTS}
            <label class="modup-drop">
              <input type="file" accept="image/*" multiple onchange={onShotsPick} disabled={imgBusy === 'gallery'} />
              <span>{imgBusy === 'gallery' ? 'داره برش می‌خورد و بارگذاری می‌شود…' : 'انتخاب عکس‌های گالری'}</span>
            </label>
          {/if}
          <span class="modup-hint">هر عکس افقی ۱۲۸۰×۷۲۰ (نسبت ۱۶:۹)؛ می‌توانی چند تا را با هم انتخاب کنی</span>
        </div>

        {#if imgError}<p class="modup-ferr" role="alert">{imgError}</p>{/if}
        {#if imgNotice}<p class="modup-ok" role="status">{imgNotice}</p>{/if}
        {#if shownErrors.cover}<p class="modup-ferr" role="alert">{shownErrors.cover}</p>{/if}
      </section>

      <section class="modup-card">
        <h3><span class="modup-n">۵</span> فایل‌ها و لینک‌ها</h3>
        <div class="modup-field" class:has-error={Boolean(shownErrors.size)}>
          <label for="modup-size">حجم کل (اختیاری)</label>
          <input id="modup-size" bind:value={sizeLabel} maxlength="40" placeholder="مثلاً ۱.۲ گیگابایت" />
          {#if shownErrors.size}<p class="modup-ferr" role="alert">{shownErrors.size}</p>{/if}
        </div>

        <div class="modup-parts">
          {#each parts as part, index (index)}
            <div class="modup-part">
              <div class="modup-part-row">
                <div class="modup-field">
                  <label for={`modup-plabel-${index}`}>نام پارت</label>
                  <input id={`modup-plabel-${index}`} bind:value={part.label} maxlength="60" placeholder={`پارت ${index + 1}`} />
                </div>
                <div class="modup-field">
                  <label for={`modup-psize-${index}`}>حجم</label>
                  <input id={`modup-psize-${index}`} bind:value={part.size} maxlength="24" placeholder="۵۰۰ مگابایت" />
                </div>
                {#if parts.length > 1}
                  <button class="modup-linkbtn danger" type="button" onclick={() => removePart(index)}>حذف</button>
                {/if}
              </div>
              <div class="modup-field" class:has-error={Boolean(shownErrors[`part-${index}`])}>
                <label for={`modup-purl-${index}`}>لینک دانلود</label>
                <input id={`modup-purl-${index}`} bind:value={part.url} maxlength="1024" dir="ltr"
                       placeholder="https://…" oninput={() => clearError(`part-${index}`)} />
                {#if shownErrors[`part-${index}`]}<p class="modup-ferr" role="alert">{shownErrors[`part-${index}`]}</p>{/if}
              </div>
            </div>
          {/each}
        </div>
        <div class="modup-actions">
          <button class="modup-btn secondary small" type="button" onclick={addPart}>افزودن پارت یا لینک</button>
        </div>
        {#if shownErrors.parts}<p class="modup-ferr" role="alert">{shownErrors.parts}</p>{/if}
        <span class="modup-hint">لینک مستقیم فایل اجرایی (.exe و مانند آن) قبول نیست؛ صفحهٔ رسمی دانلود را بگذار</span>

        <div class="modup-split">
          <div class="modup-field" class:has-error={Boolean(shownErrors.sourceName)}>
            <label for="modup-source">سایت منبع {gate.is_staff ? '' : '(اختیاری)'}</label>
            <input id="modup-source" bind:value={sourceName} maxlength="120" placeholder="مثلاً GameBanana"
                   oninput={() => clearError('sourceName')} />
            {#if shownErrors.sourceName}<p class="modup-ferr" role="alert">{shownErrors.sourceName}</p>{/if}
          </div>
          <div class="modup-field" class:has-error={Boolean(shownErrors.sourceUrl)}>
            <label for="modup-source-url">لینک منبع (اختیاری)</label>
            <input id="modup-source-url" bind:value={sourceUrl} maxlength="1024" dir="ltr" placeholder="https://…"
                   oninput={() => clearError('sourceUrl')} />
            {#if shownErrors.sourceUrl}<p class="modup-ferr" role="alert">{shownErrors.sourceUrl}</p>{/if}
          </div>
        </div>
      </section>

      <section class="modup-card">
        <h3><span class="modup-n">۶</span> توضیحات</h3>
        <div class="modup-field" class:has-error={Boolean(shownErrors.body)}>
          <label for="modup-body">توضیحات مود</label>
          <textarea id="modup-body" bind:value={body} rows="8" maxlength="20000" oninput={() => clearError('body')}
                    placeholder="مود چه کاری می‌کند، چطور نصب می‌شود و برای چه نسخه‌ای از بازی است…"></textarea>
          {#if shownErrors.body}<p class="modup-ferr" role="alert">{shownErrors.body}</p>
          {:else}<span class="modup-hint">حداقل ۲۰ کاراکتر؛ همین متن در صفحهٔ مود و لانچر نشان داده می‌شود</span>{/if}
        </div>
        <div class="modup-field">
          <label for="modup-summary">خلاصهٔ یک‌خطی (اختیاری)</label>
          <input id="modup-summary" bind:value={summary} maxlength="240" placeholder="در نوار کارت و جستجو دیده می‌شود" />
        </div>
      </section>

      <section class="modup-card modup-submit">
        <label class="modup-check">
          <input type="checkbox" bind:checked={aiDeclared} />
          <span>تصاویر یا رابط این مود با هوش مصنوعی ساخته شده است</span>
        </label>
        {#if error}<p class="modup-err" role="alert">{error}</p>{/if}
        <div class="modup-actions">
          <button class="modup-btn" type="submit" disabled={busy}>
            {busy ? 'داره ثبت می‌کند…' : gate.is_staff ? 'منتشر کردن مود' : 'فرستادن مود برای بررسی'}
          </button>
          <span class="modup-hint">
            {gate.is_staff ? 'به عنوان حساب تیم سایت، مود مستقیم منتشر می‌شود.' : 'مود با وضعیت «در انتظار بررسی» ثبت می‌شود و بعد از تأیید مدیر روی سایت و لانچر می‌آید.'}
          </span>
        </div>
      </section>
    </form>
  {/if}
</div>

<style>
  .modup{display:grid;gap:var(--s4);padding-bottom:64px}
  .modup-card{background:var(--surface-2,#0b0b0b);border:0;border-radius:0;padding:16px 18px;display:grid;gap:12px}
  .modup-form{display:grid;gap:var(--s4)}
  .modup-intro{display:grid;gap:4px}
  .modup-eyebrow{font-family:var(--face-display,inherit);font-size:var(--fs-cap,12px);letter-spacing:.08em;color:var(--w-56,#888);margin:0}
  .modup-intro h2{margin:0;font-family:var(--face-display,inherit);font-size:var(--fs-h2,22px);color:var(--ink,#fff)}
  .modup-card h3{margin:0;display:flex;align-items:center;gap:8px;font-size:var(--fs-h3,17px);color:var(--ink,#fff)}
  .modup-n{display:inline-grid;place-items:center;width:24px;height:24px;background:var(--accent,#EAEAEA);color:var(--accent-ink,#000);font-family:var(--face-display,inherit);font-weight:800;font-size:12px}
  .modup-muted{color:var(--w-72,#b5b5b5);font-size:var(--fs-meta,14px);line-height:1.9;margin:0}
  .modup-muted.small{font-size:var(--fs-cap,12px);color:var(--w-56,#888)}
  .modup-hint{color:var(--w-56,#888);font-size:var(--fs-cap,12px);line-height:1.7}
  .modup-field{display:grid;gap:5px}
  .modup-field label{font-size:var(--fs-cap,12px);color:var(--w-72,#b5b5b5)}
  .modup-field input,.modup-field textarea,.modup-tags{
    width:100%;background:var(--surface-3,#121212);border:0;border-radius:0;color:var(--ink,#fff);
    padding:10px 12px;font-family:inherit;font-size:var(--fs-meta,14px);line-height:1.8;outline:none
  }
  .modup-field input:focus,.modup-field textarea:focus,.modup-tags:focus-within{box-shadow:inset 0 -2px 0 var(--accent,#EAEAEA)}
  .modup-field textarea{resize:vertical;min-height:140px}
  .modup-field.has-error input,.modup-field.has-error textarea{box-shadow:inset 0 -2px 0 #d55}
  .modup-ferr{margin:0;color:#f0a0a0;font-size:var(--fs-cap,12px);line-height:1.8}
  .modup-err{margin:0;color:#f0a0a0;font-size:var(--fs-meta,14px);line-height:1.8}
  .modup-ok{margin:0;color:var(--accent,#EAEAEA);font-size:var(--fs-cap,12px);line-height:1.8}
  .modup-btn{
    display:inline-flex;align-items:center;justify-content:center;gap:6px;
    background:var(--accent,#EAEAEA);color:var(--accent-ink,#000);border:0;border-radius:0;
    padding:10px 20px;font-family:inherit;font-weight:700;font-size:var(--fs-meta,14px);cursor:pointer;text-decoration:none
  }
  .modup-btn:hover{filter:brightness(1.08)}
  .modup-btn:disabled{opacity:.55;cursor:default}
  .modup-btn.secondary{background:var(--surface-3,#121212);color:var(--ink,#fff)}
  .modup-btn.small{padding:7px 14px;font-size:var(--fs-cap,12px)}
  .modup-linkbtn{background:none;border:0;color:var(--accent,#EAEAEA);font-family:inherit;font-size:var(--fs-cap,12px);cursor:pointer;padding:2px 0;text-decoration:none}
  .modup-linkbtn:hover{text-decoration:underline}
  .modup-linkbtn.danger{color:#f0a0a0;align-self:end;padding-bottom:10px}
  .modup-state{padding:24px 0;color:var(--w-72,#b5b5b5)}
  .modup-signin h2{margin:0;font-family:var(--face-display,inherit);font-size:var(--fs-h2,22px)}
  .modup-actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
  .modup-gate-head{display:flex;align-items:center;justify-content:space-between;gap:10px}
  .modup-gate-head h2{margin:0;font-size:var(--fs-h2,22px)}
  .modup-pill{font-size:var(--fs-cap,12px);color:var(--w-72,#b5b5b5)}
  .modup-pill.on{color:var(--accent,#EAEAEA)}
  .modup-group-form{display:grid;gap:10px;max-width:560px}

  .modup-game-chip{display:flex;align-items:center;gap:12px;background:var(--surface-3,#121212);padding:8px 10px}
  .modup-game-chip img{width:44px;height:66px;object-fit:cover;display:block;flex:none}
  .modup-game-name{flex:1;min-width:0;color:var(--ink,#fff);font-family:var(--face-display,inherit);font-size:17px}
  .modup-games{list-style:none;margin:0;padding:0;display:grid;gap:4px;max-height:280px;overflow:auto}
  .modup-game-row{
    width:100%;display:flex;align-items:center;gap:10px;background:var(--surface-3,#121212);
    border:0;border-radius:0;color:var(--ink,#fff);padding:6px 8px;cursor:pointer;text-align:start;font-family:inherit;font-size:var(--fs-meta,14px)
  }
  .modup-game-row:hover{background:#1b1b1b}
  .modup-game-row img,.modup-game-ph{width:32px;height:48px;object-fit:cover;display:block;flex:none;background:#1d1d1d}

  .modup-tags{display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:6px 8px}
  .modup-tags input{flex:1;min-width:140px;background:none;padding:4px 2px;width:auto}
  .modup-tag{display:inline-flex;align-items:center;gap:4px;background:var(--accent,#EAEAEA);color:var(--accent-ink,#000);font-size:var(--fs-cap,12px);padding:3px 6px;font-weight:700}
  .modup-tag button{background:none;border:0;color:inherit;cursor:pointer;font-size:14px;line-height:1;padding:0 2px}
  .modup-suggest{display:flex;flex-wrap:wrap;gap:6px}
  .modup-suggest-row{background:var(--surface-3,#121212);border:0;border-radius:0;color:var(--ink,#fff);font-family:inherit;font-size:var(--fs-cap,12px);padding:4px 10px;cursor:pointer;display:inline-flex;gap:6px}
  .modup-suggest-row span{color:var(--w-56,#888)}
  .modup-suggest-row:hover{background:#1b1b1b}

  .modup-img-grid{display:grid;grid-template-columns:minmax(0,220px) minmax(0,1fr);gap:14px}
  .modup-img-slot{display:grid;gap:6px;align-content:start}
  .modup-img-head{display:flex;align-items:baseline;justify-content:space-between;gap:8px;flex-wrap:wrap}
  .modup-img-head strong{font-size:var(--fs-meta,14px);color:var(--ink,#fff)}
  .modup-size{font-size:var(--fs-cap,12px);color:var(--w-56,#888);direction:rtl}
  .modup-drop{display:grid;place-items:center;min-height:84px;background:var(--surface-3,#121212);cursor:pointer;padding:10px;text-align:center}
  .modup-drop:hover{background:#1b1b1b}
  .modup-drop input{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none}
  .modup-drop span{font-size:var(--fs-cap,12px);color:var(--w-72,#b5b5b5)}
  .modup-thumb{position:relative;background:#000;overflow:hidden}
  .modup-thumb img{display:block;width:100%;height:100%;object-fit:cover}
  .modup-thumb.cover{aspect-ratio:2/3;width:140px}
  .modup-thumb.wide{aspect-ratio:16/9;width:100%}
  .modup-thumb-name{position:absolute;inset-inline:0;bottom:0;background:rgba(0,0,0,.7);color:#fff;font-size:10px;padding:2px 6px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .modup-shots{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px}
  .modup-shot-x{position:absolute;top:4px;inset-inline-end:4px;background:rgba(0,0,0,.75);border:0;color:#fff;width:24px;height:24px;cursor:pointer;font-size:14px;line-height:1}
  .modup-gallery{margin-top:4px}

  .modup-parts{display:grid;gap:12px}
  .modup-part{display:grid;gap:8px;padding:10px;background:#0f0f0f}
  .modup-part-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,140px) auto;gap:8px;align-items:start}
  .modup-split{display:grid;grid-template-columns:1fr 1fr;gap:12px}
  .modup-check{display:flex;align-items:flex-start;gap:8px;font-size:var(--fs-meta,14px);color:var(--w-80,#c9c9c9);line-height:1.8;cursor:pointer}
  .modup-check input{margin-top:4px}

  @media (max-width:720px){
    .modup-img-grid{grid-template-columns:1fr}
    .modup-thumb.cover{width:120px}
    .modup-part-row{grid-template-columns:1fr 1fr}
    .modup-part-row .modup-linkbtn{grid-column:1 / -1;justify-self:start;padding-bottom:0}
    .modup-split{grid-template-columns:1fr}
    .modup-card{padding:14px}
    .modup-btn{width:100%}
    .modup-actions{flex-direction:column;align-items:stretch}
    .modup-hint{text-align:center}
    .modup-field input,.modup-field textarea{font-size:16px}
  }
</style>
