// "Expand all / Collapse all" for pages whose character sections fold (Will, 2026-12-01). An add-on: without
// JavaScript the button does not appear and each section still opens on its own. Markup:
// <div class="expand-all" data-target="CSS selector of the <details>" data-open="Expand all" data-close="Collapse all">
(function () {
  document.querySelectorAll(".expand-all[data-target]").forEach(function (box) {
    var sections = function () { return Array.prototype.slice.call(document.querySelectorAll(box.dataset.target)); };
    if (!sections().length) return;
    var button = document.createElement("button");
    button.type = "button";
    box.appendChild(button);
    var show = function () {
      var allOpen = sections().every(function (d) { return d.open; });
      button.textContent = allOpen ? box.dataset.close : box.dataset.open;
      button.setAttribute("aria-expanded", allOpen ? "true" : "false");
    };
    button.addEventListener("click", function () {
      var open = button.getAttribute("aria-expanded") !== "true";
      sections().forEach(function (d) { d.open = open; });
      show();
    });
    sections().forEach(function (d) { d.addEventListener("toggle", show); });
    show();
  });
})();
