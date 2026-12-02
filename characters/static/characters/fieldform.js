// Builds the description text in the browser. Nothing is sent anywhere.
(function () {
  var form = document.getElementById("field-form");
  var result = document.getElementById("result");
  var output = document.getElementById("result-text");
  var nothing = document.getElementById("nothing");
  var status = document.getElementById("copy-status");

  function lines() {
    var out = [];
    form.querySelectorAll("fieldset.field").forEach(function (field) {
      var values = [];
      field.querySelectorAll("input, textarea").forEach(function (el) {
        if (el.type === "radio" || el.type === "checkbox") { if (el.checked && el.value) values.push(el.value); }
        else if (el.value.trim()) values.push(el.value.trim());
      });
      if (!values.length) return;
      var unit = field.dataset.unit ? " " + field.dataset.unit : "";
      out.push(field.dataset.label + ": " + values.join(", ") + unit);
    });
    return out;
  }

  document.getElementById("make-text").addEventListener("click", function () {
    var found = lines();
    status.textContent = "";
    nothing.textContent = found.length ? "" : nothing.dataset.message;
    result.hidden = !found.length;
    if (!found.length) return;
    output.value = found.join("\n") + "\n\nCharacters: https://fungalcharacters.org/";
    output.focus();
  });

  document.getElementById("copy-text").addEventListener("click", function (event) {
    var done = function () { status.textContent = event.target.dataset.done; };
    output.select();
    var failed = function () { status.textContent = event.target.dataset.failed; };
    if (navigator.clipboard) navigator.clipboard.writeText(output.value).then(done, failed);
    else if (document.execCommand("copy")) done(); else failed();
  });

  form.addEventListener("reset", function () {
    result.hidden = true; nothing.textContent = "";
    setTimeout(update, 0);
  });

  // 2026-12-02: a closed list shows what was chosen; a bar at the bottom counts what is filled in and makes the
  // description from anywhere on the page.
  var progress = document.getElementById("progress");
  var bar = document.getElementById("progress-bar");
  var chosenPrefix = form.dataset.chosen || "Chosen:";
  function update() {
    form.querySelectorAll("details.long-options").forEach(function (d) {
      var picked = Array.prototype.filter.call(d.querySelectorAll("input"), function (el) { return el.checked && el.value; })
        .map(function (el) { return el.value; });
      var chosen = d.querySelector(".sum-chosen"), plain = d.querySelector(".sum-default");
      chosen.hidden = !picked.length; plain.hidden = !!picked.length;
      chosen.textContent = picked.length ? chosenPrefix + " " + picked.join(", ") : "";
    });
    var n = lines().filter(function (line) { return line.indexOf(form.dataset.notes || "\u0000") !== 0; }).length;
    progress.textContent = n === 0 ? progress.dataset.none : n === 1 ? progress.dataset.one : progress.dataset.many.replace("{n}", n);
  }
  if (bar) {
    bar.hidden = false;
    form.addEventListener("input", update);
    form.addEventListener("change", update);
    update();
    document.getElementById("make-text-2").addEventListener("click", function () {
      document.getElementById("make-text").click();
      if (!result.hidden) result.scrollIntoView({ behavior: "smooth", block: "start" });
      else nothing.scrollIntoView({ behavior: "smooth", block: "center" });
    });
  }

  // Open every list of options on paper, then put them back.
  var opened = [];
  window.addEventListener("beforeprint", function () {
    opened = Array.prototype.filter.call(form.querySelectorAll("details"), function (d) { return !d.open; });
    opened.forEach(function (d) { d.open = true; });
  });
  window.addEventListener("afterprint", function () { opened.forEach(function (d) { d.open = false; }); });
  document.getElementById("print-sheet").addEventListener("click", function () { window.print(); });
})();
