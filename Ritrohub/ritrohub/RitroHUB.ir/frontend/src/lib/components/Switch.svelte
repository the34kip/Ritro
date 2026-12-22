<script lang="ts">
  /**
   * The shared monochrome switch (from ritrohub/switch-animation.css): a real checkbox with
   * role="switch" and aria-checked, an 18px knob that slides with a slight overshoot and
   * shrinks while pressed, a quiet ripple on the track on each toggle. Logical properties
   * mirror it in RTL automatically. prefers-reduced-motion: no slide, no ripple, no press
   * scale — plain colour fade.
   *
   * When a visible label is given the whole row is the click target; otherwise pass an
   * ariaLabel for assistive tech.
   */
  let {
    checked = $bindable(false),
    label = '',
    ariaLabel = '',
    disabled = false,
    id = '',
    onchange = null as ((value: boolean) => void) | null,
    size = 'normal' as 'normal' | 'small'
  } = $props();

  let inputEl = $state<HTMLInputElement | null>(null);
  let trackEl = $state<HTMLSpanElement | null>(null);

  function handleChange() {
    const value = Boolean(inputEl?.checked);
    checked = value;
    inputEl?.setAttribute('aria-checked', value ? 'true' : 'false');
    onchange?.(value);
    const track = trackEl;
    if (track) {
      track.classList.remove('is-rippling');
      // Force a reflow so the ripple animation restarts on a rapid toggle.
      void track.offsetWidth;
      track.classList.add('is-rippling');
    }
  }

  $effect(() => {
    inputEl?.setAttribute('aria-checked', checked ? 'true' : 'false');
  });
</script>

{#if label}
  <label class="sw-row" class:small={size === 'small'}>
    <span class="sw-label">{label}</span>
    <span class="sw">
      <input bind:this={inputEl} type="checkbox" role="switch" aria-checked={checked ? 'true' : 'false'}
             {id} {disabled} checked={checked} onchange={handleChange} />
      <span class="sw-track" bind:this={trackEl}><span class="sw-knob"></span></span>
    </span>
  </label>
{:else}
  <label class="sw" class:small={size === 'small'}>
    <input bind:this={inputEl} type="checkbox" role="switch" aria-checked={checked ? 'true' : 'false'}
           {id} {disabled} aria-label={ariaLabel} checked={checked} onchange={handleChange} />
    <span class="sw-track" bind:this={trackEl}><span class="sw-knob"></span></span>
  </label>
{/if}

<style>
  /* Pixel-square switch: an outlined track with a solid knob that slides across; the
     global square-corner reset applies here too, so the state reads from the knob's
     position and the border, never from a filled bar. */
  .sw{
    position:relative;display:inline-block;width:44px;height:24px;min-height:0;flex:none;cursor:pointer;
    vertical-align:middle;-webkit-tap-highlight-color:transparent;
  }
  .sw.small{width:36px;height:20px}
  .sw input{
    position:absolute;inset:0;width:100%;height:100%;min-height:0;margin:0;padding:0;border:0;
    opacity:0;cursor:pointer;z-index:2;background:transparent;
  }
  .sw input:focus-visible{outline:none}
  .sw input:disabled{cursor:not-allowed}
  .sw-track{
    position:absolute;inset:0;z-index:1;border:0;border-radius:0;overflow:hidden;pointer-events:none;
    background:var(--surface-3);
    transition:background-color 180ms ease;
  }
  .sw-knob{
    position:absolute;top:5px;inset-inline-start:5px;width:12px;height:12px;border-radius:0;z-index:1;
    background:var(--w-56);
    transition:
      inset-inline-start 220ms cubic-bezier(0.34,1.56,0.64,1),
      background-color 180ms ease,
      transform 120ms ease;
  }
  .sw.small .sw-knob{top:4px;inset-inline-start:4px;width:10px;height:10px}
  .sw input:checked + .sw-track{background:var(--accent,var(--ink));--sw-ripple:var(--k-56)}
  .sw input:checked + .sw-track .sw-knob{inset-inline-start:calc(100% - 17px);background:var(--accent-ink,var(--paper))}
  .sw.small input:checked + .sw-track .sw-knob{inset-inline-start:calc(100% - 14px)}
  .sw:active .sw-knob{transform:scale(.9)}
  .sw input:focus-visible + .sw-track{outline:2px solid var(--ink);outline-offset:2px}
  .sw input:disabled + .sw-track{opacity:.4}
  .sw-track::after{
    content:"";position:absolute;top:50%;left:50%;width:10px;height:10px;margin:-5px 0 0 -5px;
    z-index:0;border-radius:0;background:var(--sw-ripple,var(--w-24));
    opacity:0;transform:scale(.3);pointer-events:none;
  }
  .sw-track.is-rippling::after{animation:sw-ripple 420ms ease-out}
  @keyframes sw-ripple{0%{opacity:.9;transform:scale(.3)}100%{opacity:0;transform:scale(6)}}
  .sw-row{display:inline-flex;align-items:center;gap:10px;cursor:pointer;font:inherit;color:inherit}
  .sw-row .sw-label{font-size:var(--fs-cap);color:var(--w-72);line-height:1.5}
  @media (prefers-reduced-motion: reduce){
    .sw-track{transition:background-color 180ms ease}
    .sw-knob{transition:background-color 180ms ease,opacity 180ms ease}
    .sw:active .sw-knob{transform:none}
    .sw-track.is-rippling::after{animation:none}
  }
</style>
