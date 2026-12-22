<script lang="ts">
  /** The canonical listing page: one shared component, fed by the id loader. */
  import ListingPage from '$lib/components/ListingPage.svelte';
  import { rememberView } from '$lib/recent';
  let { data } = $props();

  // Release 116: remember this listing in the visitor's browser so the homepage can show
  // «اخیرا دیدی» next time. Browser-only and never sent to the server.
  $effect(() => {
    const listing = (data as any)?.listing;
    if (!listing?.slug || !listing?.url) return;
    rememberView({
      slug: String(listing.slug),
      title: String(listing.title ?? ''),
      cover: String(listing.cover ?? ''),
      kind: String(listing.kind ?? ''),
      kind_label: String(listing.kind_label ?? ''),
      url: String(listing.url)
    });
  });
</script>

<ListingPage {data} />
