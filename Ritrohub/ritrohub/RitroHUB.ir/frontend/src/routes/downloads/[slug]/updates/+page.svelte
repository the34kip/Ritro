<script lang="ts">
  /** The old patch-feed address: kept working, drawn by the one shared component. */
  import ListingUpdates from '$lib/components/ListingUpdates.svelte';
  let { data } = $props();
</script>

<ListingUpdates {data} />
