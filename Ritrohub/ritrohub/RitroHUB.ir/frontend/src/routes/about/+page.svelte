<script lang="ts">
  /**
   * /about — what Ritro is, said once and plainly: a search directory between game sites, not
   * a host. Everything here is either the site's own behaviour (which the rest of the code
   * proves) or a value the owner typed into /admin/identity: the Telegram channel, an optional
   * support link and an optional contact address.
   *
   * The three link fields come from `content.links`. An empty field hides its block; nothing
   * here invents a handle, an email or a founder. No dates, no team names, no counts: the
   * package holds none of them, so none is written.
   *
   * §1 says what the site is (the one paragraph the meta description is cut from), §2 what is
   * and is not here, §3 who publishes, §4 the channel, §5 takedown and copyright, §6 the real
   * questions. The title and description stay in written Persian on purpose: search reads them.
   */
  import Seo from '$lib/components/Seo.svelte';
  import { defaultSiteContent, siteLinks, telegramHandle, BALE_CHANNEL_URL, BALE_CHANNEL_NAME, BALE_CHANNEL_TITLE, type SiteContent } from '$lib/api';
  import { aboutPageLd, breadcrumbLd } from '$lib/seo';

  let { data } = $props();
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  let content: SiteContent = $derived(data.siteContent ?? defaultSiteContent);
  let links = $derived(siteLinks(content));
  let handle = $derived(telegramHandle(links.telegram));
  let supportUrl = $derived(content.donation?.enabled && content.donation?.url ? content.donation.url : '');
  /** Where a takedown request can actually go, in the order the block writes them. */
  let hasContact = $derived(Boolean(links.contactEmail || links.telegram));

  const TITLE_FA = 'دربارهٔ ریتروهاب — جست وجوگر بین سایت های بازی، مود و فارسی ساز';
  const DESC_FA =
    'ریتروهاب یه فهرست از بازی، مود و فارسی سازه: فارسی سازها و مودها روی سرور دانلود خود ریتروهاب آپلود می شن و مستقیم از همین جا دانلود می شن؛ بازی ها هنوز روی سایت منبع خودشون می مونن و لینک شون همون سایت رو باز می کنه';

  const FAQ = [
    {
      q: 'چرا دانلود بازی از یه سایت دیگه باز می شه؟',
      a: 'فارسی سازها و مودها روی سرور دانلود خود ریتروهاب هستن و از همین جا دانلود می شن. بازی ها هنوز روی سایت منبع خودشون می مونن، برای همین دکمهٔ دانلود بازی همون سایت رو باز می کنه؛ صفحهٔ سایت اصلی، با اطلاعات خودش'
    },
    {
      q: 'لینک خرابه؛ چطور گزارش بدم؟',
      a: 'از فرم گزارش بگو کدوم مطلب و کدوم لینک. گزارش ها خونده می شن و لینک عوض یا مطلب برش داشته می شه'
    },
    {
      q: 'نسخهٔ موبایل چرا جدا است؟',
      a: 'چون ساخت و لینکش با نسخهٔ PC فرق داره: حجم، فرمت و رمز فایل خودش رو داره. هر نسخه ردیف و لینک خودش رو داره تا با هم قاطی نشن'
    },
    {
      q: 'خبر تازه ها رو از کجا ببینم؟',
      a: 'تازه ها اول تو کانال تلگرام ریتروهاب اعلام می شن و بعد تو صفحهٔ دانلودها، با ترتیب تازه ترین'
    },
    {
      q: 'چرا نمی تونم خودم مطلب بفرستم؟',
      a: 'چون کاتالوگ دستیه. هر مطلب رو تیم ریتروهاب پیدا می کنه، منبعش رو ثبت می کنه و بعد منتشر می کنه؛ برای همین هیچ حساب سازنده ای برای آپلود نداریم'
    }
  ];
</script>

<Seo
  title={TITLE_FA}
  description={DESC_FA}
  path="/about"
  {locale}
  jsonld={[
    aboutPageLd({
      ...content.brand,
      ...(links.telegram ? { sameAs: [links.telegram] } : {}),
      ...(links.contactEmail ? { email: links.contactEmail } : {})
    }),
    breadcrumbLd([{ name: 'دربارهٔ ریتروهاب', path: '/about' }])
  ]}
/>

<section class="page-wrap about-page">
  <nav class="crumbs" aria-label="مسیر صفحه">
    <a href="/">{locale === 'en' ? 'Home' : 'خانه'}</a>
    <span aria-hidden="true">›</span>
    <span aria-current="page">{locale === 'en' ? 'About' : 'دربارهٔ ریتروهاب'}</span>
  </nav>

  <header class="about-head">
    <span class="eyebrow">RITRO / ABOUT</span>
    <h1>ریتروهاب چیه و چیکار می کنه</h1>
    <p class="lead intro">
      فارسی سازها و مودها روی سرور دانلود خود ریتروهاب آپلود می شن، پس دانلودشون مستقیم از همین جاست؛
      بازی ها هنوز روی سایت منبع خودشون می مونن و دکمهٔ دانلودشون همون سایت رو باز می کنه. ریتروهاب
      اطلاعات بازی، مود و فارسی ساز رو یه جا جمع می کنه و روی هر صفحه با اسم و لوگوی منبع می گه
      که از کجا اومده. اگه تازه ای و می خوای بدونی مود و فارسی ساز چیه یا چه جوری نصب می شن،
      <a href="/guides">راهنما های ریتروهاب</a> رو بخون.
    </p>
  </header>

  <section class="about-block">
    <h2>چی اینجا هست، چی نیست</h2>
    <div class="split">
      <div>
        <h3>هست</h3>
        <ul>
          <li>بازی، مود و فارسی ساز، هر کدوم با یه صفحهٔ کامل</li>
          <li>نسخه های مختلف یه بازی کنار هم: PC، موبایل و DLCها، هر کدوم با لینک خودش</li>
          <li>حجم، فرمت، رمز فایل و سیستم مورد نیاز، همون طور که سایت منبع گفته</li>
          <li>تغییرات و نسخه های تازه، وقتی منبع ثبتشون کرده باشه</li>
          <li>برچسب، امتیاز و یه کتابخانهٔ شخصی برای چیز هایی که نگه می داری</li>
        </ul>
      </div>
      <div>
        <h3>نیست</h3>
        <ul>
          <li>میزبانی فایل بازی (فعلاً): فایل بازی روی سرور ریتروهاب نمی مونه و دانلودش به سایت منبع می ره</li>
          <li>حساب سازنده یا آپلود کاربر: کسی از بیرون مطلب منتشر نمی کنه</li>
          <li>فروشگاه، کیف پول یا اشتراک: هیچ پرداختی روی ریتروهاب انجام نمی شه</li>
          <li>آپلود فایل توسط کاربر: فقط تیم ریتروهاب فارسی ساز و مود رو روی سرور دانلود می ذاره</li>
        </ul>
      </div>
    </div>
  </section>

  <section class="about-block">
    <h2>چطور مطلب اضافه می شه</h2>
    <p>
      کاتالوگ دستیه. هر مطلب رو تیم ریتروهاب پیدا می کنه، لینکش رو باز می کنه، منبع و مشخصاتش رو
      ثبت می کنه و بعد منتشرش می کنه؛ لینکی که قبل از انتشار بررسی نشده، روی سایت نمی آد.
      اگه یه بازی یا مود دیدی که جاش خالیه یا لینکش عوض شده، از
      <a href="/support">فرم گزارش و پیشنهاد</a> بگو تا بررسی بشه.
    </p>
    <p>
      لینک یه مطلب خرابه؟ تو همون صفحهٔ مطلب، دکمهٔ «گزارش لینک خراب» هست؛ پیامت با اسم همون
      مطلب می رسه و لینک عوض یا مطلب برداشته می شه. برای هر چیز دیگه هم
      <a href="/support">صفحهٔ تماس</a> و <a href="/support">فرم بازخورد</a> بازه.
    </p>
  </section>

  <section class="about-block">
    <h2>همه چیز رایگانه</h2>
    <p>
      هیچ کدوم از امکانات ریتروهاب پشت پرداخت نیست: نه اشتراکی هست، نه کیف پولی و نه فروشگاهی.
      دیدن سایت، جست وجو، باز کردن صفحهٔ مطلب ها، کتابخانهٔ شخصی، امتیاز و نظر همه رایگانه و
      برای خیلی از کارها حتی لازم نیست حساب بسازی. اگه کسی خواست خرج نگه داری رو بدی، همون
      مسیر حمایت پایین این صفحه ست و هیچی رو باز نمی کنه.
    </p>
  </section>

  {#if links.telegram}
    <section class="about-block">
      <h2>خبر تازه ها</h2>
      <p>هر چی تازه منتشر می شه، اول تو کانال تلگرام و کانال بله ریتروهاب اعلام می شه؛ راه دیگه ای برای خبر نداریم</p>
      <a class="channel" href={links.telegram} target="_blank" rel="noopener noreferrer">
        <span class="channel-label">کانال تلگرام ریتروهاب</span>
        <span class="channel-handle" dir="ltr">{handle}</span>
      </a>
      <a class="channel" href={BALE_CHANNEL_URL} target="_blank" rel="noopener noreferrer" title={BALE_CHANNEL_TITLE}>
        <span class="channel-label">{BALE_CHANNEL_TITLE}</span>
        <span class="channel-handle" dir="ltr">{BALE_CHANNEL_NAME}</span>
      </a>
    </section>
  {/if}

  <section class="about-block" id="takedown">
    <h2>حذف محتوا و کپی رایت</h2>
    <p>
      اگه فایل یا صفحه ای مال توئه و می خوای لیستش از ریتروهاب برداشته بشه، همون جا به ما بگو.
      لیست و لینک هاش رو سریع برمی داریم، بی بحث و بدون اینکه لازم باشه دلیلش رو توضیح بدی.
    </p>
    {#if links.contactEmail}
      <p class="contact-line">
        ایمیل: <a href={`mailto:${links.contactEmail}`} dir="ltr">{links.contactEmail}</a>
      </p>
    {/if}
    {#if links.telegram}
      <p class="contact-line">
        تلگرام: <a href={links.telegram} target="_blank" rel="noopener noreferrer">کانال تلگرام ریتروهاب</a>
      </p>
    {/if}
    <p class="contact-line">
      بله: <a href={BALE_CHANNEL_URL} target="_blank" rel="noopener noreferrer" title={BALE_CHANNEL_TITLE}>{BALE_CHANNEL_NAME}</a>
    </p>
    {#if !links.contactEmail && links.telegram}
      <p class="muted small">
        فعلاً راه رسمی همین کانال تلگرامه؛ ایمیل تماس این جا ثبت نشده.
      </p>
    {:else if !hasContact}
      <p class="muted small">راه تماس رسمی هنوز این جا ثبت نشده؛ به زودی اضافه می شه</p>
    {/if}
    {#if links.support}
      <p class="contact-line">
        مسیر پشتیبانی: <a href={links.support} target="_blank" rel="noopener noreferrer">صفحهٔ پشتیبانی ریتروهاب</a>
      </p>
    {/if}
    <p class="contact-line">
      همهٔ راه های تماس و درخواست حذف محتوا در <a href="/support">صفحهٔ تماس</a> و <a href="/rules">قوانین</a> هم آمده.
    </p>
    <p class="copyright-note">
      متن معرفی، دسته بندی و چیدمان صفحه ها مال ریتروئه. فایل بازی ها، مود ها و فارسی سازها،
      تصاویر کاور و هر چیزی که سازنده ساخته، مال همون سازنده و سایت اصلیشه؛ ریتروهاب هیچ ادعایی
      روی اون ها نداره و فقط بهشون لینک می ده.
    </p>
  </section>

  <section class="about-block">
    <h2>سؤال های رایج</h2>
    <div class="faq">
      {#each FAQ as item (item.q)}
        <details>
          <summary>{item.q}</summary>
          <p>{item.a}</p>
        </details>
      {/each}
    </div>
    <p class="muted small">
      جواب سوالت این جا نبود؟ از <a href="/support">فرم گزارش</a> بپرس؛ همون جا جواب می گیره و
      اگه سؤالش برای بقیه هم پیش بیاد، به همین فهرست اضافه می شه.
    </p>
  </section>

  {#if supportUrl}
    <section class="about-block">
      <h2>حمایت</h2>
      <p>
        اگه خواستی خرج نگه داری و توسعه رو بدی،
        <a href={supportUrl} target="_blank" rel="noopener noreferrer">مسیر حمایت رسمی ریتروهاب</a>
        همینه. هیچ کدوم از امکانات سایت پشت پرداخت نیست.
      </p>
    </section>
  {/if}

  <nav class="about-links" aria-label="ادامهٔ مسیر">
    <a href="/downloads">همهٔ دانلود ها</a>
    <a href="/downloads?kind=game">بازی ها</a>
    <a href="/downloads?kind=mod">مود ها</a>
    <a href="/downloads?kind=localization">فارسی سازها</a>
    <a href="/rules">قوانین</a>
    <a href="/support">تماس</a>
    <a href="/support">گزارش و پیشنهاد</a>
    <a href="/guides">راهنمای ریتروهاب</a>
  </nav>
</section>

<style>
/* One measured column, separated by hairlines and spacing only: no accent bar, no shadow,
   no glow. Headings sit a step up in weight and size, and that is the whole hierarchy. */
.about-page{display:grid;gap:var(--s4)}
.crumbs{display:flex;align-items:center;gap:6px;font-size:var(--fs-cap);color:var(--w-38);margin-bottom:var(--s4)}
.crumbs a{color:var(--w-56)}
.crumbs a:hover{color:var(--ink)}
.about-head h1{font-family:var(--face-display);font-size:var(--fs-display);margin:var(--s2) 0 var(--s3);line-height:1.4}
.about-head .intro{font-size:var(--fs-body);line-height:var(--lh-body);color:var(--w-80);margin:0}
.about-block{border-top:0;padding-top:var(--s4);margin-top:var(--s5)}
.about-block h2{font-size:var(--fs-h2);margin:0 0 var(--s2);font-family:var(--face-display)}
.about-block h3{font-size:var(--fs-meta);margin:0 0 var(--s2);color:var(--w-56);letter-spacing:.04em}
.about-block p{margin:0 0 var(--s2);font-size:var(--fs-body);line-height:var(--lh-body);color:var(--w-72)}
.about-block p:last-child{margin-bottom:0}
.about-block a{color:var(--ink);border-bottom:0}
.about-block .muted{color:var(--w-56)}
.split{display:grid;grid-template-columns:1fr 1fr;gap:var(--s5)}
.split ul{margin:0;padding:0;list-style:none;display:grid;gap:7px}
.split li{font-size:var(--fs-meta);line-height:1.85;color:var(--w-72);padding-inline-start:14px;position:relative}
.split li::before{content:"·";position:absolute;inset-inline-start:0;color:var(--w-38)}
.channel{display:flex;align-items:baseline;justify-content:space-between;gap:var(--s3);flex-wrap:wrap;border:0;border-radius:0;padding:var(--s3) var(--s4);text-decoration:none;margin:var(--s2) 0 0}
.channel-label{font-size:var(--fs-meta);color:var(--ink);font-weight:600}
.channel-handle{font-size:var(--fs-meta);color:var(--w-56);font-family:var(--face-display);letter-spacing:0}
.contact-line{font-size:var(--fs-meta);color:var(--w-72)}
.copyright-note{margin-top:var(--s3);padding-top:var(--s3);border-top:0;font-size:var(--fs-cap);line-height:1.95;color:var(--w-56)}
.faq{display:grid;gap:0}
.faq details{border-bottom:0;padding:var(--s2) 0}
.faq summary{cursor:pointer;font-size:var(--fs-meta);color:var(--w-80);min-height:var(--tap);display:flex;align-items:center;list-style:none}
.faq summary::-webkit-details-marker{display:none}
.faq summary::after{content:"+";margin-inline-start:auto;color:var(--w-38);font-size:var(--fs-body)}
.faq details[open] summary::after{content:"−"}
.faq summary:hover{color:var(--ink)}
.faq p{margin:6px 0 var(--s2);font-size:var(--fs-meta);line-height:var(--lh-body);color:var(--w-72)}
.about-links{display:flex;flex-wrap:wrap;gap:8px;margin-top:var(--s5)}
.about-links a{font-size:var(--fs-cap);color:var(--w-80);border:0;border-radius:0;padding:7px 13px}
.about-links a:hover{color:var(--ink)}
@media(max-width:720px){.split{grid-template-columns:1fr;gap:var(--s4)}}
</style>
