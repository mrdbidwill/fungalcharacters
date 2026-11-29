// Reviewing a description, mostly for phones: look at a photo without losing your place, and Save without losing it.
// Without JavaScript the photo links open the photo, and Save returns to the top of the page.
(function () {
  var words = document.querySelector("[data-close]");
  var dialog = document.createElement("dialog");
  dialog.className = "photo-peek";
  if (typeof dialog.showModal === "function") {
    var close = document.createElement("button");
    close.type = "button";
    var image = document.createElement("img");
    dialog.append(close, image);
    document.body.append(dialog);
    var opener = null;
    var shut = function () { dialog.close(); };
    close.addEventListener("click", shut);
    image.addEventListener("click", shut);
    dialog.addEventListener("close", function () { if (opener) opener.focus({preventScroll: true}); });
    document.addEventListener("click", function (event) {
      var link = event.target.closest("a.peek");
      if (!link) return;
      event.preventDefault();
      opener = link;
      image.src = link.href;
      image.alt = link.dataset.caption;
      close.textContent = (words ? words.dataset.close : "Close") + " " + link.dataset.caption;
      dialog.showModal();
    });
  }

  // Parts closed by the reader stay closed on this device.
  var closedKey = "review-closed:" + location.pathname;
  var closed = [];
  try { closed = JSON.parse(localStorage.getItem(closedKey)) || []; } catch (e) {}
  document.querySelectorAll("details.part").forEach(function (part) {
    if (closed.indexOf(part.dataset.part) >= 0) part.open = false;
    part.addEventListener("toggle", function () {
      var now = Array.prototype.filter.call(document.querySelectorAll("details.part"), function (d) { return !d.open; })
        .map(function (d) { return d.dataset.part; });
      try { localStorage.setItem(closedKey, JSON.stringify(now)); } catch (e) {}
    });
  });

  var bar = document.querySelector(".savebar");
  if (!bar) return;
  var key = "review-place:" + location.pathname;
  bar.closest("form").addEventListener("submit", function (event) {
    var button = event.submitter;
    if (button && button.value === "save") {
      try { sessionStorage.setItem(key, String(window.scrollY)); } catch (e) {}
    }
  });
  var place = null;
  try { place = sessionStorage.getItem(key); sessionStorage.removeItem(key); } catch (e) {}
  if (place !== null) {
    window.scrollTo(0, Number(place));
    var status = bar.querySelector(".save-status");
    setTimeout(function () { status.textContent = status.dataset.saved; }, 200);
  }
})();
