/**
 * The weblog's notes, in one place: the /weblog list and /weblog/<slug> read the same array,
 * so a card and its own page can never drift apart.
 *
 * These are the four notes the site has written so far. There is no publish date and no
 * image for any of them in the package, so neither the page nor the Article markup invents
 * one: an Article without datePublished is honest, a made-up date is not.
 */
export type Note = {
  slug: string;
  tag: string;
  titleFa: string;
  titleEn: string;
  textFa: string;
  textEn: string;
  /** The section this note points at, and the words the link carries. */
  href: string;
  linkFa: string;
  linkEn: string;
};

export const notes: Note[] = [
  {
    slug: 'ritro-website-only',
    tag: 'RITRO / PRODUCT',
    titleFa: 'Ritro از اینجا به بعد؛ همه‌چیز روی وب',
    titleEn: 'Ritro from here on: a web-first platform',
    textFa:
      'از این به بعد Ritro روی وب تمرکز می‌کنه: حساب کاربری، دایرکتوری دانلود مود و فارسی‌ساز و مدیریت محتوا.',
    textEn:
      'Ritro focuses on the web: accounts, the downloads directory for mods and localizations, and content management.',
    href: '/downloads?kind=game',
    linkFa: 'بازی‌های ثبت‌شده رو ببین',
    linkEn: 'See the recorded games'
  },
  {
    slug: 'mods-and-localizations',
    tag: 'RITRO / GUIDES',
    titleFa: 'مود و فارسی‌ساز رو از یه کاتالوگ پیدا کن',
    titleEn: 'Find mods and localizations from one catalog',
    textFa:
      'صفحهٔ مود‌ها و فارسی‌سازها برای پیدا کردن پروژه‌ها و نسخه‌هاست؛ منابع بیرونی هم جدا از کاتالوگ اصلی نشون داده می‌شن.',
    textEn:
      'Ritro keeps its own catalog distinct while surfacing supported external mod sources in the same discovery flow.',
    href: '/downloads?kind=mod',
    linkFa: 'برو سراغ مود‌ها',
    linkEn: 'Go to the mods'
  },
  {
    slug: 'community',
    tag: 'RITRO / COMMUNITY',
    titleFa: 'هر مطلب، یک صفحهٔ کامل',
    titleEn: 'Every listing gets its own page',
    textFa:
      'هر بازی، مود یا فارسی‌ساز صفحهٔ خودش رو داره: منبع، تصاویر، سیستم مورد نیاز و پیشنهادی، پارت‌های دانلود و مطالب مرتبط.',
    textEn:
      'Every game, mod or localization has its own page: source, gallery, requirements, download parts and related items.',
    href: '/downloads',
    linkFa: 'دایرکتوری دانلود رو ببین',
    linkEn: 'Open the downloads directory'
  },
  {
    slug: 'support-ritro',
    tag: 'RITRO / SUPPORT',
    titleFa: 'اگه Ritro به کارت می‌آد، حمایتش کن',
    titleEn: 'If Ritro helps you, support it',
    textFa:
      'نگهداری سایت و توسعهٔ پروژه هزینه داره. اگه خواستی، از راه حمایت رسمی Ritro استفاده کن.',
    textEn:
      'Hosting and development have real costs. If you want to help, use Ritro’s configured support link.',
    href: '/about',
    linkFa: 'دربارهٔ ریتروهاب و راه‌های تماس',
    linkEn: 'Read about Ritro and how to reach it'
  }
];

export function findNote(slug: string): Note | null {
  return notes.find((note) => note.slug === slug) ?? null;
}
