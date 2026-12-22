/* Glass Dusk · تعامل ساده پروتوتایپ: جابه جایی نماها، فیلترها و گالری. بدون انیمیشن. */
(function () {
  'use strict';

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
})();
