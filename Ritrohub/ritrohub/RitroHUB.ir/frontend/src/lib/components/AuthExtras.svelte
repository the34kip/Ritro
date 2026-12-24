<script lang="ts">
  /**
   * Sign-in methods added 24 Dec on the owner's approval:
   *  - phone + 6-digit code: the code arrives in @Ritro_peak_bot when the number is linked
   *    to a Telegram chat, else by SMS; an unlinked number is told to link it first.
   *  - QR sign-in (Steam-Guard style): the page shows a one-time QR, polls with its private
   *    secret and signs in as soon as a phone (already signed in on the site, or the
   *    Telegram bot) confirms it.
   */
  import { onDestroy } from 'svelte';
  import { api, ApiError } from '$lib/api';

  let { locale = 'fa', next = '', showQr = true, compact = false, onverified = null }: {
    locale?: string;
    next?: string;
    showQr?: boolean;
    compact?: boolean;
    onverified?: ((user: any) => void) | null;
  } = $props();

  const en = $derived(locale === 'en');
  const botName = 'Ritro_peak_bot';

  function done(user: any) {
    if (onverified) { onverified(user); return; }
    window.location.href = next ? '/auth' : '/';
  }

  // --- phone ---------------------------------------------------------------
  let phone = $state('');
  let code = $state('');
  let phoneStep = $state<'phone' | 'code'>('phone');
  let phoneBusy = $state(false);
  let phoneError = $state('');
  let phoneInfo = $state('');
  let phoneChannel = $state<'' | 'telegram' | 'sms'>('');
  let fallbackUrl = $state('');
  let fallbackText = $state('');

  async function requestCode(event?: Event) {
    event?.preventDefault();
    if (phoneBusy) return;
    phoneBusy = true; phoneError = ''; phoneInfo = ''; fallbackText = ''; fallbackUrl = '';
    try {
      const res = await api<{ ok: boolean; channel: string; message: string; ttl_seconds: number; bot_url: string }>(
        '/api/auth/phone/request', { method: 'POST', body: JSON.stringify({ phone }) }
      );
      phoneChannel = res.channel === 'telegram' ? 'telegram' : 'sms';
      phoneInfo = phoneChannel === 'telegram'
        ? (en ? `The code was sent in @${botName}. Type it here.` : `کد ورود در @${botName} برات اومد؛ همین‌جا واردش کن`)
        : (en ? 'Enter the code that was sent to your phone.' : 'کد پیامک‌شده رو همین‌جا وارد کن');
      phoneStep = 'code';
      code = '';
    } catch (e) {
      if (e instanceof ApiError && e.detail && typeof e.detail === 'object') {
        const bag = e.detail as any;
        fallbackText = String(bag.message || e.message || '');
        if (bag.fallback === 'telegram') fallbackUrl = String(bag.bot_url || `https://t.me/${botName}?start=phone`);
      }
      phoneError = e instanceof ApiError ? e.message : (en ? 'Sending the code failed; try again.' : 'ارسال کد انجام نشد؛ یه بار دیگه بزن');
    } finally {
      phoneBusy = false;
    }
  }

  async function verifyCode(event?: Event) {
    event?.preventDefault();
    if (phoneBusy) return;
    phoneBusy = true; phoneError = '';
    try {
      const res = await api<{ user: any }>('/api/auth/phone/verify', {
        method: 'POST', body: JSON.stringify({ phone, code: code.trim() })
      });
      done(res.user);
    } catch (e) {
      phoneError = e instanceof ApiError ? e.message : (en ? 'Sign-in did not finish; try again.' : 'ورود کامل نشد؛ یه بار دیگه بزن');
    } finally {
      phoneBusy = false;
    }
  }

  // --- QR ------------------------------------------------------------------
  type QrState = { token: string; poll_secret: string; qr_svg: string; telegram_url: string; confirm_url: string; ttl_seconds: number; poll_interval: number };
  let qrOpen = $state(false);
  let qr = $state<QrState | null>(null);
  let qrStatus = $state<'idle' | 'loading' | 'pending' | 'error'>('idle');
  let qrMessage = $state('');
  let qrLeft = $state(0);
  let qrTimer: ReturnType<typeof setInterval> | null = null;
  let qrDeadline = 0;
  let qrBusy = false;

  function stopQrTimers() {
    if (qrTimer) { clearInterval(qrTimer); qrTimer = null; }
  }

  async function startQr() {
    if (qrBusy) return;
    qrBusy = true;
    qrOpen = true; qrStatus = 'loading'; qrMessage = '';
    stopQrTimers();
    try {
      const res = await api<QrState>('/api/auth/qr/start', {
        method: 'POST',
        body: JSON.stringify({ purpose: next ? 'launcher' : 'site', label: (typeof navigator !== 'undefined' ? navigator.userAgent : '').slice(0, 80) })
      });
      qr = res;
      qrDeadline = Date.now() + res.ttl_seconds * 1000;
      qrLeft = res.ttl_seconds;
      qrStatus = 'pending';
      pollQr();
      qrTimer = setInterval(pollQr, Math.max(1, res.poll_interval) * 1000);
    } catch (e) {
      qrStatus = 'error';
      qrMessage = e instanceof ApiError ? e.message : (en ? 'Could not start QR sign-in.' : 'ساخت QR انجام نشد؛ یه بار دیگه بزن');
    } finally {
      qrBusy = false;
    }
  }

  async function pollQr() {
    if (!qr || qrStatus !== 'pending') return;
    qrLeft = Math.max(0, Math.ceil((qrDeadline - Date.now()) / 1000));
    try {
      const res = await api<{ status: string; user?: any; expires_in?: number }>(
        `/api/auth/qr/poll?token=${encodeURIComponent(qr.token)}&secret=${encodeURIComponent(qr.poll_secret)}`
      );
      if (res.status === 'ok') {
        stopQrTimers(); qrStatus = 'idle'; qrOpen = false;
        done(res.user);
      } else if (res.status === 'expired') {
        stopQrTimers(); qrStatus = 'error';
        qrMessage = en ? 'This QR expired; make a new one.' : 'این QR منقضی شد؛ یه QR تازه بگیر';
      } else if (res.status === 'cancelled') {
        stopQrTimers(); qrStatus = 'error';
        qrMessage = en ? 'Sign-in was cancelled on the phone.' : 'ورود روی گوشی لغو شد';
      } else if (res.status === 'consumed') {
        stopQrTimers(); qrStatus = 'error';
        qrMessage = en ? 'This QR was already used.' : 'این QR قبلاً استفاده شده';
      } else if (typeof res.expires_in === 'number') {
        qrLeft = res.expires_in;
      }
    } catch (e) {
      if (e instanceof ApiError && (e.status === 403 || e.status === 404 || e.status === 410)) {
        stopQrTimers(); qrStatus = 'error'; qrMessage = e.message;
      }
      /* transient network error: the next tick tries again */
    }
  }

  async function cancelQr() {
    stopQrTimers();
    const current = qr;
    qrOpen = false; qrStatus = 'idle'; qr = null; qrMessage = '';
    if (current) {
      try { await api('/api/auth/qr/cancel', { method: 'POST', body: JSON.stringify({ token: current.token, secret: current.poll_secret }) }); } catch {}
    }
  }

  onDestroy(stopQrTimers);
</script>

<section class="auth-extras" class:compact>
  <form class="phone-form" onsubmit={phoneStep === 'phone' ? requestCode : verifyCode}>
    <h2>{en ? 'Sign in with a phone number' : 'ورود با شماره موبایل'}</h2>
    {#if phoneStep === 'phone'}
      <div class="field">
        <label for="auth-phone">{en ? 'Phone number' : 'شماره موبایل'}</label>
        <input id="auth-phone" type="tel" inputmode="tel" autocomplete="tel" dir="ltr" bind:value={phone} placeholder="09123456789" />
      </div>
      <button class="btn block" type="submit" disabled={phoneBusy || phone.trim().length < 7}>
        {phoneBusy ? (en ? 'Sending…' : 'داره می‌فرسته…') : (en ? 'Send code in Telegram' : 'ارسال کد در تلگرام')}
      </button>
    {:else}
      <p class="auth-extras-info" role="status">{phoneInfo}</p>
      {#if phoneChannel === 'telegram'}
        <p class="auth-extras-hint">
          <a href={`https://t.me/${botName}?start=phone`} target="_blank" rel="noopener noreferrer">@{botName}</a>
        </p>
      {/if}
      <div class="field">
        <label for="auth-code">{en ? '6-digit code' : 'کد ۶ رقمی'}</label>
        <input id="auth-code" inputmode="numeric" autocomplete="one-time-code" dir="ltr" maxlength="8" bind:value={code} placeholder="123456" />
      </div>
      <div class="auth-extras-row">
        <button class="btn" type="submit" disabled={phoneBusy || code.trim().length < 4}>{en ? 'Sign in' : 'وارد شو'}</button>
        <button class="btn secondary" type="button" onclick={requestCode} disabled={phoneBusy}>{en ? 'Send again' : 'ارسال دوباره'}</button>
        <button class="btn secondary" type="button" onclick={() => { phoneStep = 'phone'; phoneError = ''; phoneInfo = ''; }}>{en ? 'Change number' : 'عوض کردن شماره'}</button>
      </div>
    {/if}
    {#if fallbackText}
      <div class="auth-extras-fallback" role="status">
        <p>{fallbackText}</p>
        {#if fallbackUrl}
          <a class="btn block" href={fallbackUrl} target="_blank" rel="noopener noreferrer">{en ? `Open @${botName}` : `باز کردن @${botName}`}</a>
        {/if}
      </div>
    {/if}
    {#if phoneError}<p class="error" role="alert">{phoneError}</p>{/if}
  </form>

  {#if showQr}
    <div class="qr-form">
      <h2>{en ? 'Sign in with QR' : 'ورود با QR'}</h2>
      {#if !qrOpen}
        <p class="auth-extras-hint">
          {en ? 'Scan with Telegram, or confirm on a phone that is already signed in.' : 'با تلگرام اسکن کن، یا با گوشیی که واردشده تأییدش کن'}
        </p>
        <button class="btn secondary block" type="button" onclick={startQr}>{en ? 'Show QR code' : 'نمایش QR'}</button>
      {:else if qrStatus === 'loading'}
        <p class="auth-extras-hint">{en ? 'Making a one-time QR…' : 'دارم QR یک‌بارمصرف می‌سازم…'}</p>
      {:else if qr && qrStatus === 'pending'}
        <div class="qr-box" aria-label="QR">{@html qr.qr_svg}</div>
        <p class="auth-extras-info">{en ? `Valid for ${qrLeft}s` : `تا ${qrLeft} ثانیه معتبره`}</p>
        <div class="auth-extras-row">
          {#if qr.telegram_url}
            <a class="btn small" href={qr.telegram_url} target="_blank" rel="noopener noreferrer">{en ? `Open @${botName}` : `باز کردن @${botName}`}</a>
          {/if}
          <a class="btn secondary small" href={qr.confirm_url}>{en ? 'Confirm on this phone' : 'تأیید با گوشی'}</a>
          <button class="btn secondary small" type="button" onclick={cancelQr}>{en ? 'Cancel' : 'لغو'}</button>
        </div>
      {/if}
      {#if qrMessage}
        <p class="error" role="alert">{qrMessage}</p>
        {#if qrStatus === 'error'}
          <button class="btn secondary block" type="button" onclick={startQr}>{en ? 'New QR' : 'QR تازه'}</button>
        {/if}
      {/if}
    </div>
  {/if}
</section>

<style>
  .auth-extras{display:grid;gap:18px;margin-top:18px}
  .auth-extras.compact{margin-top:0}
  .auth-extras h2{font-size:var(--fs-h3);font-weight:800;margin:0 0 8px}
  .auth-extras-info,.auth-extras-hint{font-size:var(--fs-cap);color:var(--w-56);margin:6px 0}
  .auth-extras-hint a{color:var(--accent);text-decoration:none}
  .auth-extras-row{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}
  .auth-extras-fallback{margin-top:10px;padding:10px;background:var(--surface-2);font-size:var(--fs-cap);line-height:1.7}
  .auth-extras-fallback p{margin:0 0 8px}
  .qr-box{width:200px;max-width:100%;margin:8px auto;background:#f5f5f5;padding:6px;line-height:0}
  .qr-box :global(svg){width:100%;height:auto;display:block}
  .phone-form,.qr-form{padding-top:14px;border-top:1px solid var(--field-border)}
  @media(max-width:520px){.auth-extras-row .btn{flex:1 1 auto}}
</style>
