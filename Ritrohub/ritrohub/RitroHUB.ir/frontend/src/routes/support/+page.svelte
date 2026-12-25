<script lang="ts">
  /**
   * /support — the one support and feedback page (release 104). It replaces /contact
   * and /feedback: a chip row picks the topic, the listing page's report link arrives
   * with ?listing=…&item=…&kind=broken_link and the form opens already filled.
   *
   * A guest's message goes to the public feedback queue (/api/feedback); a signed-in
   * account can open a support ticket (/api/support/tickets) for account, content,
   * advertising and suggestion topics too.
   */
  import { page } from '$app/state';
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { api, defaultSiteContent, siteLinks, telegramHandle, BALE_CHANNEL_URL, BALE_CHANNEL_TITLE, type SiteContent } from '$lib/api';

  type Topic = {
    value: string;
    label: string;
    kind?: string;
    ticket?: string;
  };

  const TOPICS: Topic[] = [
    { value: 'broken_link', label: 'لینک خراب', kind: 'broken_link' },
    { value: 'wrong_info', label: 'اطلاعات یا فایل اشتباه', kind: 'wrong_info' },
    { value: 'content', label: 'محتوا و کپی رایت', kind: 'other', ticket: 'copyright' },
    { value: 'account', label: 'حساب کاربری', kind: 'other', ticket: 'account' },
    { value: 'ads', label: 'تبلیغات', kind: 'other', ticket: 'advertising' },
    { value: 'suggestion', label: 'پیشنهاد', kind: 'request', ticket: 'suggestion' }
  ];

  const MIN_LENGTH = 10;
  const MAX_LENGTH = 2000;
  const fa = (value: number) => Number(value || 0).toLocaleString('fa-IR');

  let { data } = $props();
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  let signedIn = $derived(Boolean(data.currentUser));
  let content: SiteContent = $derived(data.siteContent ?? defaultSiteContent);
  let links = $derived(siteLinks(content));
  let handle = $derived(telegramHandle(links.telegram));
  let email = $derived(links.contactEmail || '');
  let donateUrl = $derived(content.donation?.enabled && content.donation?.url ? content.donation.url : '');

  const params = page.url.searchParams;
  const paramKind = (params.get('kind') ?? '').trim();
  let topic = $state(TOPICS.some((row) => row.value === paramKind || row.kind === paramKind) ? (TOPICS.find((row) => row.value === paramKind || row.kind === paramKind)?.value ?? 'broken_link') : 'broken_link');
  let listingSlug = $state((params.get('listing') ?? '').trim());
  let item = $state((params.get('item') ?? '').trim());
  let subject = $state('');
  let message = $state('');
  let contact = $state('');
  let trap = $state('');
  let busy = $state(false);
  let error = $state('');
  let sent = $state<{ ok: boolean; text: string } | null>(null);

  let selected = $derived(TOPICS.find((row) => row.value === topic) ?? TOPICS[0]);
  let trimmed = $derived(message.trim().length);
  let canSend = $derived(trimmed >= MIN_LENGTH && !busy);
  let itemIsLink = $derived(/^(https?:\/\/|\/)/i.test(item.trim()));

  async function submit(event: SubmitEvent) {
    event.preventDefault();
    if (!canSend) return;
    busy = true;
    error = '';
    try {
      const useTicket = signedIn && Boolean(selected.ticket);
      if (useTicket) {
        const title = (subject.trim() || selected.label).slice(0, 120);
        await api('/api/support/tickets', {
          method: 'POST',
          body: JSON.stringify({ subject: title, message: message.trim(), topic: selected.ticket })
        });
        sent = { ok: true, text: 'تیکتت ثبت شد؛ توی صندوق پشتیبانی جوابش رو می دیم.' };
      } else {
        const result = await api<{ ok: boolean; duplicate: boolean; message: string }>('/api/feedback', {
          method: 'POST',
          body: JSON.stringify({
            kind: selected.kind ?? 'other',
            message: message.trim(),
            listing_slug: listingSlug,
            item: item.trim(),
            page_url: itemIsLink ? item.trim() : '',
            contact: contact.trim(),
            hp: trap
          })
        });
        sent = { ok: true, text: result.duplicate ? 'قبلاً فرستادی، دستمونه.' : (result.message || 'رسید دستمون.') };
      }
      message = '';
      contact = '';
      subject = '';
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'فرستاده نشد؛ یه بار دیگه بزن';
    } finally {
      busy = false;
    }
  }

  function detachListing() {
    listingSlug = '';
    item = '';
  }
</script>

<Seo
  title={locale === 'en' ? 'Support and feedback | Ritrohub' : 'پشتیبانی و بازخورد | ریتروهاب'}
  description={locale === 'en'
    ? 'The private form for a broken link, wrong information, an account question, a copyright request, advertising or a suggestion.'
    : 'فرم خصوصی ریتروهاب برای گزارش لینک خراب، اطلاعات اشتباه، حساب کاربری، درخواست کپی رایت، تبلیغات و پیشنهاد.'}
  path="/support"
  robots={ROBOTS_PRIVATE}
  {locale}
/>

<section class="page-wrap support-page">
  <header class="page-head">
    <span class="eyebrow">HELP / SUPPORT</span>
    <h1>{locale === 'en' ? 'Support and feedback' : 'پشتیبانی و بازخورد'}</h1>
    <p class="lead">
      {locale === 'en'
        ? 'Pick a topic and write it down. A guest can send feedback without an account; a signed-in account can open a support ticket too.'
        : 'موضوع رو انتخاب کن و برامون بنویس. برای گزارش و پیشنهاد لازم نیست حساب بسازی؛ اگه وارد شده باشی تیکت پشتیبانی هم برات باز می شه.'}
    </p>
  </header>

  <div class="support-grid">
    <div class="support-form-wrap">
      {#if sent}
        <div class="simple-card" role="status">
          <h2>رسید دستمون</h2>
          <p class="muted">{sent.text}</p>
          <div class="sent-actions">
            <button class="btn secondary" type="button" onclick={() => (sent = null)}>یکی دیگه بفرست</button>
            <a class="btn secondary" href="/downloads">برگرد به دانلود ها</a>
          </div>
        </div>
      {:else}
        <form class="form-card" onsubmit={submit}>
          <div class="field">
            <span class="label">موضوع چیه؟</span>
            <div class="chips" role="radiogroup" aria-label="موضوع">
              {#each TOPICS as row (row.value)}
                <button class="chip" class:active={topic === row.value} type="button"
                        role="radio" aria-checked={topic === row.value} onclick={() => (topic = row.value)}>
                  {row.label}
                </button>
              {/each}
            </div>
          </div>

          {#if signedIn && selected.ticket}
            <div class="field">
              <label for="sp-subject">عنوان</label>
              <input id="sp-subject" bind:value={subject} maxlength="120" placeholder={selected.label} />
            </div>
          {/if}

          <div class="field">
            <label for="sp-item">اسم مطلب یا لینک صفحه</label>
            {#if listingSlug}
              <div class="attached">
                <span><bdi dir="auto">{item || listingSlug}</bdi></span>
                <button class="text-action" type="button" onclick={detachListing}>برش دار</button>
              </div>
            {:else}
              <input id="sp-item" bind:value={item} maxlength="160" autocomplete="off"
                     placeholder="مثلاً Deadlock یا لینک صفحه" />
            {/if}
          </div>

          <div class="field">
            <label for="sp-message">پیام</label>
            <textarea id="sp-message" bind:value={message} rows="6" maxlength={MAX_LENGTH}
                      placeholder="دقیق بنویس چی دیدی یا چی می خوای"></textarea>
            <span class="muted small">{fa(trimmed)} از {fa(MAX_LENGTH)} حرف{#if trimmed > 0 && trimmed < MIN_LENGTH} · دست کم {fa(MIN_LENGTH)} حرف{/if}</span>
          </div>

          {#if !(signedIn && selected.ticket)}
            <div class="field">
              <label for="sp-contact">راه ارتباطی (اختیاری)</label>
              <input id="sp-contact" bind:value={contact} maxlength="160" autocomplete="off" placeholder="ایمیل یا آیدی تلگرام" />
            </div>
          {/if}

          <label class="sr-label" aria-hidden="true">این فیلد را خالی بگذار<input name="hp" bind:value={trap} tabindex="-1" autocomplete="off" /></label>

          {#if error}<p class="error" role="alert">{error}</p>{/if}
          <button class="btn" type="submit" disabled={!canSend}>{busy ? 'داره می ره…' : 'بفرست'}</button>
        </form>
      {/if}
    </div>

    <aside class="support-side">
      <div class="simple-card">
        <h2>راه های ارتباطی</h2>
        <ul>
          {#if handle}<li><a href={links.telegram} target="_blank" rel="noopener">{locale === 'en' ? 'Telegram' : 'تلگرام'}: {handle}</a></li>{/if}
          <li><a href={BALE_CHANNEL_URL} target="_blank" rel="noopener" title={BALE_CHANNEL_TITLE}>{locale === 'en' ? 'Bale channel' : 'کانال بله'}</a></li>
          {#if email}<li><a href={`mailto:${email}`}><bdi dir="auto">{email}</bdi></a></li>{/if}
          {#if donateUrl}<li><a href={donateUrl} target="_blank" rel="noopener noreferrer">{locale === 'en' ? 'Support Ritro' : 'حمایت از ریتروهاب'}</a></li>{/if}
        </ul>
      </div>
    </aside>
  </div>
</section>

<style>
  .support-page{display:grid;gap:var(--s4)}
  .support-grid{display:grid;grid-template-columns:minmax(0,1fr) 280px;gap:var(--s5);align-items:start}
  .support-form-wrap{min-width:0}
  .support-side{min-width:0}
  .support-side ul{list-style:none;margin:0;padding:0;display:grid;gap:var(--s2)}
  .support-side a{color:var(--text);font-size:var(--fs-meta)}
  .support-side a:hover{color:var(--accent)}
  .attached{display:flex;align-items:center;justify-content:space-between;gap:var(--s2);padding:var(--s2) var(--s3);background:var(--surface-3);font-size:var(--fs-meta)}
  .sent-actions{display:flex;gap:var(--s2);flex-wrap:wrap;margin-top:var(--s3)}
  .field .muted.small{margin-top:2px}
  @media (max-width:800px){
    .support-grid{grid-template-columns:1fr}
  }
</style>
