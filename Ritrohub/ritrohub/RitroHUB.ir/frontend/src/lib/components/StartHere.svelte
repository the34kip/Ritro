<script lang="ts">
  /**
   * «از کجا شروع کنم» — the three-step start block (release 48).
   *
   * Full version: the homepage, above the first list, hidden once the visitor has any listing
   * in their library (feed.counts.library > 0) because by then they know the way. Compact
   * version: inside the empty states, so a visitor who lands on an empty search or an empty
   * category still sees what the site expects them to do next. Both link to /guides.
   */
  
  let { locale = 'fa', compact = false }: { locale?: 'fa' | 'en'; compact?: boolean } = $props();

  const STEPS_FA = [
    { title: 'یه دسته رو انتخاب کن', text: 'بازی، مود، فارسی ساز یا ابزار' },
    { title: 'یه مطلب رو باز کن', text: 'منبع، نسخه، حجم و سیستم مورد نیازش رو ببین' },
    { title: 'دانلود کن یا لینک خراب رو گزارش بده', text: 'فارسی ساز و مود مستقیم از ریترو؛ بازی از سایت منبع' },
  ];
  const STEPS_EN = [
    { title: 'Pick a category', text: 'Games, mods, Persian localizations or tools' },
    { title: 'Open a listing', text: 'Check the source site, version, size and requirements' },
    { title: 'Download, or report a broken link', text: 'Mods and localizations come from Ritro; games open on the source site' },
  ];
  let steps = $derived(locale === 'en' ? STEPS_EN : STEPS_FA);
  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');
</script>

{#if compact}
  <div class="start-here is-compact" role="note" aria-label={locale === 'en' ? 'How to start' : 'از کجا شروع کنم'}>
    <ol>
      {#each steps as step, index (step.title)}
        <li><span class="num">{fa(index + 1)}</span><span>{step.title}</span></li>
      {/each}
    </ol>
    <a class="guide-link" href="/guides">{locale === 'en' ? 'Full guide' : 'راهنمای کامل'}</a>
  </div>
{:else}
  <section class="start-here" aria-labelledby="start-here-title">
    <header class="start-head">
      <img loading="lazy" decoding="async" class="px-icon start-icon" src="/assets/icons/pixel/question.png" width="26" height="26" alt="" aria-hidden="true" style="image-rendering:pixelated" />
      <div>
        <span class="eyebrow">RITRO / START HERE</span>
        <h2 id="start-here-title">{locale === 'en' ? 'Where do I start?' : 'از کجا شروع کنم؟'}</h2>
      </div>
      <a class="guide-link" href="/guides">{locale === 'en' ? 'Full guide' : 'راهنمای کامل'} <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/arrow-left.png" width="14" height="14" alt="" aria-hidden="true" style="image-rendering:pixelated" /></a>
    </header>
    <ol class="start-steps">
      {#each steps as step, index (step.title)}
        <li>
          <span class="num">{fa(index + 1)}</span>
          <div>
            <strong>{step.title}</strong>
            <span>{step.text}</span>
          </div>
        </li>
      {/each}
    </ol>
  </section>
{/if}

<style>
  .start-here{
    border:0;border-radius:0;
    background-color:var(--surface-3);        padding:var(--s4);
  }
  .start-head{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap;margin-bottom:var(--s3)}
  .start-icon{flex:none;opacity:.9}
  .start-head .eyebrow{display:block;font-family:var(--face-display);font-weight:700;font-size:var(--fs-cap);letter-spacing:.14em;color:var(--w-38)}
  .start-head h2{margin:2px 0 0;font-family:var(--face-display);font-size:var(--fs-h2);font-weight:800;line-height:1.3}
  .guide-link{
    margin-inline-start:auto;display:inline-flex;align-items:center;gap:5px;flex:none;
    min-height:34px;padding:0 12px;border:0;border-radius:0;
    font-size:var(--fs-cap);color:var(--ink);white-space:nowrap;
  }
  .guide-link:hover{background:var(--surface-2)}
  .start-steps{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--s3)}
  .start-steps li{display:flex;align-items:flex-start;gap:10px;min-width:0}
  .num{
    flex:none;display:inline-grid;place-items:center;min-width:30px;height:30px;padding:0 6px;
    background:var(--accent,var(--ink));color:var(--accent-ink,var(--paper));border-radius:0;
    font-family:var(--face-display);font-weight:800;font-size:var(--fs-body);line-height:1;
    font-variant-numeric:tabular-nums;
  }
  .start-steps strong{display:block;font-size:var(--fs-meta);font-weight:700;line-height:1.6;color:var(--ink)}
  .start-steps span:not(.num){display:block;font-size:var(--fs-cap);line-height:1.7;color:var(--w-56)}

  .is-compact{
    display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap;
    padding:10px 12px;margin-top:var(--s3);
  }
  .is-compact ol{list-style:none;margin:0;padding:0;display:flex;align-items:center;gap:6px 14px;flex-wrap:wrap;flex:1;min-width:0}
  .is-compact li{display:inline-flex;align-items:center;gap:6px;font-size:var(--fs-cap);color:var(--w-72);line-height:1.6}
  .is-compact .num{min-width:22px;height:22px;font-size:var(--fs-cap)}
  .is-compact .guide-link{margin-inline-start:0;min-height:30px;padding:0 10px}

  @media(max-width:860px){
    .start-steps{grid-template-columns:1fr;gap:10px}
  }
  @media (hover:none) and (pointer:coarse){
    .start-here{padding:12px;border-radius:0}
    .start-head h2{font-size:var(--fs-h2)}
    .start-steps strong{font-size:var(--fs-body)}
    .start-steps span:not(.num){font-size:var(--fs-meta)}
    .guide-link{min-height:40px;font-size:var(--fs-meta);border-radius:0}
    .is-compact{padding:10px 12px}
    .is-compact li{font-size:var(--fs-meta)}
    .num{min-width:28px;height:28px;font-size:var(--fs-meta)}
  }
</style>
