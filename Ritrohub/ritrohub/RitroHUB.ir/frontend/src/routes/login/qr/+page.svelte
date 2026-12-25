<script lang="ts">
  /**
   * Confirm a QR sign-in on the phone (the QR links here as /login/qr?t=<token>).
   * Needs a signed-in browser on this phone: if this browser is signed out, the phone
   * number form signs in without leaving the page, then the confirm button appears.
   */
  import { onMount } from 'svelte';
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { api, ApiError } from '$lib/api';
  import AuthExtras from '$lib/components/AuthExtras.svelte';
  import { page } from '$app/state';

  let locale = $derived(page.data.locale === 'en' ? 'en' : 'fa');
  const en = $derived(locale === 'en');

  type Info = { status: string; purpose: string; label: string; expires_in: number; bot_username: string; telegram_url: string };
  let token = $state('');
  let info = $state<Info | null>(null);
  let user = $state<any>(null);
  let loading = $state(true);
  let busy = $state(false);
  let error = $state('');
  let done = $state(false);

  async function loadInfo() {
    if (!token) { loading = false; error = en ? 'No sign-in code in the link.' : 'کد ورود در لینک نیست.'; return; }
    try {
      info = await api<Info>(`/api/auth/qr/info?token=${encodeURIComponent(token)}`);
    } catch (e) {
      error = e instanceof ApiError ? e.message : (en ? 'This QR sign-in link is not valid.' : 'این لینک ورود معتبر نیست.');
    } finally {
      loading = false;
    }
  }

  async function loadMe() {
    try {
      const res = await api<{ user: any }>('/api/auth/me');
      user = res.user;
    } catch { user = null; }
  }

  onMount(async () => {
    token = new URLSearchParams(window.location.search).get('t') || '';
    await Promise.all([loadInfo(), loadMe()]);
  });

  async function onPhoneVerified(res: any) {
    user = res?.user || null;
    if (!user) await loadMe();
    await loadInfo();
  }

  async function confirmSignIn() {
    if (busy) return;
    busy = true; error = '';
    try {
      await api('/api/auth/qr/confirm', { method: 'POST', body: JSON.stringify({ token }) });
      done = true;
    } catch (e) {
      error = e instanceof ApiError ? e.message : (en ? 'Confirmation failed; try again.' : 'تأیید انجام نشد؛ یه بار دیگه بزن');
    } finally {
      busy = false;
    }
  }

  async function cancelSignIn() {
    if (busy) return;
    busy = true; error = '';
    try {
      await api('/api/auth/qr/cancel', { method: 'POST', body: JSON.stringify({ token }) });
      done = false;
      await loadInfo();
    } catch (e) {
      error = e instanceof ApiError ? e.message : (en ? 'Cancel failed; try again.' : 'لغو انجام نشد؛ یه بار دیگه بزن');
    } finally { busy = false; }
  }
</script>

<Seo
  title="تأیید ورود با QR | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست وجو نمی آید."
  path="/login/qr"
  robots={ROBOTS_PRIVATE}
/>

<section class="page-wrap auth-page">
  <div class="form-card auth-card">
    <span class="eyebrow">RITRO ACCOUNT</span>
    <h1>{en ? 'Confirm QR sign-in' : 'تأیید ورود با QR'}</h1>
    {#if loading}
      <p class="notice">{en ? 'Reading the request…' : 'دارم درخواست رو می خونم…'}</p>
    {:else if done}
      <p class="qr-ok" role="status">{en ? 'Confirmed. Go back to your device; you are signed in there.' : 'تأیید شد. حالا به دستگاهت برگرد؛ همون جا وارد شدی.'}</p>
    {:else if info && info.status === 'pending'}
      <p class="auth-intro">
        {info.purpose === 'launcher'
          ? (en ? 'A sign-in request for the Ritro launcher is waiting.' : 'یک درخواست ورود از لانچر ریترو منتظر تأییده')
          : (en ? 'A sign-in request for the Ritro site is waiting.' : 'یک درخواست ورود به سایت ریترو منتظر تأییده')}
      </p>
      {#if user}
        <p class="notice" role="status">
          {en ? `You are signed in as ${user.username}. Confirm to let that device use this account.` : `با حساب ${user.username} وارد شدی. تأیید کن تا اون دستگاه با همین حساب وارد شه.`}
        </p>
        <div class="qr-actions">
          <button class="btn" type="button" onclick={confirmSignIn} disabled={busy}>{en ? 'Confirm sign-in' : 'تأیید ورود'}</button>
          <button class="btn secondary" type="button" onclick={cancelSignIn} disabled={busy}>{en ? "It's not me" : 'این من نیستم'}</button>
        </div>
      {:else}
        <p class="notice">
          {en ? 'Sign in on this phone first (phone number works right here); then confirm.' : 'اول در همین گوشی وارد شو (با شماره موبایل همین جا ممکنه)، بعد تأیید کن.'}
        </p>
        <AuthExtras {locale} showQr={false} compact onverified={onPhoneVerified} />
        <p class="notice qr-alt">
          {en ? 'Or sign in with GitHub / Steam at ' : 'یا با GitHub یا Steam از صفحهٔ '}<a href="/auth">{en ? '/auth' : '/auth'}</a>{en ? ', then reopen this link.' : ' وارد شو و بعد این لینک رو دوباره باز کن.'}
        </p>
      {/if}
      {#if info.telegram_url}
        <p class="notice qr-alt">
          <a href={info.telegram_url} target="_blank" rel="noopener noreferrer">{en ? `Or confirm inside @${info.bot_username}` : `یا داخل @${info.bot_username} تأیید کن`}</a>
        </p>
      {/if}
    {:else if info}
      <p class="error" role="status">
        {info.status === 'expired'
          ? (en ? 'This QR expired. Get a new one from the device.' : 'این QR منقضی شده؛ از دستگاه یک QR تازه بگیر.')
          : (en ? 'This QR was already used or cancelled.' : 'این QR قبلاً استفاده شده یا لغو شده.')}
      </p>
    {/if}
    {#if error}<p class="error" role="alert">{error}</p>{/if}
  </div>
</section>

<style>
  .qr-actions{display:flex;flex-wrap:wrap;gap:10px;margin:14px 0}
  .qr-ok{font-weight:800;margin:14px 0}
  .qr-alt{margin-top:12px}
  .qr-alt a{color:var(--accent);text-decoration:none}
</style>
