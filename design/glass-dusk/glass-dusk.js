/* Glass Dusk · پروتوتایپ سایت ریتروهاب
   جابه جایی نماها، انتخاب بازی در کتابخانه، رنگ اکسنت از روی کاور،
   صحنه و بخش های فروشگاه، جستجوی جدول و دیوار و فیلتر دانلودها. */
(function () {
  'use strict';

  var CDN = 'https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/';

  // ------------------------------------------------------------ بازی ها
  var GAMES = {
    wukong: {
      name: 'Black Myth: Wukong', cover: CDN + 'covers/156-22cfa435.jpg', art: CDN + 'gallery/156-e7680051.jpg',
      kind: 'فارسی ساز', genre: 'اکشن، نقش آفرینی', score: 'خیلی مثبت', pct: '۹۸٪', votes: '۶۴۰', date: '۱۴۰۴',
      size: '۲۸ مگ', off: '٪۲۰', was: '۱۲۲٬۰۰۰', now: '۹۸٬۰۰۰',
      desc: 'فارسی ساز کامل بازی با متن روان و دکمه های انگلیسی سر جای خودشان؛ هماهنگ با داستان اصلی و بدون سانسور.',
      tags: ['فارسی ساز', 'اکشن', 'نقش آفرینی', 'بدون سانسور'],
      shots: [CDN + 'gallery/156-e7680051.jpg', CDN + 'covers/156-22cfa435.jpg']
    },
    ln3: {
      name: 'Little Nightmares III', cover: CDN + 'covers/110-378c85ff.jpg', art: CDN + 'gallery/110-c0ef323a.jpg',
      kind: 'بازی', genre: 'ترسناک، پازل، ماجراجویی', score: 'خیلی مثبت', pct: '۹۶٪', votes: '۲۸۴', date: '۱۴۰۴',
      size: '۲.۱ گیگ', off: '', was: '', now: 'رایگان',
      desc: 'یک دنیای ترسناک و پیچیده؛ این بار با دو نفر هم می شود رفت تو دل کابوس. نسخه کامل بازی، بخش به بخش، روی سرور ریترو.',
      tags: ['بازی', 'ترسناک', 'پازل', 'دو نفره'],
      shots: [CDN + 'gallery/110-c0ef323a.jpg', CDN + 'gallery/110-061a2bac.jpg']
    },
    rayman: {
      name: 'Rayman Legends Retold', cover: CDN + 'covers/109-e58a0c97.jpg',
      kind: 'بازی', genre: 'پلتفرمر', score: 'بسیار مثبت', pct: '۹۴٪', votes: '۳۱۲', date: '۱۴۰۴',
      size: '۶.۴ گیگ', off: '٪۴۰', was: '۲۴۹٬۰۰۰', now: '۱۴۹٬۰۰۰',
      desc: 'پلتفرمر رنگارنگ و پرانرژی با بخش های جدا برای دانلود؛ هر مرحله یک ایده تازه و موسیقی هماهنگ.',
      tags: ['بازی', 'پلتفرمر', 'دو نفره'],
      shots: [CDN + 'covers/109-e58a0c97.jpg']
    },
    solarpunk: {
      name: 'Solarpunk', cover: CDN + 'covers/112-b015e995.jpg',
      kind: 'بازی', genre: 'بقا، ساخت و ساز', score: 'مثبت', pct: '۸۶٪', votes: '۱۹۸', date: '۱۴۰۴',
      size: '۳.۸ گیگ', off: '٪۲۵', was: '۳۴۹٬۰۰۰', now: '۲۶۲٬۰۰۰',
      desc: 'جزیره ای آفتابی با مزرعه های شناور؛ بساز، بکار و با دوستانت روی بالون زندگی کن.',
      tags: ['بازی', 'بقا', 'ساخت و ساز'],
      shots: [CDN + 'covers/112-b015e995.jpg']
    },
    spire2: {
      name: 'Slay the Spire 2', cover: CDN + 'covers/142-1e609bc1.jpg',
      kind: 'بازی', genre: 'کارتی، روگلایک', score: 'بسیار مثبت', pct: '۹۲٪', votes: '۴۵۶', date: '۱۴۰۵',
      size: '۱.۹ گیگ', off: '٪۲۰', was: '۲۱۹٬۰۰۰', now: '۱۷۵٬۰۰۰',
      desc: 'کارت بچین، دشمن ها را یکی یکی کنار بزن و هر بار با آرایش تازه ای از کارت ها برگرد.',
      tags: ['بازی', 'کارتی', 'روگلایک'],
      shots: [CDN + 'covers/142-1e609bc1.jpg']
    },
    pvz: {
      name: 'Plants vs. Zombies: Replanted', cover: CDN + 'covers/25-c1568e57.jpg',
      kind: 'بازی', genre: 'برج دفاعی', score: 'مثبت', pct: '۸۸٪', votes: '۲۱۰', date: '۱۴۰۴',
      size: '۱.۹ گیگ', off: '', was: '', now: '۱۹۹٬۰۰۰',
      desc: 'همان باغ همیشگی با گرافیک تازه؛ گیاه هایت را بچین و جلوی موج زامبی ها بایست.',
      tags: ['بازی', 'برج دفاعی', 'خانوادگی'],
      shots: [CDN + 'covers/25-c1568e57.jpg']
    },
    hitman: {
      name: 'HITMAN World of Assassination', cover: CDN + 'covers/151-bbedbca8.jpg',
      kind: 'فارسی ساز', genre: 'مخفی کاری', score: 'بسیار مثبت', pct: '۹۴٪', votes: '۳۸۰', date: '۱۴۰۴',
      size: '۳۱ مگ', off: '٪۵۰', was: '۴۹٬۰۰۰', now: '۲۵٬۰۰۰',
      desc: 'فارسی ساز کامل با رابط کاربری فارسی و نام های اصلی؛ دیالوگ ها و هدف ها خوانا و بی ابهام.',
      tags: ['فارسی ساز', 'مخفی کاری', 'اکشن'],
      shots: [CDN + 'covers/151-bbedbca8.jpg']
    },
    bl4: {
      name: 'Borderlands 4', cover: CDN + 'covers/148-d63dce37.jpg',
      kind: 'فارسی ساز', genre: 'تیراندازی', score: 'مثبت', pct: '۸۴٪', votes: '۲۶۸', date: '۱۴۰۴',
      size: '۵۸ مگ', off: '٪۳۰', was: '۱۴۹٬۰۰۰', now: '۱۰۴٬۰۰۰',
      desc: 'فارسی ساز پولی؛ خرید از صفحه منبع انجام می شود و فایل بلافاصله بعد از تایید به حسابت می آید.',
      tags: ['فارسی ساز', 'تیراندازی', 'لوت شوتر'],
      shots: [CDN + 'covers/148-d63dce37.jpg']
    },
    mk1: {
      name: 'Mortal Kombat 1', cover: CDN + 'covers/154-99063568.jpg',
      kind: 'فارسی ساز', genre: 'مبارزه ای', score: 'مثبت', pct: '۸۶٪', votes: '۳۰۲', date: '۱۴۰۴',
      size: '۴۲ مگ', off: '٪۳۵', was: '۶۹٬۰۰۰', now: '۴۵٬۰۰۰',
      desc: 'فارسی ساز منو، رابط کاربری و دیالوگ ها با نام های اصلی؛ دکمه ها انگلیسی سر جای خودشان مانده اند.',
      tags: ['فارسی ساز', 'مبارزه ای'],
      shots: [CDN + 'covers/154-99063568.jpg']
    },
    hk: {
      name: 'Hollow Knight', cover: CDN + 'covers/4-d005231d.jpg',
      kind: 'بازی', genre: 'مترویدوانیا', score: 'بسیار مثبت', pct: '۹۸٪', votes: '۷۲۰', date: '۱۴۰۳',
      size: '۱.۲ گیگ', off: '', was: '', now: '۱۸۹٬۰۰۰',
      desc: 'یک پادشاهی زیرزمینی با هزار راه پنهان؛ دست و پا بزن، بجنگ و راز حشرات را پیدا کن.',
      tags: ['بازی', 'مترویدوانیا', 'اکشن'],
      shots: [CDN + 'covers/4-d005231d.jpg']
    },
    styx: {
      name: 'Styx: Shards of Darkness', cover: CDN + 'covers/160-1aca5156.jpg',
      kind: 'فارسی ساز', genre: 'مخفی کاری', score: 'مثبت', pct: '۸۰٪', votes: '۱۴۲', date: '۱۴۰۳',
      size: '۲۴ مگ', off: '', was: '', now: '۲۹٬۰۰۰',
      desc: 'فارسی ساز گابلین زیرک؛ متن ها گفتاری و هماهنگ با طنز بازی.',
      tags: ['فارسی ساز', 'مخفی کاری', 'فانتزی'],
      shots: [CDN + 'covers/160-1aca5156.jpg']
    },
    gd: {
      name: 'Geometry Dash', cover: CDN + 'covers/162-13fe9a04.jpg',
      kind: 'بازی', genre: 'ریتم', score: 'بسیار مثبت', pct: '۹۰٪', votes: '۵۱۰', date: '۱۴۰۴',
      size: '۲۲۰ مگ', off: '٪۲۰', was: '۸۹٬۰۰۰', now: '۷۱٬۰۰۰',
      desc: 'با آهنگ جلو برو، از خارها بپر و مرحله های ساخته خودت را به بقیه نشان بده.',
      tags: ['بازی', 'ریتم', 'سکوبازی'],
      shots: [CDN + 'covers/162-13fe9a04.jpg']
    },
    repo: {
      name: 'R.E.P.O.', cover: CDN + 'covers/135-9abdf525.jpg',
      kind: 'فارسی ساز', genre: 'ترسناک گروهی', score: 'مثبت', pct: '۹۰٪', votes: '۲۳۴', date: '۱۴۰۴',
      size: '۱۹ مگ', off: '٪۴۰', was: '۲۹٬۰۰۰', now: '۱۷٬۰۰۰',
      desc: 'فارسی ساز بازی ترسناک گروهی با متن گفتاری؛ سه نفره برو، جنس جمع کن و سالم برگرد.',
      tags: ['فارسی ساز', 'ترسناک', 'گروهی'],
      shots: [CDN + 'covers/135-9abdf525.jpg']
    },
    crimson: {
      name: 'Crimson Desert Enhanced', cover: CDN + 'covers/140-84906ad5.jpg',
      kind: 'فارسی ساز', genre: 'نقش آفرینی', score: 'مثبت', pct: '۸۲٪', votes: '۱۷۰', date: '۱۴۰۵',
      size: '۳۶ مگ', off: '٪۱۵', was: '۷۹٬۰۰۰', now: '۶۷٬۰۰۰',
      desc: 'فارسی ساز نسخه Enhanced با متن هماهنگ و داستان دست نخورده.',
      tags: ['فارسی ساز', 'نقش آفرینی', 'اکشن'],
      shots: [CDN + 'covers/140-84906ad5.jpg']
    },
    re6: {
      name: 'Resident Evil 6', cover: CDN + 'covers/155-f67ed5ab.jpg',
      kind: 'بازی', genre: 'اکشن، ترسناک', score: 'مثبت', pct: '۸۲٪', votes: '۲۰۵', date: '۱۴۰۳',
      size: '۸.۲ گیگ', off: '', was: '', now: '۱۲۹٬۰۰۰',
      desc: 'چهار کمپین به هم پیوسته با اکشن پرسرعت و ترس همیشگی؛ به صورت چهار بخش جدا.',
      tags: ['بازی', 'اکشن', 'ترسناک'],
      shots: [CDN + 'covers/155-f67ed5ab.jpg']
    },
    darksiders: {
      name: 'Darksiders Genesis', cover: CDN + 'covers/159-f583f425.jpg',
      kind: 'بازی', genre: 'اکشن', score: 'مثبت', pct: '۸۴٪', votes: '۱۶۴', date: '۱۴۰۴',
      size: '۵.۱ گیگ', off: '', was: '', now: '۱۴۹٬۰۰۰',
      desc: 'دید ایزومتریک از دنیای دارک سایدرز؛ دو نفر با هم یا تنها بازی کن.',
      tags: ['بازی', 'اکشن', 'دو نفره'],
      shots: [CDN + 'covers/159-f583f425.jpg']
    },
    skyrimvr: {
      name: 'The Elder Scrolls V: Skyrim VR', cover: CDN + 'covers/152-af6c968e.jpg',
      kind: 'بازی', genre: 'نقش آفرینی', score: 'مثبت', pct: '۸۰٪', votes: '۱۵۰', date: '۱۴۰۳',
      size: '۱۴ گیگ', off: '٪۴۵', was: '۲۹۹٬۰۰۰', now: '۱۶۴٬۰۰۰',
      desc: 'اسکایریم با هدست واقعیت مجازی؛ دنیای باز کامل با تمام الحاقات.',
      tags: ['بازی', 'نقش آفرینی', 'واقعیت مجازی'],
      shots: [CDN + 'covers/152-af6c968e.jpg']
    },
    bf3: {
      name: 'Battlefield 3', cover: CDN + 'covers/150-7c2242e6.jpg',
      kind: 'بازی', genre: 'تیراندازی', score: 'بسیار مثبت', pct: '۹۲٪', votes: '۴۱۰', date: '۱۴۰۲',
      size: '۱۳ گیگ', off: '٪۳۰', was: '۹۹٬۰۰۰', now: '۶۹٬۰۰۰',
      desc: 'کمپین و چندنفره کلاسیک با ویرایش کامل؛ دو دیسک جدا برای دانلود.',
      tags: ['بازی', 'تیراندازی', 'جنگی'],
      shots: [CDN + 'covers/150-7c2242e6.jpg']
    }
  };

  // --------------------------------------------------- رنگ اکسنت از کاور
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
          accent2: hslCss((h1 + 0.06) % 1, Math.min(s1, 0.7), 0.62)
        };
        accentCache[url] = palette;
        done(palette);
      } catch (err) {
        // کنواس به تصویر دسترسی نداشت؛ اکسنت پیش فرض می ماند
      }
    };
    probe.src = url;
  }

  function applyPalette(scope, palette) {
    if (!scope || !palette) return;
    scope.style.setProperty('--accent', palette.accent);
    scope.style.setProperty('--accent-2', palette.accent2);
  }

  // ------------------------------------------------------------ نماها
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
    if (name === 'library') applyLibraryAccent();
    if (name === 'game') applyGameAccent();
    if (name === 'store') applyStoreAccent();
  }

  tabs.forEach(function (tab) {
    tab.addEventListener('click', function () { showView(tab.getAttribute('data-view')); });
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

  document.addEventListener('click', function (event) {
    var goto = event.target.closest('[data-goto]');
    if (goto) showView(goto.getAttribute('data-goto'));
    var link = event.target.closest('a[href="#"]');
    if (link) event.preventDefault();
  });

  // -------------------------------------------------------------- کتابخانه
  var libraryShell = document.getElementById('libraryShell');
  var libRows = Array.prototype.slice.call(document.querySelectorAll('#lib-games .gd-grow'));
  var libSearch = document.getElementById('lib-search');
  var continueArt = document.getElementById('lib-continue-art');
  var continueName = document.getElementById('lib-continue-name');
  var continueMeta = document.getElementById('lib-continue-meta');
  var continueAchBar = document.getElementById('lib-continue-ach-bar');
  var continueAch = document.getElementById('lib-continue-ach');
  var currentLibCover = libraryShell ? libraryShell.getAttribute('data-cover') : null;

  function applyLibraryAccent() {
    if (!libraryShell || !currentLibCover) return;
    extractPalette(currentLibCover, function (palette) { applyPalette(libraryShell, palette); });
  }

  function selectLibraryRow(row) {
    libRows.forEach(function (r) { r.classList.toggle('is-selected', r === row); });
    var cover = row.getAttribute('data-cover');
    var art = row.getAttribute('data-art') || cover;
    currentLibCover = cover;
    if (continueArt) { continueArt.src = art; continueArt.alt = row.getAttribute('data-name') || ''; }
    if (continueName) continueName.textContent = row.getAttribute('data-name') || '';
    if (continueMeta) continueMeta.textContent = row.getAttribute('data-meta') || '';
    if (continueAch) continueAch.textContent = row.getAttribute('data-ach') || '';
    if (continueAchBar) continueAchBar.style.width = (row.getAttribute('data-pct') || '0') + '%';
    if (libraryShell) libraryShell.style.setProperty('--art', 'url("' + art + '")');
    extractPalette(cover, function (palette) { applyPalette(libraryShell, palette); });
  }

  libRows.forEach(function (row) {
    row.addEventListener('click', function () { selectLibraryRow(row); });
  });

  // رنگ هاور هر ردیف از کاور خودش
  function bindOwnColour(row) {
    row.addEventListener('mouseenter', function () {
      var cover = row.getAttribute('data-cover');
      extractPalette(cover, function (palette) {
        row.style.setProperty('--own', palette.accent);
        row.style.setProperty('--own-2', palette.accent2);
      });
    });
  }
  Array.prototype.slice.call(document.querySelectorAll('.gd-grow')).forEach(bindOwnColour);

  if (libSearch) {
    libSearch.addEventListener('input', function () {
      var q = libSearch.value.trim().toLowerCase();
      libRows.forEach(function (row) {
        var name = (row.getAttribute('data-name') || '').toLowerCase();
        row.hidden = Boolean(q) && name.indexOf(q) === -1;
      });
    });
  }

  // نوار دو هفته در رنگ: نام و ساعت بازی زیر نوار
  var note = document.getElementById('fortnight-note');
  var NOTE_TOTAL = note ? note.textContent : '';
  Array.prototype.slice.call(document.querySelectorAll('.gd-fortnight-bar button')).forEach(function (seg) {
    function show() {
      if (note) note.innerHTML = '<b>' + seg.getAttribute('data-name') + '</b> · ' + seg.getAttribute('data-hours');
    }
    function reset() { if (note) note.textContent = NOTE_TOTAL; }
    seg.addEventListener('mouseenter', show);
    seg.addEventListener('focus', show);
    seg.addEventListener('mouseleave', reset);
    seg.addEventListener('blur', reset);
  });

  // صفحه بازی: لیست سمت راست از همان لیست کتابخانه ساخته می شود
  var gameShell = document.getElementById('gameShell');
  var gameView = document.getElementById('view-game');
  var gameListpane = document.getElementById('game-listpane');
  var libraryList = document.getElementById('library-list');
  if (gameListpane && libraryList) {
    gameListpane.innerHTML = libraryList.innerHTML.replace(/id="[^"]*"/g, '');
    Array.prototype.slice.call(gameListpane.querySelectorAll('.gd-grow')).forEach(function (row) {
      bindOwnColour(row);
      row.addEventListener('click', function () {
        var name = row.getAttribute('data-name');
        showView('library');
        var match = libRows.filter(function (r) { return r.getAttribute('data-name') === name; })[0];
        if (match) selectLibraryRow(match);
      });
    });
  }

  function applyGameAccent() {
    if (!gameView || !gameShell) return;
    extractPalette(gameView.getAttribute('data-cover'), function (palette) {
      applyPalette(gameShell, palette);
    });
  }

  // گالری صفحه بازی
  var mainShot = document.getElementById('game-shot');
  var thumbs = Array.prototype.slice.call(document.querySelectorAll('#view-game .gd-thumb'));
  thumbs.forEach(function (thumb) {
    thumb.addEventListener('click', function () {
      if (mainShot) mainShot.src = thumb.getAttribute('data-src');
      thumbs.forEach(function (t) { t.classList.toggle('is-active', t === thumb); });
    });
  });

  // چیپ های بخش ها: پرش به بخش
  var gameChips = Array.prototype.slice.call(document.querySelectorAll('#view-game .gd-chips .gd-chip'));
  gameChips.forEach(function (chip) {
    chip.addEventListener('click', function () {
      gameChips.forEach(function (c) { c.classList.toggle('is-active', c === chip); });
      var target = document.getElementById(chip.getAttribute('data-target'));
      if (target && target.scrollIntoView) target.scrollIntoView({ block: 'start' });
    });
  });

  // --------------------------------------------------------------- فروشگاه
  var storeShell = document.getElementById('storeShell');
  var storeFront = document.getElementById('storeFront');
  var strip = document.getElementById('store-strip');
  var sceneCover = document.getElementById('scene-cover');
  var sceneTitle = document.getElementById('scene-title');
  var sceneLine = document.getElementById('scene-line');
  var sceneDesc = document.getElementById('scene-desc');
  var sceneTags = document.getElementById('scene-tags');
  var scenePrice = document.getElementById('scene-price');
  var currentScene = 'wukong';

  var SECTIONS = {
    for: ['wukong', 'ln3', 'rayman', 'solarpunk', 'spire2', 'hitman', 'bl4', 'hk', 'mk1', 'crimson', 'repo', 'styx'],
    deals: ['wukong', 'hitman', 'mk1', 'bl4', 'crimson', 'repo', 'rayman', 'solarpunk', 'spire2', 'skyrimvr', 'bf3', 'gd'],
    top: ['wukong', 'ln3', 'hk', 'spire2', 'rayman', 'pvz', 'hitman', 'bf3', 'gd', 're6', 'darksiders', 'styx'],
    new: ['solarpunk', 'crimson', 'bl4', 'mk1', 'repo', 'darksiders', 'styx', 'gd', 'ln3', 'wukong', 'hitman', 'skyrimvr'],
    soon: []
  };

  function priceInner(g, big) {
    var out = '';
    if (g.off) out += '<b>' + g.off + '</b>';
    if (g.was) out += '<s>' + g.was + '</s>';
    out += '<i>' + g.now + (big && g.now !== 'رایگان' ? ' تومان' : '') + '</i>';
    return out;
  }

  function priceHtml(g, big) {
    return '<span class="gd-fr-price' + (big ? ' gd-big' : '') + '">' + priceInner(g, big) + '</span>';
  }

  function renderStrip(key) {
    if (!strip) return;
    var ids = SECTIONS[key] || [];
    if (!ids.length) {
      strip.innerHTML = '<div class="gd-fr-none">فعلا موردی برای نمایش در این بخش نیست.</div>';
      return;
    }
    strip.innerHTML = ids.map(function (id) {
      var g = GAMES[id];
      if (!g) return '';
      return '<a href="#" data-game="' + id + '" title="' + g.name + '" aria-label="' + g.name + '"' +
        (id === currentScene ? ' aria-current="true"' : '') + '>' +
        '<img src="' + g.cover + '" alt="" loading="lazy"></a>';
    }).join('');
  }

  function applyStoreAccent() {
    if (!storeShell) return;
    var cover = GAMES[currentScene] ? GAMES[currentScene].cover : null;
    if (!cover) return;
    extractPalette(cover, function (palette) { applyPalette(storeShell, palette); });
  }

  function setScene(id) {
    var g = GAMES[id];
    if (!g) return;
    currentScene = id;
    if (sceneCover) { sceneCover.src = g.cover; sceneCover.alt = 'کاور ' + g.name; }
    if (sceneTitle) sceneTitle.textContent = g.name;
    if (sceneLine) {
      sceneLine.innerHTML = '<span class="gd-good">' + g.score + '</span><span>' + g.pct + ' از ' + g.votes +
        ' رای</span><i>·</i><span>' + g.kind + '</span><i>·</i><span>' + g.date + '</span>';
    }
    if (sceneDesc) sceneDesc.textContent = g.desc;
    if (sceneTags) {
      var sizeLong = g.size.indexOf('گیگ') > -1 ? g.size.replace('گیگ', 'گیگابایت') : g.size.replace('مگ', 'مگابایت');
      var tags = g.tags.concat([sizeLong]);
      sceneTags.innerHTML = tags.map(function (t) { return '<span class="gd-fr-tag">' + t + '</span>'; }).join('');
    }
    if (scenePrice) scenePrice.innerHTML = priceInner(g, true);
    if (storeFront) storeFront.style.setProperty('--art', 'url("' + (g.art || g.cover) + '")');
    extractPalette(g.cover, function (palette) { applyPalette(storeShell, palette); });
    Array.prototype.slice.call(document.querySelectorAll('#store-strip a')).forEach(function (a) {
      if (a.getAttribute('data-game') === id) a.setAttribute('aria-current', 'true');
      else a.removeAttribute('aria-current');
    });
  }

  if (strip) {
    strip.addEventListener('click', function (event) {
      var a = event.target.closest('a[data-game]');
      if (!a) return;
      event.preventDefault();
      setScene(a.getAttribute('data-game'));
    });
  }

  Array.prototype.slice.call(document.querySelectorAll('.gd-fr-pill[data-section]')).forEach(function (pill) {
    pill.addEventListener('click', function () {
      Array.prototype.slice.call(document.querySelectorAll('.gd-fr-pill[data-section]')).forEach(function (p) {
        p.setAttribute('aria-pressed', p === pill ? 'true' : 'false');
      });
      renderStrip(pill.getAttribute('data-section'));
    });
  });

  // ------------------------------------------------- جستجوی فروشگاه
  var catRows = Array.prototype.slice.call(document.querySelectorAll('#cat-rows .gd-cat-row'));
  var catWall = document.getElementById('cat-wall');
  var catTable = document.getElementById('cat-table');
  var seePic = document.getElementById('see-pic');
  var seeTitle = document.getElementById('see-title');
  var seeLine = document.getElementById('see-line');
  var seeDesc = document.getElementById('see-desc');
  var seeChips = document.getElementById('see-chips');
  var seeShots = document.getElementById('see-shots');
  var seePrice = document.getElementById('see-price');

  function fillSee(id) {
    var g = GAMES[id];
    if (!g) return;
    if (seePic) { seePic.src = g.art || g.cover; seePic.alt = g.name; }
    if (seeTitle) seeTitle.textContent = g.name;
    if (seeLine) {
      seeLine.innerHTML = '<span class="gd-good">' + g.score + '</span><span>' + g.pct + ' از ' + g.votes +
        ' رای</span><i>·</i><span>' + g.kind + '</span>';
    }
    if (seeDesc) seeDesc.textContent = g.desc;
    if (seeChips) seeChips.innerHTML = g.tags.map(function (t) { return '<span>' + t + '</span>'; }).join('');
    if (seeShots) {
      var shots = g.shots && g.shots.length ? g.shots.slice(0, 2) : [g.cover];
      seeShots.classList.toggle('gd-one', shots.length === 1);
      seeShots.innerHTML = shots.map(function (s) { return '<img src="' + s + '" alt="" loading="lazy">'; }).join('');
    }
    if (seePrice) seePrice.innerHTML = priceInner(g, true);
  }

  function selectCatRow(row) {
    catRows.forEach(function (r) { r.classList.toggle('is-active', r === row); });
    fillSee(row.getAttribute('data-game'));
  }

  catRows.forEach(function (row) {
    row.addEventListener('click', function () { selectCatRow(row); });
  });

  if (catWall) {
    catWall.innerHTML = catRows.map(function (row) {
      var g = GAMES[row.getAttribute('data-game')];
      if (!g) return '';
      return '<button class="gd-wall-tile" type="button" data-game="' + row.getAttribute('data-game') +
        '" data-kind="' + row.getAttribute('data-kind') + '" data-deal="' + row.getAttribute('data-deal') + '">' +
        '<img src="' + g.cover + '" alt="" loading="lazy">' +
        '<b>' + g.name + '</b>' +
        '<small>' + g.score + ' ' + g.pct + ' · ' + g.kind + '</small>' +
        priceHtml(g, false) + '</button>';
    }).join('');

    catWall.addEventListener('click', function (event) {
      var tile = event.target.closest('.gd-wall-tile');
      if (!tile) return;
      var id = tile.getAttribute('data-game');
      var row = catRows.filter(function (r) { return r.getAttribute('data-game') === id; })[0];
      if (row) selectCatRow(row);
    });
  }

  Array.prototype.slice.call(document.querySelectorAll('[data-cat-view]')).forEach(function (btn) {
    btn.addEventListener('click', function () {
      var mode = btn.getAttribute('data-cat-view');
      Array.prototype.slice.call(document.querySelectorAll('[data-cat-view]')).forEach(function (b) {
        b.setAttribute('aria-pressed', b === btn ? 'true' : 'false');
      });
      if (catTable) catTable.hidden = mode !== 'table';
      if (catWall) catWall.hidden = mode !== 'wall';
    });
  });

  Array.prototype.slice.call(document.querySelectorAll('[data-cat-filter]')).forEach(function (chip) {
    chip.addEventListener('click', function () {
      var f = chip.getAttribute('data-cat-filter');
      Array.prototype.slice.call(document.querySelectorAll('[data-cat-filter]')).forEach(function (c) {
        c.classList.toggle('is-active', c === chip);
      });
      catRows.forEach(function (row) {
        var ok = f === 'all' ||
          (f === 'loc' && row.getAttribute('data-kind') === 'loc') ||
          (f === 'game' && row.getAttribute('data-kind') === 'game') ||
          (f === 'deal' && row.getAttribute('data-deal') === '1');
        row.hidden = !ok;
      });
      if (catWall) {
        Array.prototype.slice.call(catWall.querySelectorAll('.gd-wall-tile')).forEach(function (tile) {
          var ok = f === 'all' ||
            (f === 'loc' && tile.getAttribute('data-kind') === 'loc') ||
            (f === 'game' && tile.getAttribute('data-kind') === 'game') ||
            (f === 'deal' && tile.getAttribute('data-deal') === '1');
          tile.hidden = !ok;
        });
      }
    });
  });

  // ------------------------------------------------------------ دانلودها
  var dlChips = Array.prototype.slice.call(document.querySelectorAll('[data-dl-filter]'));
  var dlBlocks = Array.prototype.slice.call(document.querySelectorAll('.gd-dl'));
  dlChips.forEach(function (chip) {
    chip.addEventListener('click', function () {
      var filter = chip.getAttribute('data-dl-filter');
      dlChips.forEach(function (c) { c.classList.toggle('is-active', c === chip); });
      dlBlocks.forEach(function (block) {
        block.hidden = !(filter === 'all' || block.getAttribute('data-state') === filter);
      });
    });
  });

  // --------------------------------------------------------------- شروع
  renderStrip('for');
  setScene('wukong');
  if (catRows.length) fillSee('wukong');
  applyGameAccent();
  applyLibraryAccent();
})();
