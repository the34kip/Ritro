<script lang="ts">
  /**
   * The one pager every admin list uses: «قبلی / بعدی» and «صفحهٔ ۲ از ۷».
   *
   * The server does the paging; this component only asks the page for another page number.
   * It is plain monochrome type and spacing — no accent bars, no glow, no colour.
   */
  let {
    page,
    pages,
    total = 0,
    perPage = 30,
    onpage
  }: {
    page: number;
    pages: number;
    total?: number;
    perPage?: number;
    onpage: (page: number) => void;
  } = $props();

  const faNum = (value: number) => Number(value || 0).toLocaleString('fa-IR');
  const safePages = $derived(Math.max(1, Number(pages || 1)));
  const safePage = $derived(Math.min(safePages, Math.max(1, Number(page || 1))));
</script>

{#if total > 0 || safePages > 1}
  <nav class="pager" aria-label="صفحه‌بندی">
    <button class="btn secondary small" type="button" disabled={safePage <= 1}
            onclick={() => onpage(safePage - 1)}>قبلی</button>
    <span class="pager-state" aria-live="polite">
      صفحهٔ {faNum(safePage)} از {faNum(safePages)}
      {#if total > 0}<small>· {faNum(total)} ردیف</small>{/if}
    </span>
    <button class="btn secondary small" type="button" disabled={safePage >= safePages}
            onclick={() => onpage(safePage + 1)}>بعدی</button>
  </nav>
{/if}

<style>
  .pager{display:flex;align-items:center;justify-content:center;gap:var(--s3);flex-wrap:wrap;margin-top:var(--s3);padding-top:var(--s3);border-top:0}
  .pager-state{font-size:var(--fs-cap);color:var(--w-72);font-variant-numeric:tabular-nums;font-feature-settings:'tnum' 1,'lnum' 1}
  .pager-state small{color:var(--w-56);font-size:var(--fs-cap)}
  .pager .btn{min-width:72px}
</style>
