<script lang="ts">
  /** The canonical patch-feed page: one shared component. */
  import ListingUpdates from '$lib/components/ListingUpdates.svelte';
  let { data } = $props();
</script>

<ListingUpdates {data} />
