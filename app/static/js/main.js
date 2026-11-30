/* HemoCare small interactions (Phase 3).
   No frameworks, no CDN: just the compatibility checker on the
   landing page and auto-dismissing flash messages. */
(function () {
  'use strict';

  // Compatibility checker on the landing page.
  var select = document.getElementById('compat-select');
  if (select && window.HEMOCARE_COMPAT && window.HEMOCARE_DONORS_FOR) {
    var result = document.getElementById('compat-result');
    var giveEl = document.getElementById('compat-give');
    var receiveEl = document.getElementById('compat-receive');
    select.addEventListener('change', function () {
      var group = select.value;
      if (!group) {
        result.hidden = true;
        return;
      }
      giveEl.textContent = (window.HEMOCARE_COMPAT[group] || []).join(', ');
      receiveEl.textContent = (window.HEMOCARE_DONORS_FOR[group] || []).join(', ');
      result.hidden = false;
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
