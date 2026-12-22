<script lang="ts">
  /**
   * The old address of a listing (/downloads/<slug>).
   *
   * It no longer draws anything: `+page.ts` answers it with a 301 to the canonical
   * /<title-slug>/<Kind>/<id>, so a bookmark, a cached link or a link someone pasted a year
   * ago lands on the right page without a dead end. This file exists only so the route has a
   * component to hand SvelteKit while the redirect happens.
   */
  import ListingPage from '$lib/components/ListingPage.svelte';
  let { data } = $props();
</script>

<ListingPage {data} />
