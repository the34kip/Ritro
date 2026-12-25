<script lang="ts">
  /**
   * Release 116: «اخیرا دیدی» — the listings this visitor opened lately, from their own
   * browser (lib/recent). Nothing is drawn before the first view, so the homepage stays
   * exactly as before for a fresh visitor.
   */
  import { onMount } from 'svelte';
  import SteamRow from '$lib/components/SteamRow.svelte';
  import type { FeedCard } from '$lib/api';
  import { getRecentViews, clearRecentViews, type RecentView } from '$lib/recent';

  let {
    saved = {},
    signedIn = false,
    onToggle = null as ((slug: string) => void) | null,
    locale = 'fa'
  } = $props();

  let views = $state<RecentView[]>([]);
  onMount(() => {
    views = getRecentViews();
  });

  let cards = $derived(
    views.map(
      (view) =>
        ({
          id: view.slug,
          slug: view.slug,
          title: view.title,
          cover: view.cover,
          kind: view.kind,
          kind_label: view.kind_label,
          url: view.url
        }) as unknown as FeedCard
    )
  );

  function clearAll() {
    clearRecentViews();
    views = [];
  }
</script>

{#if cards.length}
  <div class="recent-views">
    <SteamRow
      id="recent-views"
      eyebrow="RECENT"
      title={locale === 'en' ? 'Recently viewed' : 'اخیرا دیدی'}
      items={cards}
      {saved}
      {signedIn}
      {onToggle}
      {locale}
    />
    <button class="recent-clear" type="button" onclick={clearAll}>
      {locale === 'en' ? 'Clear history' : 'پاک کردن تاریخچه'}
    </button>
  </div>
{/if}

<style>
  .recent-views{display:grid;gap:4px;min-width:0}
  .recent-clear{justify-self:start;margin-inline-start:var(--s1);background:none;color:var(--w-56);font-size:var(--fs-cap);padding:2px 4px;cursor:pointer}
  .recent-clear:hover{color:var(--accent)}
  .recent-clear:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
</style>
