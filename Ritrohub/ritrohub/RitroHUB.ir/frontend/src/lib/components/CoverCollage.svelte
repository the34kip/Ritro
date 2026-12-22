<script lang="ts">
  /**
   * Live cover-collage backdrop for category tiles (owner 22:17-22:19).
   * Takes the current covers of the tile's own content (a genre's games, mods, فارسی‌سازها…)
   * and lays them as slanted strips over the tile, tinted dark so the label stays readable.
   * Nothing is a static image: the arrangement comes from the covers list itself, so it
   * rearranges whenever the site's content changes.
   */
  let {
    covers = [] as string[],
    seed = '',
    cols = 4,
    rows = 4
  }: {
    covers?: string[];
    seed?: string;
    cols?: number;
    rows?: number;
  } = $props();

  function hash(value: string): number {
    let h = 2166136261;
    for (let i = 0; i < value.length; i += 1) {
      h ^= value.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }

  let list = $derived.by(() => {
    const out: string[] = [];
    const seen = new Set<string>();
    for (const raw of Array.isArray(covers) ? covers : []) {
      const src = String(raw ?? '').trim();
      if (!src || seen.has(src)) continue;
      seen.add(src);
      out.push(src);
    }
    return out.slice(0, 24);
  });

  let layout = $derived.by(() => {
    const c = Math.max(2, Math.min(8, Math.round(Number(cols) || 4)));
    const r = Math.max(2, Math.min(8, Math.round(Number(rows) || 4)));
    const total = c * r;
    if (!list.length) {
      return { cells: [] as { src: string; shift: number }[], hue: 220, cols: c, rows: r };
    }
    const key = `${seed}|${list.join('|')}`;
    const h = hash(key);
    const start = h % list.length;
    const cells = Array.from({ length: total }, (_, i) => ({
      // cycle from a content-derived start so the pattern rearranges
      // whenever the category's covers change
      src: list[(start + i) % list.length],
      shift: ((h >>> ((i % 16) + 1)) & 1 ? 1 : -1) * (5 + ((i * 7) % 7))
    }));
    const hue = hash(`hue:${seed}`) % 360;
    return { cells, hue, cols: c, rows: r };
  });
</script>

<span
  class="collage"
  aria-hidden="true"
  style={`--cc-cols:${layout.cols}; --cc-rows:${layout.rows}; --cc-hue:${layout.hue}`}
>
  {#if layout.cells.length}
    <span class="collage-plane">
      {#each layout.cells as cell, i (i)}
        <span class="collage-cell" style={`--shift:${cell.shift}px`}>
          <img src={cell.src} alt="" loading="lazy" decoding="async" draggable="false" />
        </span>
      {/each}
    </span>
  {/if}
  <span class="collage-tint"></span>
</span>

<style>
  .collage {
    position: absolute;
    inset: 0;
    display: block;
    overflow: hidden;
    background: var(--surface-3, #121212);
    pointer-events: none;
  }
  .collage-plane {
    position: absolute;
    left: 50%;
    top: 50%;
    width: 200%;
    height: 220%;
    display: grid;
    grid-template-columns: repeat(var(--cc-cols, 4), minmax(0, 1fr));
    grid-template-rows: repeat(var(--cc-rows, 4), minmax(0, 1fr));
    gap: 5px;
    transform: translate(-50%, -50%) rotate(-24deg);
    transform-origin: center;
    transition: transform 280ms var(--ease-out, cubic-bezier(.22, .61, .36, 1)), filter .2s ease;
  }
  .collage-cell {
    position: relative;
    display: block;
    min-width: 0;
    min-height: 0;
    overflow: hidden;
    background: #0b0b0b;
    transform: translateY(var(--shift, 0px));
  }
  .collage .collage-cell > img {
    position: absolute;
    inset: 0;
    display: block;
    width: 100%;
    height: 100%;
    max-width: none;
    object-fit: cover;
    object-position: center;
    filter: saturate(.9) brightness(.84);
    transition: filter .2s ease;
  }
  .collage-tint {
    position: absolute;
    inset: 0;
    display: block;
    background:
      linear-gradient(180deg, hsl(var(--cc-hue, 220) 34% 32% / .42), hsl(var(--cc-hue, 220) 30% 10% / .66)),
      linear-gradient(180deg, rgba(0, 0, 0, .16), rgba(0, 0, 0, .46));
  }
</style>
