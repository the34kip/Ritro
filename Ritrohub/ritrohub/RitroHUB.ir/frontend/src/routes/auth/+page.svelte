<script lang="ts">
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import AuthExtras from '$lib/components/AuthExtras.svelte';
  import { page } from '$app/state';
  let locale = $derived(page.data.locale === 'en' ? 'en' : 'fa');

  type Options = { steam?: boolean; github?: boolean };
  let error = $state('');
  const authParams = typeof window !== 'undefined' ? new URLSearchParams(window.location.search) : null;
  const authError = authParams?.get('github_error');
  const steamError = authParams?.get('steam_error');
  let steamReady = $state(true);
  let githubReady = $state(true);

  onMount(() => {
    if (steamError) error = ({ expired: 'مهلت ورود Steam تموم شد؛ یه بار دیگه بزن', invalid: 'Steam تأییدت نکرد؛ یه بار دیگه بزن', cancelled: 'ورود با Steam لغو شد', disabled: 'این حسابت تو Ritro غیرفعاله', in_use: 'این حساب Steam به یه حساب دیگه وصله', failed: 'با Steam وارد نشدی؛ یه بار دیگه بزن' } as Record<string, string>)[steamError] || 'با Steam وارد نشدی؛ یه بار دیگه بزن';
    if (authError) error = ({ expired: 'مهلت ورود GitHub تموم شد؛ یه بار دیگه بزن', state: 'درخواست ورود درست نبود؛ یه بار دیگه بزن', cancelled: 'ورود با GitHub لغو شد', token: 'GitHub نتونست ورودت رو تأیید کنه', profile: 'پروفایل GitHub نیامد؛ یه بار دیگه بزن', disabled: 'این حسابت تو Ritro غیرفعاله', account_exists: 'برای وصل کردن GitHub، اول با روش قبلی وارد شو', conflict: 'این حساب GitHub قبلاً به یه حساب دیگه وصل شده' } as Record<string, string>)[authError] || 'با GitHub وارد نشدی؛ یه بار دیگه بزن';
    api<Options>('/api/auth/options')
      .then((options) => {
        steamReady = Boolean(options.steam);
        githubReady = Boolean(options.github);
      })
      .catch(() => { /* keep both buttons; the server answers with its own error */ });
  });

  const loginHref = (provider: 'github' | 'steam') => `/api/auth/${provider}/login`;
</script>

<Seo
  title="ورود به ریتروهاب | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست‌وجو نمی‌آید."
  path="/auth"
  robots={ROBOTS_PRIVATE}
/>


<section class="page-wrap auth-page">
  <div class="form-card auth-card">
    <span class="eyebrow">RITRO ACCOUNT</span>
    <h1>{locale === 'en' ? 'Sign in to Ritro' : 'وارد شو به Ritro'}</h1>
    <p class="auth-intro">
      {locale === 'en'
        ? 'Ritro signs you in with a verified GitHub or Steam account. No email or password is asked for.'
        : 'برای اومدن به Ritro فقط یه حساب تأییدشدهٔ GitHub یا Steam لازمه؛ ایمیل و رمز نمی‌خوایم'}
    </p>
    <div class="auth-provider-list">
      <a class="auth-provider github" href={loginHref('github')} rel="nofollow">
        <span>GitHub</span>
        <small>{locale === 'en' ? 'Continue with GitHub' : 'با GitHub وارد شو'}</small>
      </a>
      <a class="auth-provider steam" href={loginHref('steam')} rel="nofollow">
        <span>Steam</span>
        <small>{locale === 'en' ? 'Continue with Steam' : 'با Steam وارد شو'}</small>
      </a>
    </div>
    {#if !githubReady && !steamReady}
      <p class="notice" role="status">
        {locale === 'en'
          ? 'Sign-in is not configured on the server yet. The site owner must set the GitHub OAuth and Steam keys in the server environment.'
          : 'ورود هنوز روی سرور تنظیم نشده. مدیر سایت باید کلید‌های OAuth گیت‌هاب و Steam رو تو محیط سرور بذاره'}
      </p>
    {/if}
    {#if error}<p class="error" role="alert">{error}</p>{/if}
    <AuthExtras {locale} />
    <div class="notice auth-security-note">
      {locale === 'en'
        ? 'Ritro never receives your GitHub or Steam password. Steam identity is verified with OpenID and GitHub with the official OAuth flow, on the server side.'
        : 'Ritro رمز GitHub یا Steam رو نمی‌گیره. هویت Steam با OpenID و هویت GitHub با همون OAuth رسمی، سمت سرور چک می‌شه'}
    </div>
  </div>
</section>

<style>
.auth-provider-list{display: grid;grid-template-columns: repeat(2,minmax(0,1fr));gap: 10px;margin: 18px 0}.auth-provider{display: flex;flex-direction: column;gap: 4px;padding: 16px;border:0;border-radius:0;background: var(--surface-2);color: var(--ink);text-decoration: none;text-align: center}.auth-provider span{font-weight: 800;font-size:var(--fs-h3)}.auth-provider small{font-size:var(--fs-cap);color: var(--w-56)}.auth-provider:hover{background: var(--surface-3);color: var(--accent,var(--ink))}.auth-provider.steam{background: var(--surface-2)}.auth-provider.github{background: var(--surface-2)}@media(max-width:520px){.auth-provider-list{grid-template-columns: 1fr}.auth-provider{padding:14px;min-height:56px}}
</style>
