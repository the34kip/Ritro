<script lang="ts">
  /**
   * The small «این ماد برای بازیِ … است» block: the game's own square cover (or the
   * monogram tile the site already uses), its name next to it, and a link to the game's
   * page. Quiet and flat: one hairline frame, no colour of its own, never wider than one
   * line of meta. `prominent` is the list version the owner asked for: the name sits under
   * the mod's cover in a stronger weight so the parent game reads at once.
   */
  import { initialFor, toneFor } from '$lib/placeholders';

  let {
    game = null,
    size = 44,
    prominent = false,
    prefix = '',
    suffix = ''
  }: {
    game?: { id?: number; title?: string; cover?: string; url?: string; slug?: string } | null;
    size?: number;
    prominent?: boolean;
    prefix?: string;
    suffix?: string;
  } = $props();

  let coverOk = $state(true);
  let title = $derived(String(game?.title ?? '').trim());
  let href = $derived(String(game?.url || (game?.slug ? `/downloads/${game.slug}` : '') || '#'));
  let hasLink = $derived(Boolean(game?.url || game?.slug));
</script>

{#if game && title}
  <div class="game-tag" class:is-prominent={prominent}>
    {#if hasLink}
      <a class="game-link" href={href} title={`صفحهٔ بازی «${title}»`}>
        <span class="game-tile" style={`--tone:${toneFor(title)};--tile:${size}px`}>
          {#if game.cover && coverOk}
            <img src={game.cover} alt="" width={size} height={size} loading="lazy" decoding="async" onerror={() => (coverOk = false)} />
          {:else}
            <span class="game-initial" aria-hidden="true">{initialFor(title)}</span>
          {/if}
        </span>
        {#if prefix}<span class="game-prefix">{prefix}</span>{/if}
        <span class="game-name"><bdi dir="auto">{title}</bdi></span>
        {#if suffix}<span class="game-suffix">{suffix}</span>{/if}
      </a>
    {:else}
      <span class="game-link">
        <span class="game-tile" style={`--tone:${toneFor(title)};--tile:${size}px`}>
          <span class="game-initial" aria-hidden="true">{initialFor(title)}</span>
        </span>
        {#if prefix}<span class="game-prefix">{prefix}</span>{/if}
        <span class="game-name"><bdi dir="auto">{title}</bdi></span>
      </span>
    {/if}
  </div>
{/if}

<style>
  .game-tag{min-width:0}
  .game-link{display:inline-flex;align-items:center;gap:8px;min-width:0;max-width:100%;color:inherit;text-decoration:none}
  .game-link:hover .game-name{color:var(--accent,var(--ink))}
  .game-tile{
    width:var(--tile,44px);height:var(--tile,44px);flex:none;border-radius:0;overflow:hidden;
    border:0;background:var(--tone, var(--bone));display:grid;place-items:center;
  }
  .game-tile img{width:100%;height:100%;object-fit:contain;background:var(--surface-2);display:block}
  .game-initial{font-family:var(--face-display);font-weight:800;font-size:var(--fs-body);color:var(--ink);line-height:1}
  .game-name{font-size:var(--fs-cap);font-weight:600;color:var(--w-72);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
  .game-prefix,.game-suffix{font-size:var(--fs-cap);color:var(--w-56);white-space:nowrap;flex:none}
  .is-prominent .game-name{font-weight:800;color:var(--ink);font-size:var(--fs-cap)}
</style>
