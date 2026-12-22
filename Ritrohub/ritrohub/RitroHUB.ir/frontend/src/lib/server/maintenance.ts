/**
 * Release 118: the page the public sees while maintenance mode is on.
 *
 * hooks.server.ts returns this as a 503 HTML response (no SvelteKit app boot, no API
 * calls). Black ground, square corners, accent #EAEAEA, the owner's cat in the middle
 * and the message in the site's pixel display face (Sorena).
 */
export const MAINTENANCE_MESSAGE = 'داریم سایت و لانچر رو درست میکنیم برای اینکه صفحه خراب نبینی فعلا سایت دید عموم پنهانه';

export function maintenanceHtml(): string {
  return `<!doctype html>
<html lang="fa" dir="rtl">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <meta name="theme-color" content="#000000" />
    <meta name="robots" content="noindex, nofollow" />
    <title>در حال تعمیر | ریتروهاب</title>
    <link rel="icon" type="image/png" sizes="32x32" href="/assets/brand/website/ritrohub-tile-32.png?v=4" />
    <style>
      @font-face{font-family:'Ritro Sorena';src:url('/assets/fonts/Sorena-Normal.woff2') format('woff2');font-weight:400;font-display:swap}
      *{box-sizing:border-box;border-radius:0}
      html,body{margin:0;min-height:100%;background:#000;color:#EAEAEA}
      body{display:grid;place-items:center;min-height:100vh;min-height:100dvh;padding:32px 16px;text-align:center;font-family:'Ritro Sorena','Ritro Estedad',Tahoma,system-ui,sans-serif}
      main{display:flex;flex-direction:column;align-items:center;gap:32px;max-width:680px}
      .cat{display:block;width:min(52vw,240px);height:auto;aspect-ratio:1/1;object-fit:contain}
      .message{margin:0;color:#EAEAEA;font-family:'Ritro Sorena','Ritro Estedad',Tahoma,system-ui,sans-serif;font-size:clamp(18px,2.6vw,28px);font-weight:400;line-height:1.9;letter-spacing:0}
    </style>
  </head>
  <body>
    <main>
      <img class="cat" src="/assets/maintenance-cat.webp" alt="ریتروهاب" width="256" height="256" decoding="async" />
      <p class="message">${MAINTENANCE_MESSAGE}</p>
    </main>
  </body>
</html>`;
}
