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
    if (steamError) error = ({ expired: 'مهلت ورود استیم تموم شد؛ دوباره امتحان کن', invalid: 'استیم تأییدت نکرد؛ دوباره امتحان کن', cancelled: 'ورود با استیم لغو شد', disabled: 'این حساب در ریتروهاب غیرفعال است', in_use: 'این حساب Steam به یه حساب دیگه وصله', failed: 'با استیم وارد نشدی؛ دوباره امتحان کن' } as Record<string, string>)[steamError] || 'با استیم وارد نشدی؛ دوباره امتحان کن';
    if (authError) error = ({ expired: 'مهلت ورود GitHub تموم شد؛ دوباره امتحان کن', state: 'درخواست ورود درست نبود؛ دوباره امتحان کن', cancelled: 'ورود با GitHub لغو شد', token: 'GitHub نتونست ورودت رو تأیید کنه', profile: 'پروفایل GitHub نیامد؛ دوباره امتحان کن', disabled: 'این حساب در ریتروهاب غیرفعال است', account_exists: 'برای وصل کردن GitHub، اول با روش قبلی وارد شو', conflict: 'این حساب GitHub قبلاً به یه حساب دیگه وصل شده' } as Record<string, string>)[authError] || 'با GitHub وارد نشدی؛ دوباره امتحان کن';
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
  description="این صفحه خصوصی است و در نتایج جست وجو نمی آید."
  path="/auth"
  robots={ROBOTS_PRIVATE}
/>


<section class="page-wrap auth-page">
  <div class="form-card auth-card">
    <span class="eyebrow">RITRO ACCOUNT</span>
    <h1>{locale === 'en' ? 'Sign in to Ritro' : 'وارد ریتروهاب شو'}</h1>
    <p class="auth-intro">
      {locale === 'en'
        ? 'Ritro signs you in with a verified GitHub or Steam account. No email or password is asked for.'
        : 'برای ورود به ریتروهاب فقط یک حساب تأییدشده گیتهاب یا استیم لازم است؛ ایمیل و رمز نمی خواهیم'}
    </p>
    <div class="auth-provider-list">
      <a class="auth-provider github" href={loginHref('github')} rel="nofollow">
        <span>GitHub</span>
        <small>{locale === 'en' ? 'Continue with GitHub' : 'ورود با گیتهاب'}</small>
      </a>
      <a class="auth-provider steam" href={loginHref('steam')} rel="nofollow">
        <span>Steam</span>
        <small>{locale === 'en' ? 'Continue with Steam' : 'ورود با استیم'}</small>
      </a>
    </div>
    {#if !githubReady && !steamReady}
      <p class="notice" role="status">
        {locale === 'en'
          ? 'Sign-in is not configured on the server yet. The site owner must set the GitHub OAuth and Steam keys in the server environment.'
          : 'ورود هنوز روی سرور تنظیم نشده. مدیر سایت باید کلید های OAuth گیت هاب و Steam رو تو محیط سرور بذاره'}
      </p>
    {/if}
    {#if error}<p class="error" role="alert">{error}</p>{/if}
    <AuthExtras {locale} />
    <div class="notice auth-security-note">
      {locale === 'en'
        ? 'Ritro never receives your GitHub or Steam password. Steam identity is verified with OpenID and GitHub with the official OAuth flow, on the server side.'
        : 'ریتروهاب رمز گیتهاب یا استیم رو نمی گیرد. هویت Steam با OpenID و هویت GitHub با همون OAuth رسمی، سمت سرور چک می شه'}
    </div>
  </div>
</section>

<style>
.auth-provider-list{display: grid;grid-template-columns: repeat(2,minmax(0,1fr));gap: 10px;margin: 18px 0}.auth-provider{display: flex;flex-direction: column;gap: 4px;padding: 16px;border:0;border-radius:0;background: var(--surface-2);color: var(--ink);text-decoration: none;text-align: center}.auth-provider span{font-weight: 800;font-size:var(--fs-h3)}.auth-provider small{font-size:var(--fs-cap);color: var(--w-56)}.auth-provider:hover{background: var(--surface-3);color: var(--accent,var(--ink))}.auth-provider.steam{background: var(--surface-2)}.auth-provider.github{background: var(--surface-2)}@media(max-width:520px){.auth-provider-list{grid-template-columns: 1fr}.auth-provider{padding:14px;min-height:56px}}
</style>
