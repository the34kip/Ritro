<script lang="ts">
  /** The small «پرو» marker shown beside a Pro account's name (release 78). */
  let { size = 'sm' }: { size?: 'sm' | 'md' } = $props();
</script>

<span class="pro-badge" class:pro-badge-md={size === 'md'} title="حساب پرو">پرو</span>

<style>
  .pro-badge{
    display:inline-flex;align-items:center;justify-content:center;flex:none;
    background:var(--accent);color:var(--accent-ink,var(--paper));border:0;border-radius:0;
    font-family:var(--face-display,Tahoma),sans-serif;font-weight:800;
    font-size:var(--fs-cap);line-height:1;padding:2px 5px;vertical-align:middle;
    margin-inline-start:5px;
  }
  .pro-badge-md{font-size:var(--fs-cap);padding:3px 6px}
</style>
