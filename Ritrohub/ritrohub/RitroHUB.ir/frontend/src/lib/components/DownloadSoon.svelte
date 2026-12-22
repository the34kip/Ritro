<script lang="ts">
  /**
   * «فایل به زودی آماده میشود» — the calm placeholder a signed-in visitor sees when a
   * hosted download is not uploaded yet or the download server is not configured
   * (release 77). Pure black, square, borderless, no radius, no shadow; one accent button.
   * The image lives at /assets/placeholder-download.png (and .webp).
   */
  let { open = $bindable(false) }: { open?: boolean } = $props();

  function close() {
    open = false;
  }

  function onKeydown(event: KeyboardEvent) {
    if (open && event.key === 'Escape') close();
  }
</script>

<svelte:window onkeydown={onKeydown} />

{#if open}
  <div class="soon-backdrop" role="presentation"
       onclick={(event) => { if (event.target === event.currentTarget) close(); }}>
    <div class="soon-panel" role="dialog" aria-modal="true" aria-label="فایل به زودی آماده میشود">
      <picture>
        <source srcset="/assets/placeholder-download.webp" type="image/webp" />
        <img src="/assets/placeholder-download.png" alt="فایل به زودی آماده میشود"
             width="800" height="450" loading="lazy" decoding="async" />
      </picture>
      <button class="soon-ok" type="button" onclick={close}>باشه</button>
    </div>
  </div>
{/if}

<style>
  .soon-backdrop{
    position:fixed;inset:0;z-index:200;display:grid;place-items:center;
    background:var(--k-56);padding:16px;
  }
  .soon-panel{
    width:min(92vw,520px);display:grid;gap:12px;justify-items:stretch;
    background:var(--paper);border:0;border-radius:0;padding:0;
  }
  .soon-panel picture{display:block;width:100%;background:var(--paper)}
  .soon-panel img{display:block;width:100%;height:auto;background:var(--paper);border:0;border-radius:0}
  .soon-ok{
    width:100%;min-height:44px;padding:0 18px;border:0;border-radius:0;
    background:var(--accent,var(--ink));color:var(--accent-ink,var(--paper));font:inherit;font-weight:700;font-size:var(--fs-meta);
    cursor:pointer;
  }
  .soon-ok:hover,.soon-ok:focus-visible{filter:brightness(1.12)}
  .soon-ok:focus-visible{outline:2px solid var(--accent,var(--ink));outline-offset:2px}
</style>
