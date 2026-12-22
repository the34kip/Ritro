<script lang="ts">
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  /**
   * /account/library — «کتابخانهٔ من», the account's library: every listing it saved.
   *
   * The list comes from GET /api/account/library as ready cards (cover, kind, source logo,
   * title, its own star rating). The bookmark on each card takes the item out again, and the
   * same SaveButton the rest of the site uses is the only place that artwork lives.
   * /account/favourites permanently redirects here (see that route's +server.ts).
   */
  import { onMount } from 'svelte';
  import { api, type LibraryItem } from '$lib/api';
  import SteamList from '$lib/components/SteamList.svelte';
  import StartHere from '$lib/components/StartHere.svelte';
  
  let { data } = $props();
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  let items = $state<LibraryItem[]>(data.items ?? []);
  let total = $state(Number(data.total ?? items.length));
  let error = $state('');
  let busy = $state<string>('');
  const fa = (value: number) => Number(value || 0).toLocaleString('fa-IR');

  onMount(() => {
    if (!data.signedIn) error = 'برای دیدن کتابخانه‌ات وارد شو';
  });

  async function remove(slug: string) {
    if (busy) return;
    busy = slug;
    error = '';
    try {
      await api(`/api/downloads/${encodeURIComponent(slug)}/library`, { method: 'POST' });
      items = items.filter((item) => item.slug !== slug);
      total = Math.max(0, total - 1);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'از کتابخانه برداشته نشد؛ یه بار دیگه بزن';
    } finally {
      busy = '';
    }
  }
</script>

<Seo
  title="کتابخانهٔ من | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست‌وجو نمی‌آید."
  path="/account/library"
  robots={ROBOTS_PRIVATE}
/>



<section class="page-wrap library-page">
  <header class="page-head">
    <span class="eyebrow">RITRO / LIBRARY</span>
    <h1>{locale === 'en' ? 'My library' : 'کتابخانهٔ من'}</h1>
    <p class="lead">
      {locale === 'en'
        ? 'Your library: every listing you saved with the bookmark, newest first. Unsaving one removes it from here too.'
        : 'کتابخانهٔ تو: هر مطلبی که با نشانک ذخیره کردی، تازه‌ترین اول. از کتابخانه برش داری، از این فهرست هم می‌ره.'}
    </p>
  </header>

  {#if error}<p class="error" role="alert">{error}</p>{/if}

  {#if items.length}
    <p class="muted count">{fa(total)} {locale === 'en' ? 'saved' : 'مورد تو کتابخانه'}</p>
    <SteamList {items} {locale} saved={Object.fromEntries((items as any[]).map((item) => [item.slug, true]))}
               {signedIn} onToggle={(slug) => remove(slug)} />
  {:else if !error}
    <div class="empty-state ic-bookmark">
      <p>
        {locale === 'en'
          ? 'Nothing saved yet. Open a listing and press the bookmark to keep it in your library.'
          : 'کتابخانه‌ات خالیه؛ یه مطلب رو باز کن و نشانک بزن تا این‌جا بمونه.'}
      </p>
      <a class="btn" href="/downloads">دیدن دانلود‌ها</a>
    </div>
    <StartHere compact {locale} />
  {/if}
</section>

<style>
  .library-page{display:grid;gap:var(--s4)}
  .count{font-size:var(--fs-cap);margin:0}
</style>
