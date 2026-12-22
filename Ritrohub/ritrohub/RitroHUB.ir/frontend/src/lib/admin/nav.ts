/**
 * The panel's map (release 104): four quiet groups and the merged sections.
 * The old drafts/companies/groups/media/reports/feedback/support pages are tabs inside
 * the section that owns them; their old addresses redirect to the right tab.
 */
import type { Capabilities, Overview } from './panel.svelte';

export type CountKey = 'downloads_pending' | 'downloads_approved' | 'reports_open' | 'feedback_open'
  | 'tags_pending' | 'tags_total' | 'tickets_open' | 'sources' | 'sources_active' | 'users'
  | 'submissions_pending' | 'github_projects_pending';

export type NavItem = {
  key: string;
  label: string;
  href: string;
  count?: CountKey;
  cap?: keyof Capabilities;
  hint: string;
};

export type NavGroup = {
  key: 'content' | 'people' | 'site' | 'owner';
  label: string;
  cap?: keyof Capabilities;
  items: NavItem[];
};

export const NAV: NavGroup[] = [
  {
    key: 'content',
    label: 'محتوا',
    items: [
      { key: 'home', label: 'داشبورد', href: '/admin', hint: 'کاری که مونده و شمارش‌ها' },
      { key: 'downloads', label: 'مطلب‌ها', href: '/admin/downloads', count: 'downloads_pending', cap: 'queue', hint: 'صف بررسی، ویرایش و برداشتن از سایت' },
      { key: 'publish', label: 'انتشار', href: '/admin/publish', cap: 'content', hint: 'ثبت یه مطلب تازه در پنج قدم' },
      { key: 'tags', label: 'برچسب‌ها', href: '/admin/tags', count: 'tags_pending', cap: 'tags', hint: 'تأیید، تغییر نام و ادغام' },
      { key: 'bot-files', label: 'فایل‌های ربات', href: '/admin/bot-files', cap: 'content', hint: 'فارسی‌سازهایی که ربات ریت با file_id تلگرام در گروه‌ها می‌فرستد' },
      { key: 'auto-import', label: 'کراول خودکار بازی‌ها', href: '/admin/auto-import', cap: 'content', hint: 'مچ صفحه‌های فشرده Par30Games با استیم و ساختن پیش‌نویس بازی‌ها' }
    ]
  },
  {
    key: 'people',
    label: 'کاربران و پیام‌ها',
    cap: 'users',
    items: [
      { key: 'submissions', label: 'ارسال‌ها', href: '/admin/submissions', count: 'submissions_pending', cap: 'queue', hint: 'مطالب ارسالی از فرم «ارسال مطلب»؛ تأیید، رد و مبلغ' },
      { key: 'github-projects', label: 'پروژه‌های گیت‌هاب', href: '/admin/github-projects', count: 'github_projects_pending', cap: 'queue', hint: 'ریپوهایی که کاربرا برای صفحهٔ پروژه‌های گیت‌هاب فرستادن؛ تأیید یا رد' },
      { key: 'inbox', label: 'صندوق پیام‌ها', href: '/admin/inbox', cap: 'users', hint: 'گزارش لینک خراب، بازخورد و تیکت‌های پشتیبانی' },
      { key: 'users', label: 'کاربران و گروه‌ها', href: '/admin/users', cap: 'users', hint: 'نقش، وضعیت، نشست‌های ورود و گروه‌های بارگذاری' }
    ]
  },
  {
    key: 'site',
    label: 'سایت',
    cap: 'users',
    items: [
      { key: 'sources', label: 'منابع و شرکت‌ها', href: '/admin/sources', hint: 'سایت‌های منبع، لوگوی کلاینت‌ها و شرکت‌ها' },
      { key: 'analytics', label: 'آمار بازدید', href: '/admin/analytics', cap: 'analytics', hint: 'بازدید روزانهٔ سایت، صفحه‌های پربازدید و پربازدیدترین مطلب‌ها' },
      { key: 'identity', label: 'سایت و تبلیغات', href: '/admin/identity', cap: 'ads', hint: 'متن‌های سایت، جایگاه‌های تبلیغ، گالری تصاویر و پیش‌نویس‌ها' }
    ]
  },
  {
    key: 'owner',
    label: 'مالک',
    cap: 'site_content',
    items: [
      { key: 'owner', label: 'فضای مالک', href: '/admin/owner', hint: 'نقش‌ها، لاگ رویدادها و کارهای حساس' }
    ]
  }
];

export function groupsFor(capabilities: Capabilities | null | undefined): NavGroup[] {
  if (!capabilities) return NAV.map((group) => ({ ...group, items: group.items.filter((item) => !item.cap) }));
  return NAV
    .filter((group) => !group.cap || capabilities[group.cap])
    .map((group) => ({ ...group, items: group.items.filter((item) => !item.cap || capabilities[item.cap]) }))
    .filter((group) => group.items.length > 0);
}

export function itemFor(key: string): { group: NavGroup; item: NavItem } | null {
  for (const group of NAV) {
    const item = group.items.find((row) => row.key === key);
    if (item) return { group, item };
  }
  return null;
}

export const fa = (value: number | null | undefined): string => Number(value || 0).toLocaleString('fa-IR');

export function countOf(data: Overview | null, key: CountKey | undefined): number {
  if (!data || !key) return 0;
  const value = (data as unknown as Record<string, number>)[key];
  return Number(value || 0);
}
