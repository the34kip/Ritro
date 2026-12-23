# هوک های CSS و توكن هايي كه مارك آپ سایت به آن ها تكيه دارد

تاريخ: 2026-12-23 - مبناي خواندن: main در كاميت 57d5321 (پيش از رسيدن فايل `ritro-design-system-r1.css` به main)

با تقسيم 12:47 و 13:01، استايل سراسري (app.css، glass-dusk*.css، card-hover.css، ritro-design-system-r1.css و +layout.svelte) مال هوش مصنوعي سوم است. اين فهرست براي اين است كه وقتي `+layout.svelte` فقط همان يك فايل جديد را وارد مي كند، اين هوك ها در CSS جديد وجود داشته باشند تا ظاهر صفحه ها نشكند.

## مهم ترين مورد: .px-icon

از چند كامپوننت (SiteHeader، Dock، ListRow، SaveButton، ListingPage، DownloadForm) استايل inline `image-rendering:pixelated` حذف شد چون كلاس `.px-icon` روي همان تصويرها هست. اگر CSS جديد قاعده `.px-icon{image-rendering:pixelated}` را نداشته باشد، آيكون هاي پيكسلي محو مي شوند.

- `.px-icon` بايد `image-rendering:pixelated` (و ترجيحا `crisp-edges`) را داشته باشد.
- `.ft-social img` هم بايد `image-rendering:pixelated` داشته باشد (آيكون هاي بله و ربات در SiteFooter ديگر استايل inline ندارند).

## كلاس هاي ساختاري

- هدر: `.site-header` (با كلاس حالت `.is-scrolled` كه توسط SiteHeader اضافه مي شود)، `.header-inner`، `.brand`، `.brand-mark`، `.brand-wordmark`، `.header-search`، `.search-glyph`، `.header-account`، `.account-avatar`، `.account-name`
- داك: `.dock`، `.dock-list`، `.dock-tile` (با `.is-active` و `.is-open`)، `.dock-more`، `.dock-ico`، `.dock-label`، `.dock-popover`، `.dock-more-row`
- قاب صفحه: `.site-shell`، `.site-bg` و لايه هايش، `.skip-link`، `.to-top`، `.page-wrap`، `.page-head`، `.section-head`
- فوتر: `.site-footer`، `.ft-wrap`، `.ft-groups`، `.ft-group`، `.ft-brandrow`، `.ft-brandpair`، `.footer-brand`، `.footer-cat`، `.footer-logotype`، `.powered-by`، `.footer-support`، `.ft-legal`، `.copyright`، `.ft-social`، `.social-bale`، `.social-bot`، `.footer-trust`، `.ft-install`، `.footer-sources`، `.sources-head`، `.sources-list`، `.source-plain`، `.sources-empty`، `.footer-bottom`
- اجزاي عمومي: `.btn` (`.secondary`، `.small`، `.block`)، `.chip`، `.tab`، `.kind`، `.tag`، `.tag-chip`، `.gallery-tab`، `.chip.active`، `.eyebrow`، `.lead`، `.muted`، `.small`، `.card`، `.simple-card`، `.form-card`، `.notice`، `.error`، `.success`، `.empty-state`، `.field`، `.hint`، `.field-error`، `.skeleton`، `.ltr`
- كارت پوستر: `.ptile`، `.ptile-media`، `.ptile-body`، `.ptile-title`، `.ptile-rating`، `.ptile-meta`، `.ptile-kind`، `.ptile-save`، `.ptile-letter`، `.ptile-rank`، `.ptile-star`، `.adult-host`، `.adult-badge`، `.adult-blur`، `.ai-corner`، `.paid-corner`، `.paid-tag`، `.cc-overlay`
- ردي فهرست: `.lrow`، `.lrow-cover`، `.lrow-main`، `.lrow-title`، `.lrow-meta`، `.lrow-actions`، `.lrow-act` (`.primary`)، `.lrow-starplate`، `.lrow-letter`، `.lrow-ad`
- توجه: ListRow هم از كلاس `.ptile-kind` استفاده مي كند؛ پس اين كلاس بايد در CSS سراسري بماند.
- صفحه مطلب: `.dl-page`، `.dl-hero`، `.dl-art`، `.dl-cover`، `.dl-cover-blank`، `.dl-hero-art`، `.dl-hero-logo`، `.dl-hero-kind`، `.dl-cover-rating`، `.dl-plat`، `.plat`، `.dl-headings`، `.dl-title-row`، `.title`، `.dl-seo-lead`، `.dl-publisher`، `.dl-version`، `.dl-meta`، `.dl-badges`، `.dl-kind`، `.dl-ai-badge`، `.dl-paid-badge`، `.dl-updates-tab`، `.dl-hero-rating`، `.dl-actions`، `.dl-action-download`، `.dl-pin`، `.crumb`، `.crumb-back`، `.crumb-sep`، `.crumb-here`، `.gallery-tab`، `.video-cover`، `.video-play`، `.parts`، `.part-copy`، `.crack-copy`، `.copy-row`، `.updates`، `.feed`، `.comments`، `.save-bar`
- پنل مديريت: `.admin-shell`، `.admin-layout`، `.admin-side`، `.side-group`، `.side-link`، `.admin-main`، `.crumbs`، `.admin-head`، `.overview`، `.table-wrap`، `.list-head`، `.list-tools`، `.list-search`، `.row-actions`
- كلاس هايي كه استايل اسكوپ خود كامپوننت ها دارند (با تغيير CSS سراسري از بين نمي روند): `.lrow-label`، `.lrow-title`، `.ptile-title`، `.ptile-rating`، `.ptile-trailer`، `.live-search-*`، `.recent-search-*`، بخش اعظم `.dl-*`

## توكن هايي كه استايل اسكوپ كامپوننت ها مي خواند

`--surface-2`، `--surface-3`، `--ink`، `--paper`، `--accent`، `--accent-ink`، `--accent-icon-filter`، `--w-80`، `--w-72`، `--w-56`، `--w-38`، `--w-24`، `--s2`، `--s4`، `--tap`، `--fs-cap`، `--fs-meta`، `--fs-h3`، `--face-display`، `--face-title`

- `--face-title` در ListRow و ListingPage استفاده شده و اگر در CSS جديد تعريف نشده باشد به فونت پيش فرض برمي گردد؛ بهتر است در CSS جديد تعريف شود.
- `--gd-line-2` در ListingPage فقط به عنوان مقدار جايگزين `var(--gd-line-2, #2c2c2c)` آمده؛ اگر حذف شود همان رنگ ثابت جايگزين مي شود.
- `--tone` توسط خود كامپوننت روي `.dl-cover` ست مي شود و بايد در CSS جديد براي پيشوند حرفي كاور همچنان خوانده شود.

## وضعيت فايل جديد

در آخرين خواندن (main = 57d5321)، فايل `src/ritro-design-system-r1.css` هنوز روي main نيست (404) و `+layout.svelte` هنوز همان app.css و glass-dusk* را وارد مي كند. به محض رسيدن آن، بايد وجود .px-icon، .ft-social img و كلاس هاي بالا بررسي و هر كدام نبود در هماهنگي نوشته شود.
