<script lang="ts">
  import Seo from '$lib/components/Seo.svelte';
  import { api, safeMediaUrl, type GroupPage } from '$lib/api';
  let { data } = $props();
  let group = $state<GroupPage>(data.group);
  let error = $state('');
  let notice = $state('');
  let busy = $state(false);
  let uploading = $state('');
  let draft = $state({ description: '', logo: '', banner: '', accent: '', background: '' });

  let appearance = $derived(group.appearance ?? {});
  let logo = $derived(safeMediaUrl(appearance.logo));
  let banner = $derived(safeMediaUrl(appearance.banner));
  let accent = $derived(/^#[0-9a-fA-F]{6}$/.test(String(appearance.accent ?? '')) ? String(appearance.accent) : '');
  let background = $derived(/^#[0-9a-fA-F]{6}$/.test(String(appearance.background ?? '')) ? String(appearance.background) : '');
  let lookStyle = $derived([
    accent ? `--group-accent:${accent}` : '',
    background ? `--group-bg:${background}` : ''
  ].filter(Boolean).join(';'));

  function startEdit() {
    draft = {
      description: group.description || '',
      logo: appearance.logo || '',
      banner: appearance.banner || '',
      accent: appearance.accent || '',
      background: appearance.background || ''
    };
  }

  async function reload() {
    const fresh = await api<GroupPage>(`/api/groups/${group.id}`);
    group = fresh;
    startEdit();
  }

  async function saveAppearance() {
    if (busy) return;
    busy = true; error = ''; notice = '';
    try {
      const r = await api<{ message: string }>(`/api/upload-groups/${group.id}/appearance`, {
        method: 'PATCH', body: JSON.stringify(draft)
      });
      notice = r.message || 'ظاهر گروه ذخیره شد.';
      await reload();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'ذخیره ظاهر گروه انجام نشد';
    } finally { busy = false; }
  }

  async function uploadImage(event: Event, kind: 'logo' | 'banner') {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    uploading = kind; error = ''; notice = '';
    try {
      const form = new FormData();
      form.append('file', file);
      form.append('kind', kind);
      const r = await api<{ image_url: string }>(`/api/upload-groups/${group.id}/image`, { method: 'POST', body: form });
      draft = { ...draft, [kind]: r.image_url };
      const saved = await api<{ message: string }>(`/api/upload-groups/${group.id}/appearance`, {
        method: 'PATCH', body: JSON.stringify({ ...draft, [kind]: r.image_url })
      });
      notice = saved.message || 'تصویر گروه ذخیره شد.';
      await reload();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'بارگذاری تصویر انجام نشد';
    } finally { uploading = ''; input.value = ''; }
  }

  function pick(field: 'accent' | 'background', value: string) {
    draft = { ...draft, [field]: draft[field] === value ? '' : value };
  }
</script>

<Seo
  title={`${group.name} | گروه‌های بارگذاری ریتروهاب`}
  description={group.description || `صفحهٔ گروه بارگذاری ${group.name} در ریتروهاب.`}
  path={`/group/${group.id}`}
/>

<section class="page-wrap group-page" style={lookStyle}>
  <div class="group-shell">
    {#if banner}
      <div class="g-banner"><img decoding="async" src={banner} alt="" loading="lazy" /></div>
    {/if}
    <header class="g-head">
      <span class="g-logo">
        {#if logo}<img decoding="async" src={logo} alt="" loading="lazy" />{:else}{group.name.slice(0, 1)}{/if}
      </span>
      <div class="g-who">
        <span class="eyebrow">UPLOAD GROUP</span>
        <h1>{group.name}</h1>
        {#if group.description}<p class="g-desc" dir="auto">{group.description}</p>{/if}
        {#if group.link}<p class="g-link">لینک گروه: <a href={group.link} target="_blank" rel="noopener noreferrer" dir="ltr">{group.link}</a></p>{/if}
      </div>
    </header>

    <section class="g-members">
      <h2>اعضای گروه ({group.members_count.toLocaleString('fa-IR')})</h2>
      <ul>
        {#each group.members as member (member.user_id)}
          <li>
            <a href={`/member/${member.public_id}`}>{member.display_name || member.username}</a>
            {#if member.role === 'leader'}<small>(سرگروه)</small>{/if}
          </li>
        {/each}
      </ul>
      <p class="g-cta">برای عضویت یا ثبت گروه، <a href="/submit?tab=upload">صفحهٔ بارگذاری</a> را ببین.</p>
    </section>

    {#if group.can_edit}
      <section class="g-edit">
        <h2>ویرایش صفحهٔ گروه</h2>
        <p class="g-hint">فقط سرگروه: توضیح، لوگو، بنر و رنگ‌های صفحهٔ گروه را از اینجا می‌توانی عوض کنی.</p>
        {#if error}<p class="error" role="alert">{error}</p>{/if}
        {#if notice}<p class="success" role="status">{notice}</p>{/if}
        <div class="g-edit-grid">
          <div class="g-card">
            <h3>لوگو</h3>
            <div class="g-thumb">
              {#if safeMediaUrl(draft.logo)}<img src={safeMediaUrl(draft.logo)} alt="" />{:else}<span>لوگویی انتخاب نشده</span>{/if}
            </div>
            <label class="btn small secondary g-file">
              {uploading === 'logo' ? 'داره بارگذاری می‌کنه…' : 'تغییر لوگو'}
              <input type="file" accept="image/png,image/jpeg,image/webp" onchange={(e) => uploadImage(e, 'logo')} disabled={uploading !== ''} />
            </label>
          </div>
          <div class="g-card">
            <h3>بنر</h3>
            <div class="g-banner-preview">
              {#if safeMediaUrl(draft.banner)}<img src={safeMediaUrl(draft.banner)} alt="" />{:else}<span>بنری انتخاب نشده</span>{/if}
            </div>
            <label class="btn small secondary g-file">
              {uploading === 'banner' ? 'داره بارگذاری می‌کنه…' : 'تغییر بنر'}
              <input type="file" accept="image/png,image/jpeg,image/webp" onchange={(e) => uploadImage(e, 'banner')} disabled={uploading !== ''} />
            </label>
          </div>
        </div>
        <div class="g-field">
          <label for="g-desc">توضیح گروه</label>
          <textarea id="g-desc" rows="3" maxlength="500" value={draft.description}
                    oninput={(e) => (draft = { ...draft, description: (e.currentTarget as HTMLTextAreaElement).value })}></textarea>
        </div>
        {#if group.options}
          <div class="g-colors">
            <div class="g-color-group">
              <h3>رنگ اکسنت</h3>
              <div class="g-swatches">
                {#each group.options.accents as color (color.value)}
                  <button type="button" class="g-swatch" class:active={draft.accent === color.value}
                          style={`background:${color.value}`} title={color.label} aria-label={color.label}
                          onclick={() => pick('accent', color.value)}></button>
                {/each}
                <button type="button" class="g-clear" onclick={() => (draft = { ...draft, accent: '' })}>پیش‌فرض</button>
              </div>
            </div>
            <div class="g-color-group">
              <h3>رنگ زمینه</h3>
              <div class="g-swatches">
                {#each group.options.backgrounds as color (color.value)}
                  <button type="button" class="g-swatch" class:active={draft.background === color.value}
                          style={`background:${color.value}`} title={color.label} aria-label={color.label}
                          onclick={() => pick('background', color.value)}></button>
                {/each}
                <button type="button" class="g-clear" onclick={() => (draft = { ...draft, background: '' })}>پیش‌فرض</button>
              </div>
            </div>
          </div>
        {/if}
        <button class="btn" type="button" onclick={saveAppearance} disabled={busy}>
          {busy ? 'داره ذخیره می‌کنه…' : 'ذخیرهٔ صفحهٔ گروه'}
        </button>
      </section>
    {/if}
  </div>
</section>

<style>
.group-page{padding-top:28px;padding-bottom:70px}
.group-shell{background:var(--group-bg, transparent);padding-bottom:8px}
.g-banner{width:100%;height:200px;background:var(--surface-2);overflow:hidden;margin-bottom:16px}
.g-banner img{width:100%;height:100%;object-fit:cover;display:block}
.g-head{display:flex;gap:16px;align-items:flex-start;flex-wrap:wrap;margin-bottom:18px}
.g-logo{width:84px;height:84px;background:var(--surface-3);color:var(--ink);display:grid;place-items:center;font-family:var(--face-display);font-weight:800;font-size:var(--fs-h1);overflow:hidden;flex:none}
.g-logo img{width:100%;height:100%;object-fit:cover}
.g-who{min-width:0;flex:1 1 240px}
.g-who h1{margin:4px 0 8px;font-size:clamp(22px,3vw,32px);color:var(--ink)}
.g-desc{margin:0 0 6px;font-size:var(--fs-meta);line-height:1.9;color:var(--text);white-space:pre-line;max-width:72ch}
.g-link{margin:0;font-size:var(--fs-cap);color:var(--text);opacity:.72;overflow-wrap:anywhere}
.g-link a{color:var(--group-accent, var(--ink))}
.g-members{margin:14px 0 20px;padding:16px;background:var(--surface-3, rgba(255,255,255,.03))}
.g-members h2{margin:0 0 10px;font-size:var(--fs-body);color:var(--ink)}
.g-members ul{list-style:none;margin:0 0 10px;padding:0;display:grid;gap:6px}
.g-members li{font-size:var(--fs-meta);color:var(--text)}
.g-members a{color:var(--ink);text-decoration:none}
.g-members a:hover{color:var(--group-accent, var(--ink))}
.g-members small{color:var(--text);opacity:.7;margin-inline-start:6px}
.g-cta{margin:0;font-size:var(--fs-cap);color:var(--text);opacity:.72}
.g-cta a{color:var(--group-accent, var(--ink))}
.g-edit{margin-top:20px;padding:18px;background:var(--surface-2, rgba(255,255,255,.05))}
.g-edit h2{margin:0 0 6px;font-size:var(--fs-body);color:var(--ink)}
.g-edit h3{margin:0 0 8px;font-size:var(--fs-cap);color:var(--text)}
.g-hint{margin:0 0 12px;font-size:var(--fs-cap);color:var(--text);opacity:.72}
.g-edit-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px;margin-bottom:12px}
.g-card{background:var(--surface-3, rgba(255,255,255,.03));padding:12px;min-width:0}
.g-thumb{width:72px;height:72px;background:var(--surface-2);display:grid;place-items:center;overflow:hidden;margin-bottom:10px;color:var(--text);font-size:var(--fs-cap)}
.g-thumb img{width:100%;height:100%;object-fit:cover}
.g-banner-preview{width:100%;height:90px;background:var(--surface-2);display:grid;place-items:center;overflow:hidden;margin-bottom:10px;color:var(--text);font-size:var(--fs-cap)}
.g-banner-preview img{width:100%;height:100%;object-fit:cover}
.g-file{position:relative;overflow:hidden;display:inline-flex;align-items:center;cursor:pointer}
.g-file input{position:absolute;inset:0;opacity:0;cursor:pointer}
.g-field{display:grid;gap:6px;margin-bottom:12px}
.g-field label{font-size:var(--fs-cap);color:var(--text)}
.g-field textarea{width:100%;color:var(--ink);padding:10px 12px;font:inherit;font-size:var(--fs-meta);resize:vertical}
.g-colors{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px;margin-bottom:12px}
.g-color-group{background:var(--surface-3, rgba(255,255,255,.03));padding:12px}
.g-swatches{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.g-swatch{width:26px;height:26px;border:0;border-radius:0;padding:0;cursor:pointer}
.g-clear{background:transparent;color:var(--text);font:inherit;font-size:var(--fs-cap);border:0;cursor:pointer;padding:2px 4px}
.error{color:var(--ink)}
.success{color:var(--ink)}
@media(max-width:760px){
  .g-banner{height:140px}
  .g-edit-grid,.g-colors{grid-template-columns:1fr}
}
</style>
