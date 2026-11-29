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

  var max = Number(form.dataset.max);
  var picked = [];   // {blob, thumb}: already shrunk, so location data is gone before anything is sent
  var files = document.getElementById("d-files");
  var folder = document.getElementById("d-folder");
  var list = document.getElementById("d-list");
  var count = document.getElementById("d-count");
  var note = document.getElementById("d-pick-status");
  var queue = Promise.resolve();

  document.getElementById("d-pick").addEventListener("click", function () { files.click(); });
  document.getElementById("d-pick-folder").addEventListener("click", function () { folder.click(); });
  // Phones and tablets cannot pick folders.
  if (!("webkitdirectory" in folder) || window.matchMedia("(pointer: coarse)").matches) {
    document.getElementById("d-folder-line").hidden = true;
  }

  function draw(image, side, quality) {
    var scale = Math.min(1, side / Math.max(image.width, image.height));
    var canvas = document.createElement("canvas");
    canvas.width = Math.round(image.width * scale);
    canvas.height = Math.round(image.height * scale);
    canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
    return canvas;
  }

  function shrink(file) {
    return createImageBitmap(file, {imageOrientation: "from-image"}).then(function (image) {
      var thumb = draw(image, 240).toDataURL("image/jpeg", 0.7);
      var full = draw(image, 1600);
      image.close();
      return new Promise(function (done, failed) {
        full.toBlob(function (blob) { if (blob) done({blob: blob, thumb: thumb}); else failed(); }, "image/jpeg", 0.88);
      });
    });
  }

  function show() {
    list.textContent = "";
    picked.forEach(function (photo, i) {
      var name = form.dataset.photo + " " + (i + 1);
      var item = document.createElement("li");
      var img = document.createElement("img");
      img.src = photo.thumb;
      img.alt = name;
      var remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = form.dataset.remove;
      remove.setAttribute("aria-label", form.dataset.remove + ": " + name);
      remove.addEventListener("click", function () {
        picked.splice(picked.indexOf(photo), 1);
        show();
        document.getElementById("d-pick").focus();
      });
      item.append(img, remove);
      list.append(item);
    });
    count.textContent = picked.length ? form.dataset.count + " " + picked.length + " / " + max : form.dataset.empty;
  }

  function add(input) {
    var found = Array.from(input.files)
      .filter(function (f) { return /^image\//.test(f.type) || /\.(jpe?g|png|heic|webp)$/i.test(f.name); })
      .sort(function (a, b) { return a.name.localeCompare(b.name, undefined, {numeric: true}); });
    input.value = "";
    note.textContent = "";
    queue = queue.then(function () {
      var chain = Promise.resolve();
      found.forEach(function (file) {
        chain = chain.then(function () {
          if (picked.length >= max) { note.textContent = form.dataset.many; return; }
          count.textContent = form.dataset.reading;
          return shrink(file).then(function (photo) { picked.push(photo); },
                                   function () { note.textContent = form.dataset.unreadable; });
        });
      });
      return chain.then(show);
    });
  }

  files.addEventListener("change", function () { add(files); });
  folder.addEventListener("change", function () { add(folder); });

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
    button.disabled = true;
    queue.then(send);   // never while photos are still being read
  });

  function send() {
    if (!picked.length) { status.textContent = form.dataset.none; button.disabled = false; return; }
    var photos = picked.slice();
    button.disabled = true;
    var agree = new FormData();
    agree.append("agree", "on");
    post(form.dataset.new, agree).then(function (job) {
      var chain = Promise.resolve();
      photos.forEach(function (photo, i) {
        chain = chain.then(function () {
          status.textContent = form.dataset.sending + " " + (i + 1) + " / " + photos.length;
          var body = new FormData();
          body.append("photo", photo.blob, (i + 1) + ".jpg");
          return post(job.upload, body);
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
  }
})();
