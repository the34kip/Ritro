<script lang="ts">
  /**
   * The pixel star beside a name: staff role colours as before, and release 78 adds the
   * Pro star in olive accent. A Pro account's star is olive (even for staff) and the
   * non-pro star keeps its current role colour.
   */
  let { role = '', pro = false, size = 14 }: { role?: string; pro?: boolean; size?: number } = $props();
  const LABELS: Record<string, string> = { owner: 'مالک', admin: 'مدیر', content_admin: 'مدیر محتوا' };
  const KEYS: Record<string, string> = { owner: 'owner', admin: 'admin', content_admin: 'content' };
  let key = $derived(pro ? 'pro' : (KEYS[String(role || '')] ?? ''));
  let label = $derived(pro ? 'پرو' : (LABELS[String(role || '')] ?? ''));
</script>

{#if key}
  <span class={`role-star role-${key}`} style={`--role-size:${size}px`} role="img"
        aria-label={`${label} ریتروهاب`} title={label}></span>
{/if}

<style>
  .role-star{
    display:inline-block;width:var(--role-size,14px);height:var(--role-size,14px);flex:none;
    vertical-align:-2px;margin-inline-start:4px;
    background-color:currentColor;
    -webkit-mask:url('/assets/icons/pixel/star.png') center/contain no-repeat;
    mask:url('/assets/icons/pixel/star.png') center/contain no-repeat;
    image-rendering:pixelated;
  }
  .role-owner{color:var(--role-owner)}
  .role-admin{color:var(--role-admin)}
  .role-content{color:var(--role-content)}
  .role-pro{color:var(--accent)}
</style>
