/* Progressive enhancement only. Every form on this site works with JavaScript
   switched off: the select that moves a stage has a real submit button behind
   it, the character counter is a nicety, and the delete form is a normal form. */

(function () {
  "use strict";

  // Move a stage as soon as the select changes. The Move button next to it is
  // the way this works with JavaScript off, so it only disappears once the
  // shortcut is actually in place.
  document.querySelectorAll("[data-autosubmit]").forEach(function (form) {
    var select = form.querySelector("select");
    if (!select) return;
    form.classList.add("js-autosubmit");
    select.addEventListener("change", function () {
      if (select.value) form.submit();
    });
  });

  // Live character count for the notes box.
  document.querySelectorAll("[data-count-for]").forEach(function (out) {
    var field = document.getElementById(out.getAttribute("data-count-for"));
    if (!field) return;
    var update = function () {
      out.textContent = String(field.value.length);
    };
    field.addEventListener("input", update);
    update();
  });

  // Keep the confirm-company box from being submitted by an accidental Enter
  // before the name is typed.
  document.querySelectorAll(".danger-details form").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      var box = form.querySelector("input[name='confirm']");
      if (box && !box.value.trim()) {
        event.preventDefault();
        box.focus();
      }
    });
  });

  // A flash message fades out on its own; it is not the only record of what
  // happened, so losing it costs nothing.
  document.querySelectorAll(".flash").forEach(function (flash) {
    setTimeout(function () {
      flash.style.transition = "opacity .5s ease, transform .5s ease";
      flash.style.opacity = "0";
      flash.style.transform = "translateY(-4px)";
      setTimeout(function () {
        flash.remove();
      }, 520);
    }, 6000);
  });

  // A form submitted twice (double click, impatient Enter) is a duplicate
  // application. Disable the button once the browser has accepted the submit.
  document.querySelectorAll("form").forEach(function (form) {
    form.addEventListener("submit", function () {
      var button = form.querySelector("button[type='submit']");
      if (!button) return;
      setTimeout(function () {
        button.disabled = true;
        button.classList.add("is-disabled");
      }, 0);
    });
  });
})();
