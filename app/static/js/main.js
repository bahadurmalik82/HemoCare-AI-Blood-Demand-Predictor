/* HemoCare small interactions (Redesign v2, Dec 2026).
   No frameworks, no CDN: compatibility checker, probability
   bars, the mobile sidebar drawer, and auto-dismissing flash
   messages. Everything degrades cleanly without JavaScript —
   the numbers and bars are already in the HTML; the script only
   animates the bars. Numbers are never counted up: the final
   value is printed in the HTML and stays exactly as printed. */
(function () {
  'use strict';

  var reduceMotion = window.matchMedia &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Compatibility checker on the landing page. The data lives in a
  // plain JSON block in the page (not an inline script), so the
  // strict Content-Security-Policy can stay script-src 'self'.
  var select = document.getElementById('compat-select');
  var dataBlock = document.getElementById('compat-data');
  if (select && dataBlock) {
    var compatData = null;
    try {
      compatData = JSON.parse(dataBlock.textContent);
    } catch (err) {
      compatData = null;
    }
    if (compatData) {
      var result = document.getElementById('compat-result');
      var giveEl = document.getElementById('compat-give');
      var receiveEl = document.getElementById('compat-receive');
      select.addEventListener('change', function () {
        var group = select.value;
        if (!group) {
          result.hidden = true;
          return;
        }
        giveEl.textContent = (compatData.compat[group] || []).join(', ');
        receiveEl.textContent = (compatData.donors_for[group] || []).join(', ');
        result.hidden = false;
      });
    }
  }

  // Probability bars on the predict page. The target width is in a
  // data-width attribute (no inline styles, per the CSP); the script
  // sets it after load so the bars animate in.
  var fills = document.querySelectorAll('.prob-fill[data-width]');
  fills.forEach(function (el) {
    var width = parseInt(el.getAttribute('data-width'), 10);
    if (isNaN(width)) { width = 0; }
    if (reduceMotion) {
      el.style.width = width + '%';
    } else {
      requestAnimationFrame(function () {
        el.style.width = width + '%';
      });
    }
  });

  // Numbers are final values printed in the HTML (v2): they are
  // never animated from zero, so a screenshot or a slow device
  // can never catch a wrong intermediate value.

  // Mobile sidebar drawer: hamburger opens it, the backdrop or the
  // Escape key closes it, and resizing to desktop closes it too.
  var menuBtn = document.getElementById('menu-btn');
  var backdrop = document.getElementById('sidebar-backdrop');
  if (menuBtn && backdrop) {
    var body = document.body;
    function openSidebar() {
      body.classList.add('sidebar-open');
      backdrop.hidden = false;
      menuBtn.setAttribute('aria-expanded', 'true');
      menuBtn.setAttribute('aria-label', 'Close navigation');
    }
    function closeSidebar() {
      body.classList.remove('sidebar-open');
      backdrop.hidden = true;
      menuBtn.setAttribute('aria-expanded', 'false');
      menuBtn.setAttribute('aria-label', 'Open navigation');
    }
    menuBtn.addEventListener('click', function () {
      if (body.classList.contains('sidebar-open')) {
        closeSidebar();
      } else {
        openSidebar();
      }
    });
    backdrop.addEventListener('click', closeSidebar);
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && body.classList.contains('sidebar-open')) {
        closeSidebar();
      }
    });
    window.addEventListener('resize', function () {
      if (window.innerWidth > 760 && body.classList.contains('sidebar-open')) {
        closeSidebar();
      }
    });
  }

  // Flash messages fade out after a few seconds.
  var flashes = document.querySelectorAll('.flash');
  if (flashes.length) {
    setTimeout(function () {
      flashes.forEach(function (el) {
        el.style.transition = 'opacity 0.6s ease';
        el.style.opacity = '0';
        setTimeout(function () { el.remove(); }, 650);
      });
    }, 6000);
  }
})();
