// Offline support. Network first (so the weekly refresh arrives), cache when the network is missing or slow.
const CACHE = "tithi-v1";
const ASSETS = ["./", "./listen.html", "./index.html", "./manifest.webmanifest", "./icon-180.png", "./icon-192.png", "./icon-512.png"];

self.addEventListener("install", (event) => {
  // add one by one: a single missing file must not break the whole installation
  event.waitUntil(caches.open(CACHE).then((c) => Promise.all(ASSETS.map((a) => c.add(a).catch(() => null)))).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())
  );
});

function fromCache(request) {
  return caches.match(request, { ignoreSearch: true }).then((hit) => hit || caches.match("./listen.html"));
}

function networkFirst(request) {
  return new Promise((resolve) => {
    let done = false;
    const finish = (value) => { if (!done && value) { done = true; resolve(value); } };
    const timer = setTimeout(() => fromCache(request).then(finish), 4000);          // slow network: show what we have
    fetch(request)
      .then((response) => {
        const copy = response.clone();
        if (response.ok) caches.open(CACHE).then((c) => c.put(request, copy));      // keep the cache fresh
        clearTimeout(timer);
        finish(response);
      })
      .catch(() => { clearTimeout(timer); fromCache(request).then((hit) => finish(hit || Response.error())); });
  });
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET" || new URL(request.url).origin !== self.location.origin) return;
  event.respondWith(networkFirst(request));
});
