<script lang="ts">
  /**
   * Release 104: one ad tile for both discovery rows (portrait) and the list
   * (row). Square, borderless, labelled «تبلیغ», and its link is sponsored.
   */
  import type { AdSlot } from '$lib/ads';

  let { ad, variant = 'portrait', locale = 'fa' }: {
    ad: AdSlot;
    variant?: 'portrait' | 'row';
    locale?: 'fa' | 'en';
  } = $props();

  let src = $derived(String(ad.image_url ?? '').trim());
</script>

{#if variant === 'row'}
  <svelte:element this={ad.url ? 'a' : 'div'} class="lrow lrow-ad"
    href={ad.url || undefined}
    target={ad.url ? '_blank' : undefined}
    rel={ad.url ? 'sponsored nofollow noopener noreferrer' : undefined}
    aria-label={ad.title || (locale === 'en' ? 'Ad' : 'تبلیغ')}>
    <span class="ad-label">{locale === 'en' ? 'Ad' : 'تبلیغ'}</span>
    {#if src}
      <span class="lrow-ad-media"><img src={src} alt={ad.title || ''} loading="lazy" decoding="async" /></span>
    {:else}
      <span class="lrow-ad-text">
        {#if ad.title}<strong>{ad.title}</strong>{/if}
        {#if ad.text}<small>{ad.text}</small>{/if}
      </span>
    {/if}
  </svelte:element>
{:else}
  <article class="ptile">
    <svelte:element this={ad.url ? 'a' : 'div'} class="ptile-ad-link"
      href={ad.url || undefined}
      target={ad.url ? '_blank' : undefined}
      rel={ad.url ? 'sponsored nofollow noopener noreferrer' : undefined}
      aria-label={ad.title || (locale === 'en' ? 'Ad' : 'تبلیغ')}>
      <span class="ptile-ad-label">{locale === 'en' ? 'Ad' : 'تبلیغ'}</span>
      {#if src}
        <span class="ptile-ad-media"><img src={src} alt={ad.title || ''} loading="lazy" decoding="async" /></span>
      {:else}
        <span class="ptile-ad-text">
          {#if ad.title}<strong>{ad.title}</strong>{/if}
          {#if ad.text}<small>{ad.text}</small>{/if}
        </span>
      {/if}
    </svelte:element>
  </article>
{/if}
