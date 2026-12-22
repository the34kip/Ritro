<script lang="ts">
  /** /collections/<slug> — release 110: one user collection with its approved listings. */
  import Seo from '$lib/components/Seo.svelte';
  import PortraitTile from '$lib/components/PortraitTile.svelte';
  import { breadcrumbLd } from '$lib/seo';

  let { data } = $props();
  let collection = $derived<any>(data.collection ?? {});
  let items = $derived<any[]>(Array.isArray(collection.items) ? collection.items : []);
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');
</script>

<Seo
  title={`${collection.name || 'مجموعه'} | مجموعه‌های ریتروهاب`}
  description={collection.description || `مجموعهٔ «${collection.name || ''}» با ${fa(Number(collection.items_count || 0))} آیتم تأییدشده در ریتروهاب.`}
  path={`/collections/${collection.slug ?? ''}`}
  jsonld={breadcrumbLd([
    { name: 'مجموعه‌ها', path: '/collections' },
    { name: collection.name || 'مجموعه', path: `/collections/${collection.slug ?? ''}` }
  ])}
  {locale}
/>

<section class="page-wrap collection-page">
  <header class="col-head">
    <span class="eyebrow">COLLECTION</span>
    <h1><bdi dir="auto">{collection.name}</bdi></h1>
    {#if collection.description}<p class="lead" dir="auto">{collection.description}</p>{/if}
    <p class="col-meta muted">
      {fa(Number(collection.items_count ?? items.length))} آیتم تأییدشده
      {#if collection.owner?.username}
        · سازنده:
        <a class="link" href={collection.owner.url || `/creator/${encodeURIComponent(collection.owner.username)}`}>
          <bdi dir="auto">{collection.owner.display_name || collection.owner.username}</bdi>
        </a>
      {/if}
      {#if collection.is_owner} · <a class="link" href="/collections#create">مدیریت مجموعه‌ها</a>{/if}
    </p>
  </header>

  {#if items.length}
    <div class="col-grid">
      {#each items as item, index (item.id ?? index)}
        <PortraitTile card={item} index={index} signedIn={Boolean(data.signedIn)} {locale} />
      {/each}
    </div>
  {:else}
    <p class="muted empty-col">این مجموعه هنوز آیتم تأییدشده‌ای نداره.</p>
  {/if}

  <p class="col-back"><a class="btn secondary" href="/collections">همهٔ مجموعه‌ها</a></p>
</section>

<style>
  .collection-page{display:grid;gap:var(--s4);padding-bottom:64px}
  .col-head{display:grid;gap:var(--s2);padding:var(--s4);background:var(--surface-2)}
  .col-head h1{margin:0}
  .col-meta{margin:0;font-size:var(--fs-cap)}
  .col-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:var(--s3)}
  .empty-col{padding:var(--s4);background:var(--surface-2)}
  .col-back{margin:var(--s3) 0 0}
</style>
