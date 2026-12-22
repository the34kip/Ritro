/* Glass Dusk · تعامل ساده پروتوتایپ: جابه جایی نماها، فیلترها و گالری. بدون انیمیشن. */
(function () {
  'use strict';

  // ------------------------------------------------------------ library view
  // نمای کتابخانه در همین فایل ساخته و قبل از بخش صفحه بازی تزریق می شود
  // تا فایل index.html بدون تغییر بمونه و گزینه کتابخانه به نوار بالا اضافه بشه.
  var LIBRARY_HTML = `
  <!-- ============================== LIBRARY ============================== -->
  <section class="view" id="view-library" role="tabpanel" aria-label="کتابخانه" hidden>
    <div class="stage-label"><span>کتابخانه</span><i>دو پنل: لیست بازی ها + پنل اصلی با خوش آمد، آمار، ادامه بازی و قفسه</i></div>
    <div class="frame">
      <div class="site">

        <header class="site-head">
          <a class="brand" href="#" aria-label="ریتروهاب">
            <img class="brand-mark" src="assets/brand/ritro-mark-on-dark-256.png" width="34" height="34" alt="">
            <span class="brand-name">ریتروهاب</span>
            <span class="brand-sub">RITRO</span>
          </a>
          <form class="site-search" role="search" onsubmit="return false">
            <img class="px" src="assets/icons/search.png" width="18" height="18" alt="">
            <input type="search" placeholder="دنبال بازی، فارسی ساز یا مود بگرد" aria-label="جستجو در ریتروهاب">
            <kbd>/</kbd>
          </form>
          <div class="head-actions">
            <button class="btn btn-line btn-sm" type="button"><img class="px" src="assets/icons/heart.png" width="16" height="16" alt="">علاقه مندی ها</button>
            <button class="btn btn-accent btn-sm" type="button">ورود</button>
          </div>
        </header>

        <div class="site-body">
          <aside class="dock" aria-label="منوی اصلی">
            <button class="dock-item" type="button"><img class="px" src="assets/icons/home.png" width="20" height="20" alt=""><span>خانه</span></button>
            <button class="dock-item" type="button"><img class="px" src="assets/icons/gamepad.png" width="20" height="20" alt=""><span>بازی ها</span></button>
            <button class="dock-item" type="button"><img class="px" src="assets/icons/persian-maker.png" width="20" height="20" alt=""><span>فارسی ساز</span></button>
            <button class="dock-item" type="button"><img class="px" src="assets/icons/tag.png" width="20" height="20" alt=""><span>فروشگاه</span></button>
            <button class="dock-item" type="button"><img class="px" src="assets/icons/download.png" width="20" height="20" alt=""><span>دانلودها</span><b class="dock-badge">۳</b></button>
            <span class="dock-gap"></span>
            <button class="dock-item is-active" type="button" aria-current="page"><img class="px" src="assets/icons/library.png" width="20" height="20" alt=""><span>کتابخانه</span></button>
            <button class="dock-item" type="button"><img class="px" src="assets/icons/settings.png" width="20" height="20" alt=""><span>تنظیمات</span></button>
          </aside>

          <div class="page">
            <div class="lib-layout">
              <aside class="lib-list" aria-label="بازی های کتابخانه">
                <div class="lib-list-head">
                  <span class="lib-list-title">کتابخانه من</span>
                  <span class="lib-list-count">۸ بازی</span>
                </div>
                <form class="lib-search" role="search" onsubmit="return false">
                  <img class="px" src="assets/icons/search.png" width="16" height="16" alt="">
                  <input type="search" placeholder="جستجو در کتابخانه" aria-label="جستجو در کتابخانه">
                </form>
                <div class="lib-games">
                  <button class="lib-game is-active" type="button" data-cover="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/110-378c85ff.jpg" data-title="Little Nightmares III" data-meta="فصل ۲ · بخش ۱ از ۳" data-pct="42">
                    <figure><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/110-378c85ff.jpg" alt="" loading="lazy"></figure>
                    <span class="lib-game-info"><b>Little Nightmares III</b><span>۲ ساعت پیش</span></span>
                    <span class="lib-game-pct">۴۲٪</span>
                  </button>
                  <button class="lib-game" type="button" data-cover="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/109-e58a0c97.jpg" data-title="Rayman Legends Retold" data-meta="مرحله ۱۲ از ۴۰" data-pct="30">
                    <figure><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/109-e58a0c97.jpg" alt="" loading="lazy"></figure>
                    <span class="lib-game-info"><b>Rayman Legends Retold</b><span>دیروز</span></span>
                    <span class="lib-game-pct">۳۰٪</span>
                  </button>
                  <button class="lib-game" type="button" data-cover="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/112-b015e995.jpg" data-title="Solarpunk" data-meta="شروع تازه · ۲ ساعت بازی شده" data-pct="12">
                    <figure><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/112-b015e995.jpg" alt="" loading="lazy"></figure>
                    <span class="lib-game-info"><b>Solarpunk</b><span>۳ روز پیش</span></span>
                    <span class="lib-game-pct">۱۲٪</span>
                  </button>
                  <button class="lib-game" type="button" data-cover="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/142-1e609bc1.jpg" data-title="Slay the Spire 2" data-meta="همه بخش ها نصب است" data-pct="100">
                    <figure><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/142-1e609bc1.jpg" alt="" loading="lazy"></figure>
                    <span class="lib-game-info"><b>Slay the Spire 2</b><span>هفته پیش</span></span>
                    <span class="lib-game-pct">۱۰۰٪</span>
                  </button>
                  <button class="lib-game" type="button" data-cover="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/4-d005231d.jpg" data-title="Hollow Knight" data-meta="بازی تمام شده" data-pct="100">
                    <figure><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/4-d005231d.jpg" alt="" loading="lazy"></figure>
                    <span class="lib-game-info"><b>Hollow Knight</b><span>۲ هفته پیش</span></span>
                    <span class="lib-game-pct">۱۰۰٪</span>
                  </button>
                  <button class="lib-game" type="button" data-cover="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/148-d63dce37.jpg" data-title="Borderlands 4" data-meta="فارسی ساز نصب است" data-pct="100">
                    <figure><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/148-d63dce37.jpg" alt="" loading="lazy"></figure>
                    <span class="lib-game-info"><b>Borderlands 4</b><span>۳ هفته پیش</span></span>
                    <span class="lib-game-pct">۱۰۰٪</span>
                  </button>
                  <button class="lib-game" type="button" data-cover="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/156-22cfa435.jpg" data-title="Black Myth: Wukong" data-meta="فارسی ساز نصب است" data-pct="100">
                    <figure><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/156-22cfa435.jpg" alt="" loading="lazy"></figure>
                    <span class="lib-game-info"><b>Black Myth: Wukong</b><span>یک ماه پیش</span></span>
                    <span class="lib-game-pct">۱۰۰٪</span>
                  </button>
                  <button class="lib-game" type="button" data-cover="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/151-bbedbca8.jpg" data-title="HITMAN World of Assassination" data-meta="در حال دانلود · ۱ بخش مانده" data-pct="0">
                    <figure><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/151-bbedbca8.jpg" alt="" loading="lazy"></figure>
                    <span class="lib-game-info"><b>HITMAN World of Assassination</b><span>صف دانلود</span></span>
                    <span class="lib-game-pct">۰٪</span>
                  </button>
                </div>
              </aside>

              <div class="lib-main">
                <header class="lib-greet">
                  <div>
                    <div class="eyebrow"><span class="eyebrow-line"></span>کتابخانه</div>
                    <h1>خوش برگشتی</h1>
                    <p>از همون جایی که موندی ادامه بده؛ سه بازی نیمه کاره داری.</p>
                  </div>
                  <button class="btn btn-accent btn-md" type="button"><img class="px px-dark" src="assets/icons/plus.png" width="16" height="16" alt="">افزودن بازی</button>
                </header>

                <ul class="lib-stats" aria-label="آمار کتابخانه">
                  <li><b>۸</b><span>بازی در کتابخانه</span></li>
                  <li><b>۴۸.۵ ساعت</b><span>زمان بازی</span></li>
                  <li><b>۲۷ از ۶۴</b><span>دستاورد</span></li>
                  <li><b>۳</b><span>نیمه کاره</span></li>
                </ul>

                <section class="lib-continue" id="lib-continue" style="--tint:#7c8cff" aria-label="ادامه بازی">
                  <figure class="lib-continue-cover">
                    <img id="lib-continue-cover" src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/110-378c85ff.jpg" alt="کاور Little Nightmares III" loading="lazy">
                    <span class="tint-bar"></span>
                  </figure>
                  <div class="lib-continue-body">
                    <span class="kind-tag"><span class="tint"></span>ادامه بازی</span>
                    <h2 id="lib-continue-title">Little Nightmares III</h2>
                    <p class="lib-continue-meta"><span id="lib-continue-meta">فصل ۲ · بخش ۱ از ۳</span><span>۲ ساعت و ۱۰ دقیقه بازی شده</span></p>
                    <div class="progress" role="progressbar" aria-valuenow="42" aria-valuemin="0" aria-valuemax="100" aria-label="پیشرفت بازی"><span id="lib-continue-pct" style="width:42%"></span></div>
                    <div class="lib-continue-actions">
                      <button class="btn btn-accent btn-lg" type="button"><img class="px px-dark" src="assets/icons/play.png" width="18" height="18" alt="">ادامه</button>
                      <button class="btn btn-line btn-lg" type="button"><img class="px" src="assets/icons/bookmark.png" width="18" height="18" alt="">صفحه بازی</button>
                    </div>
                  </div>
                </section>

                <section class="block">
                  <div class="section-head">
                    <h2>به تازگی بازی شده</h2>
                    <span class="section-note">آخرین بازی های کتابخانه</span>
                    <button class="more-link" type="button">همه</button>
                  </div>
                  <div class="cover-grid cover-grid-4">
                    <article class="cover-card" style="--tint:#ffb347">
                      <a class="cc-media" href="#" aria-label="Rayman Legends Retold"><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/109-e58a0c97.jpg" alt="" loading="lazy"><span class="cc-tint"></span></a>
                      <h3>Rayman Legends Retold</h3>
                      <div class="cc-meta"><span class="tint"></span><span>۳۰٪</span><i>·</i><span>دیروز</span></div>
                    </article>
                    <article class="cover-card" style="--tint:#7fd6ff">
                      <a class="cc-media" href="#" aria-label="Solarpunk"><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/112-b015e995.jpg" alt="" loading="lazy"><span class="cc-tint"></span></a>
                      <h3>Solarpunk</h3>
                      <div class="cc-meta"><span class="tint"></span><span>۱۲٪</span><i>·</i><span>۳ روز پیش</span></div>
                    </article>
                    <article class="cover-card" style="--tint:#ff6b6b">
                      <a class="cc-media" href="#" aria-label="Slay the Spire 2"><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/142-1e609bc1.jpg" alt="" loading="lazy"><span class="cc-tint"></span></a>
                      <h3>Slay the Spire 2</h3>
                      <div class="cc-meta"><span class="tint"></span><span>تمام شده</span><i>·</i><span>هفته پیش</span></div>
                    </article>
                    <article class="cover-card" style="--tint:#9aa7ff">
                      <a class="cc-media" href="#" aria-label="Hollow Knight"><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/4-d005231d.jpg" alt="" loading="lazy"><span class="cc-tint"></span></a>
                      <h3>Hollow Knight</h3>
                      <div class="cc-meta"><span class="tint"></span><span>تمام شده</span><i>·</i><span>۲ هفته پیش</span></div>
                    </article>
                  </div>
                </section>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </section>
`;

  var MOBILE_LIBRARY_HTML = `
      <!-- phone: library -->
      <div class="phone-wrap">
        <div class="phone-label">کتابخانه</div>
        <div class="phone" style="--tint:#7c8cff">
          <div class="phone-screen">
            <div class="m-status"><span>۱۲:۴۰</span><span>۶۲٪</span></div>
            <header class="m-head">
              <a class="brand" href="#" aria-label="ریتروهاب">
                <img class="brand-mark" src="assets/brand/ritro-mark-on-dark-256.png" width="26" height="26" alt="">
                <span class="brand-name">ریتروهاب</span>
              </a>
              <div class="m-head-actions">
                <button class="icon-btn" type="button" aria-label="جستجو"><img class="px" src="assets/icons/search.png" width="18" height="18" alt=""></button>
                <button class="btn btn-accent btn-xs" type="button">ورود</button>
              </div>
            </header>

            <div class="m-content">
              <div class="m-lib-greet">
                <h1>خوش برگشتی</h1>
                <p>سه بازی نیمه کاره داری.</p>
              </div>

              <ul class="m-lib-stats" aria-label="آمار کتابخانه">
                <li><b>۸</b><span>بازی</span></li>
                <li><b>۴۸.۵ ساعت</b><span>زمان بازی</span></li>
                <li><b>۲۷ / ۶۴</b><span>دستاورد</span></li>
              </ul>

              <section class="m-lib-continue" aria-label="ادامه بازی">
                <figure><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/110-378c85ff.jpg" alt="" loading="lazy"><span class="tint-bar"></span></figure>
                <div class="m-lib-continue-body">
                  <b>Little Nightmares III</b>
                  <span class="game-sub">فصل ۲ · بخش ۱ از ۳</span>
                  <div class="progress"><span style="width:42%"></span></div>
                </div>
                <button class="btn btn-accent btn-sm" type="button" aria-label="ادامه"><img class="px px-dark" src="assets/icons/play.png" width="14" height="14" alt=""></button>
              </section>

              <div class="m-section-head">
                <h2>کتابخانه من</h2>
                <span>۸ بازی</span>
              </div>

              <div class="m-lib-list">
                <div class="m-lib-row">
                  <figure><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/109-e58a0c97.jpg" alt="" loading="lazy"></figure>
                  <span class="m-lib-row-info"><b>Rayman Legends Retold</b><span>دیروز</span></span>
                  <em>۳۰٪</em>
                </div>
                <div class="m-lib-row">
                  <figure><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/112-b015e995.jpg" alt="" loading="lazy"></figure>
                  <span class="m-lib-row-info"><b>Solarpunk</b><span>۳ روز پیش</span></span>
                  <em>۱۲٪</em>
                </div>
                <div class="m-lib-row">
                  <figure><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/142-1e609bc1.jpg" alt="" loading="lazy"></figure>
                  <span class="m-lib-row-info"><b>Slay the Spire 2</b><span>هفته پیش</span></span>
                  <em>۱۰۰٪</em>
                </div>
                <div class="m-lib-row">
                  <figure><img src="https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/4-d005231d.jpg" alt="" loading="lazy"></figure>
                  <span class="m-lib-row-info"><b>Hollow Knight</b><span>۲ هفته پیش</span></span>
                  <em>۱۰۰٪</em>
                </div>
              </div>
            </div>

            <nav class="m-dock" aria-label="منوی موبایل">
              <button class="m-dock-item" type="button"><img class="px" src="assets/icons/home.png" width="20" height="20" alt=""><span>خانه</span></button>
              <button class="m-dock-item" type="button"><img class="px" src="assets/icons/gamepad.png" width="20" height="20" alt=""><span>بازی ها</span></button>
              <button class="m-dock-item" type="button"><img class="px" src="assets/icons/persian-maker.png" width="20" height="20" alt=""><span>فارسی ساز</span></button>
              <button class="m-dock-item is-active" type="button"><img class="px" src="assets/icons/library.png" width="20" height="20" alt=""><span>کتابخانه</span></button>
              <button class="m-dock-item" type="button"><img class="px" src="assets/icons/more.png" width="20" height="20" alt=""><span>بیشتر</span></button>
            </nav>
          </div>
        </div>
      </div>
`;

  (function injectLibrary() {
    var gameSection = document.getElementById('view-game');
    if (!gameSection) return;
    gameSection.setAttribute('data-cover', 'https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/110-378c85ff.jpg');
    var siteTab = document.querySelector('.proto-tab[data-view="site"]');
    if (siteTab && siteTab.parentNode) {
      siteTab.insertAdjacentHTML('afterend', '\n    <button class="proto-tab" type="button" role="tab" aria-selected="false" aria-controls="view-library" data-view="library">کتابخانه</button>');
    }
    gameSection.insertAdjacentHTML('beforebegin', '\n' + LIBRARY_HTML + '\n');

    var mobileView = document.getElementById('view-mobile');
    if (!mobileView) return;
    var phones = mobileView.querySelector('.phones');
    if (phones) phones.insertAdjacentHTML('beforeend', '\n' + MOBILE_LIBRARY_HTML);
    var note = mobileView.querySelector('.stage-label i');
    if (note) note.textContent = 'سه قاب ۳۹۰×۸۴۴: خانه، صفحه بازی و کتابخانه';
  })();

  // پیوندهای نمونه در پروتوتایپ جایی نمی روند
  document.addEventListener('click', function (event) {
    var link = event.target.closest('a[href="#"]');
    if (link) event.preventDefault();
  });

  // ------------------------------------------------------------ proto tabs
  var tabs = Array.prototype.slice.call(document.querySelectorAll('.proto-tab'));
  var views = Array.prototype.slice.call(document.querySelectorAll('.view'));

  function showView(name) {
    tabs.forEach(function (tab) {
      var on = tab.getAttribute('data-view') === name;
      tab.classList.toggle('is-active', on);
      tab.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    views.forEach(function (view) {
      view.hidden = view.id !== 'view-' + name;
    });
    if (name === 'game') applyGameAccent();
    if (name === 'library') applyLibraryAccent();
  }

  tabs.forEach(function (tab) {
    tab.addEventListener('click', function () {
      showView(tab.getAttribute('data-view'));
    });
    tab.addEventListener('keydown', function (event) {
      if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
      var index = tabs.indexOf(tab);
      var next = event.key === 'ArrowRight' ? index + 1 : index - 1;
      if (next < 0) next = tabs.length - 1;
      if (next >= tabs.length) next = 0;
      tabs[next].focus();
      tabs[next].click();
    });
  });

  // -------------------------------------------------------- home type filter
  var homeChips = Array.prototype.slice.call(document.querySelectorAll('#view-site .chips [data-filter]'));
  var homeCards = Array.prototype.slice.call(document.querySelectorAll('#home-grid .cover-card'));

  homeChips.forEach(function (chip) {
    chip.addEventListener('click', function () {
      var filter = chip.getAttribute('data-filter');
      homeChips.forEach(function (c) { c.classList.toggle('is-active', c === chip); });
      homeCards.forEach(function (card) {
        card.hidden = !(filter === 'all' || card.getAttribute('data-kind') === filter);
      });
    });
  });

  // ------------------------------------------------------------- game gallery
  var mainShot = document.getElementById('game-shot');
  var thumbs = Array.prototype.slice.call(document.querySelectorAll('#view-game .thumb'));
  thumbs.forEach(function (thumb) {
    thumb.addEventListener('click', function () {
      if (!mainShot) return;
      mainShot.src = thumb.getAttribute('data-src');
      thumbs.forEach(function (t) { t.classList.toggle('is-active', t === thumb); });
    });
  });

  // ------------------------------------------------------------ store filter
  var railItems = Array.prototype.slice.call(document.querySelectorAll('.store-rail [data-store-filter]'));
  var storeRows = Array.prototype.slice.call(document.querySelectorAll('.store-rows .store-row'));
  var storeMain = document.querySelector('.store-main');

  function storeEmpty(message, show) {
    if (!storeMain) return;
    var note = storeMain.querySelector('.store-empty');
    if (!note) {
      note = document.createElement('p');
      note.className = 'store-empty note-block';
      storeMain.appendChild(note);
    }
    note.textContent = message;
    note.hidden = !show;
  }

  railItems.forEach(function (item) {
    item.addEventListener('click', function () {
      var filter = item.getAttribute('data-store-filter');
      railItems.forEach(function (r) { r.classList.toggle('is-active', r === item); });
      var shown = 0;
      storeRows.forEach(function (row) {
        var visible = filter === 'all' || row.getAttribute('data-kind') === filter;
        row.hidden = !visible;
        if (visible) shown += 1;
      });
      storeEmpty('در این دسته فعلا موردی برای نمایش در پروتوتایپ نیست.', shown === 0);
    });
  });

  // ------------------------------------------------------- per-game accent
  // رنگ اکسنت و لهجه هر صفحه بازی از روی کاور خودش در میاد (بدون بک اند):
  // تصویر روی یک کنواس کوچک کشیده میشه، رنگ غالب و یک رنگ همخانواده حساب میشه
  // و به صورت متغیرهای CSS روی همون نما ست میشه.
  var accentCache = {};

  function rgbToHsl(r, g, b) {
    r /= 255; g /= 255; b /= 255;
    var max = Math.max(r, g, b), min = Math.min(r, g, b);
    var h = 0, s = 0, l = (max + min) / 2;
    if (max !== min) {
      var d = max - min;
      s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
      if (max === r) h = ((g - b) / d + (g < b ? 6 : 0)) / 6;
      else if (max === g) h = ((b - r) / d + 2) / 6;
      else h = ((r - g) / d + 4) / 6;
    }
    return [h, s, l];
  }

  function hslCss(h, s, l) {
    return 'hsl(' + Math.round(h * 360) + ' ' + Math.round(s * 100) + '% ' + Math.round(l * 100) + '%)';
  }

  function extractPalette(url, done) {
    if (!url) return;
    if (accentCache[url]) { done(accentCache[url]); return; }
    var probe = new Image();
    probe.crossOrigin = 'anonymous';
    probe.onload = function () {
      try {
        var canvas = document.createElement('canvas');
        canvas.width = 32; canvas.height = 48;
        var ctx = canvas.getContext('2d');
        ctx.drawImage(probe, 0, 0, 32, 48);
        var data = ctx.getImageData(0, 0, 32, 48).data;
        var buckets = {};
        for (var i = 0; i < data.length; i += 16) {
          if (data[i + 3] < 180) continue;
          var c = rgbToHsl(data[i], data[i + 1], data[i + 2]);
          if (c[1] < 0.16 || c[2] < 0.08 || c[2] > 0.94) continue;
          var key = Math.floor(c[0] * 24);
          var weight = c[1] * (1 - Math.abs(c[2] - 0.5) * 1.2);
          if (!buckets[key]) buckets[key] = { w: 0, r: 0, g: 0, b: 0 };
          var bucket = buckets[key];
          bucket.w += weight;
          bucket.r += data[i] * weight;
          bucket.g += data[i + 1] * weight;
          bucket.b += data[i + 2] * weight;
        }
        var best = null;
        for (var k in buckets) {
          if (!best || buckets[k].w > best.w) best = buckets[k];
        }
        if (!best || best.w <= 0) return;
        var base = rgbToHsl(best.r / best.w, best.g / best.w, best.b / best.w);
        var h1 = base[0];
        var s1 = Math.max(0.42, Math.min(0.8, base[1] + 0.12));
        var palette = {
          accent: hslCss(h1, s1, 0.72),
          accentInk: '#0b0b0b',
          tint: hslCss(h1, s1, 0.64),
          tint2: hslCss((h1 + 0.055) % 1, Math.min(s1, 0.7), 0.52)
        };
        accentCache[url] = palette;
        done(palette);
      } catch (err) {
        // کنواس دسترسی نداشت؛ اکسنت پیش فرض می مونه
      }
    };
    probe.src = url;
  }

  function applyPalette(scope, palette) {
    if (!scope || !palette) return;
    scope.style.setProperty('--accent', palette.accent);
    scope.style.setProperty('--accent-ink', palette.accentInk);
    scope.style.setProperty('--tint', palette.tint);
    scope.style.setProperty('--tint-2', palette.tint2);
  }

  var gameView = document.getElementById('view-game');
  function applyGameAccent() {
    if (!gameView) return;
    extractPalette(gameView.getAttribute('data-cover'), function (palette) {
      applyPalette(gameView, palette);
    });
  }

  // ------------------------------------------------------------- library view
  var libView = document.getElementById('view-library');
  var libGames = Array.prototype.slice.call(document.querySelectorAll('#view-library .lib-game'));
  var libContinue = document.getElementById('lib-continue');
  var libContinueCover = document.getElementById('lib-continue-cover');
  var libContinueTitle = document.getElementById('lib-continue-title');
  var libContinueMeta = document.getElementById('lib-continue-meta');
  var libContinuePct = document.getElementById('lib-continue-pct');

  function applyLibraryAccent() {
    if (!libView || !libContinueCover) return;
    extractPalette(libContinueCover.getAttribute('src'), function (palette) {
      applyPalette(libView, palette);
    });
  }

  libGames.forEach(function (game) {
    game.addEventListener('click', function () {
      libGames.forEach(function (g) { g.classList.toggle('is-active', g === game); });
      var cover = game.getAttribute('data-cover');
      if (libContinueCover) libContinueCover.src = cover;
      if (libContinueCover) libContinueCover.alt = 'کاور ' + (game.getAttribute('data-title') || '');
      if (libContinueTitle) libContinueTitle.textContent = game.getAttribute('data-title') || '';
      if (libContinueMeta) libContinueMeta.textContent = game.getAttribute('data-meta') || '';
      var pct = parseInt(game.getAttribute('data-pct') || '0', 10);
      if (libContinuePct) libContinuePct.style.width = pct + '%';
      if (libContinue) {
        var bar = libContinue.querySelector('.progress');
        if (bar) bar.setAttribute('aria-valuenow', String(pct));
      }
      extractPalette(cover, function (palette) {
        applyPalette(libView, palette);
        if (libContinue) {
          libContinue.style.setProperty('--tint', palette.tint);
          libContinue.style.setProperty('--tint-2', palette.tint2);
        }
      });
    });
  });

  // -------------------------------------------------------- downloads filter
  var dlChips = Array.prototype.slice.call(document.querySelectorAll('[data-dl-filter]'));
  var dlBlocks = Array.prototype.slice.call(document.querySelectorAll('.dl-block'));

  dlChips.forEach(function (chip) {
    chip.addEventListener('click', function () {
      var filter = chip.getAttribute('data-dl-filter');
      dlChips.forEach(function (c) { c.classList.toggle('is-active', c === chip); });
      dlBlocks.forEach(function (block) {
        var state = block.getAttribute('data-state');
        block.hidden = !(filter === 'all' || state === filter);
      });
    });
  });

  // اکسنت صفحه بازی از قبل حساب میشه تا با باز کردن نما اماده باشه
  applyGameAccent();
})();
