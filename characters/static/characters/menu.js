// The site menu folds behind a "Menu" button on narrow screens (Will, 2026-12-01: the header filled 40% of a phone's
// first screen). Without JavaScript, or on wider screens, the whole menu shows as before.
(function () {
  var button = document.querySelector(".menu-toggle"), panel = document.getElementById("site-menu");
  if (!button || !panel) return;
  button.addEventListener("click", function () {
    var open = button.getAttribute("aria-expanded") !== "true";
    button.setAttribute("aria-expanded", open ? "true" : "false");
    panel.classList.toggle("open", open);
    button.textContent = open ? button.dataset.close : button.dataset.open;   // "Close" while open (2026-12-06)
  });
})();
