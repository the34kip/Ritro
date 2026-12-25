<script lang="ts">
  /**
   * /submit — mod upload panel (GameBanana style).
   *
   * Replaces the old «ارسال مطلب» article form and the separate upload tab. Signed-in
   * members of an approved upload group (or staff) add a mod with its game, name,
   * category tags, cover/banner/gallery pictures, download links and description.
   * The panel itself lives in $lib/components/ModUploadPanel.svelte.
   */
  import Seo from '$lib/components/Seo.svelte';
  import ModUploadPanel from '$lib/components/ModUploadPanel.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
</script>

<Seo
  title="افزودن مود | ریتروهاب"
  description="مود خودت را برای بازی های ریتروهاب ثبت کن: کاور، اسکرین شات، لینک دانلود و توضیحات؛ بعد از تأیید مدیر روی سایت و لانچر می آید."
  path="/submit"
  robots={ROBOTS_PRIVATE}
/>

<section class="page-wrap modnew-page">
  <header class="page-head">
    <span class="eyebrow">RITRO / MOD UPLOAD</span>
    <h1>افزودن مود</h1>
    <p class="lead">
      مود، فارسی ساز یا محتوای خودت را برای بازی های ریتروهاب ثبت کن. کاور، تصاویر، لینک های دانلود و توضیحات را
      همین جا وارد کن؛ بعد از تأیید مدیر، مود روی سایت و در لانچر نمایش داده می شود.
    </p>
  </header>

  <ModUploadPanel />
</section>

<style>
  .modnew-page{display:grid;gap:var(--s4);padding-bottom:60px}
  .modnew-page .page-head{display:grid;gap:6px}
  .modnew-page h1{font-family:var(--face-display,inherit);font-size:var(--fs-display,40px);margin:0;color:var(--ink,#fff)}
  .modnew-page .eyebrow{font-family:var(--face-display,inherit);font-size:var(--fs-cap,12px);letter-spacing:.08em;color:var(--w-56,#888)}
  .modnew-page .lead{margin:0;max-width:72ch;color:var(--w-72,#b5b5b5);font-size:var(--fs-meta,14px);line-height:1.9}
</style>
