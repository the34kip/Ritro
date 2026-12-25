<script lang="ts">
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { onMount } from 'svelte';
  import { page } from '$app/state';
  import AuthExtras from '$lib/components/AuthExtras.svelte';

  let locale = $derived(page.data.locale === 'en' ? 'en' : 'fa');
  let data = $derived(page.data as { next?: string; steamReady?: boolean; githubReady?: boolean });
  let error = $state('');

  onMount(() => {
    const params = new URLSearchParams(window.location.search);
    const reason = params.get('auth_error') || params.get('github_error') || params.get('steam_error');
    if (reason) error = locale === 'en' ? 'Sign-in did not finish; try again.' : 'ورود کامل نشد؛ دوباره امتحان کن';
  });
</script>

<Seo
  title="ورود به حساب | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست وجو نمی آید."
  path="/login"
  robots={ROBOTS_PRIVATE}
/>

<section class="page-wrap auth-page">
  <div class="form-card auth-card">
    <span class="eyebrow">RITRO ACCOUNT</span>
    <h1>{locale === 'en' ? 'Sign in to Ritro' : 'وارد ریتروهاب شو'}</h1>
    <p class="auth-intro">
      {locale === 'en'
        ? 'Sign in with your GitHub or Steam account. When you are done you go straight back to the launcher.'
        : 'با حساب گیتهاب یا استیم وارد شو؛ بعد از ورود خودکار برمیگردی به لانچر'}
    </p>
    {#if data.next}
      <p class="notice" role="status">
        {locale === 'en'
          ? 'After signing in, the browser hands you back to the Ritro launcher.'
          : 'بعد از ورود، مرورگر تو رو برمیگردونه به لانچر ریتروهاب'}
      </p>
    {/if}
    <div class="auth-provider-list">
      <a class="auth-provider github" href="/api/auth/github/login" rel="nofollow">
        <span>GitHub</span>
        <small>{locale === 'en' ? 'Continue with GitHub' : 'ورود با گیتهاب'}</small>
      </a>
      <a class="auth-provider steam" href="/api/auth/steam/login" rel="nofollow">
        <span>Steam</span>
        <small>{locale === 'en' ? 'Continue with Steam' : 'ورود با استیم'}</small>
      </a>
    </div>
    {#if !data.githubReady && !data.steamReady}
      <p class="notice" role="status">
        {locale === 'en'
          ? 'Sign-in is not configured on the server yet.'
          : 'ورود هنوز روی سرور تنظیم نشده است'}
      </p>
    {/if}
    {#if error}<p class="error" role="alert">{error}</p>{/if}
    <AuthExtras {locale} next={data.next || ''} />
    <div class="notice auth-security-note">
      {locale === 'en'
        ? 'Ritro never sees your GitHub or Steam password.'
        : 'ریتروهاب رمز گیتهاب یا استیم رو نمی گیرد'}
    </div>
  </div>
</section>

<style>
  .auth-provider-list{display: grid;grid-template-columns: repeat(2,minmax(0,1fr));gap: 10px;margin: 18px 0}
  .auth-provider{display: flex;flex-direction: column;gap: 4px;padding: 16px;border:0;border-radius:0;background: var(--surface-2);color: var(--ink);text-decoration: none;text-align: center}
  .auth-provider span{font-weight: 800;font-size:var(--fs-h3)}
  .auth-provider small{font-size:var(--fs-cap);color: var(--w-56)}
  .auth-provider:hover{background: var(--surface-3);color: var(--accent,var(--ink))}
  @media(max-width:520px){.auth-provider-list{grid-template-columns: 1fr}.auth-provider{padding:14px;min-height:56px}}
</style>
