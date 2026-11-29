// Shrinks photos in the browser (which also drops location data), sends them one at a time, and waits for the result.
(function () {
  var waiting = document.getElementById("waiting");
  if (waiting) {
    var timer = setInterval(function () {
      fetch(waiting.dataset.status, {credentials: "same-origin"}).then(function (r) { return r.json(); }).then(function (job) {
        if (job.status === "done" || job.status === "failed") { clearInterval(timer); location.reload(); }
      }).catch(function () {});
    }, 8000);
  }

  var form = document.getElementById("describe-form");
  if (!form) return;
  var status = document.getElementById("d-status");
  var button = form.querySelector("button[type=submit]");
  var token = form.querySelector("[name=csrfmiddlewaretoken]").value;

  function chosen() {
    var files = Array.from(document.getElementById("d-files").files)
      .concat(Array.from(document.getElementById("d-folder").files));
    return files.filter(function (f) { return /^image\//.test(f.type) || /\.(jpe?g|png|heic|webp)$/i.test(f.name); })
      .sort(function (a, b) { return a.name.localeCompare(b.name, undefined, {numeric: true}); });
  }

  function shrink(file) {
    return createImageBitmap(file, {imageOrientation: "from-image"}).then(function (image) {
      var scale = Math.min(1, 1600 / Math.max(image.width, image.height));
      var canvas = document.createElement("canvas");
      canvas.width = Math.round(image.width * scale);
      canvas.height = Math.round(image.height * scale);
      canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
      return new Promise(function (done) { canvas.toBlob(done, "image/jpeg", 0.88); });
    }).catch(function () { throw new Error(form.dataset.unreadable); });
  }

  function post(url, body) {
    return fetch(url, {method: "POST", body: body, credentials: "same-origin", headers: {"X-CSRFToken": token}})
      .then(function (response) {
        return response.json().catch(function () { return {}; }).then(function (data) {
          if (!response.ok) throw new Error(data.error || form.dataset.failed);
          return data;
        });
      });
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var files = chosen();
    var max = Number(form.dataset.max);
    if (!files.length) { status.textContent = form.dataset.none; return; }
    if (files.length > max) { status.textContent = form.dataset.many; return; }
    button.disabled = true;
    var agree = new FormData();
    agree.append("agree", "on");
    post(form.dataset.new, agree).then(function (job) {
      var chain = Promise.resolve();
      files.forEach(function (file, i) {
        chain = chain.then(function () {
          status.textContent = form.dataset.sending + " " + (i + 1) + " / " + files.length;
          return shrink(file).then(function (blob) {
            var body = new FormData();
            body.append("photo", blob, (i + 1) + ".jpg");
            return post(job.upload, body);
          });
        });
      });
      return chain.then(function () {
        status.textContent = form.dataset.starting;
        return post(job.start, new FormData());
      });
    }).then(function (done) {
      location.href = done.result;
    }).catch(function (error) {
      status.textContent = error.message || form.dataset.failed;
      button.disabled = false;
    });
  });
})();
