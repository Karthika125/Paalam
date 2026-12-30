// Paalam service worker.
// Keeps the app shell (HTML, built JS/CSS, icons) and the Google Fonts used for
// Malayalam available offline, so the Vault (lesson packs saved in IndexedDB)
// still opens with no connection. API calls are never cached.
// Registered only in production builds (see src/main.tsx).

const CACHE = "paalam-shell-v1";
const FONT_HOSTS = ["fonts.googleapis.com", "fonts.gstatic.com"];

async function precacheFonts(cache, html) {
  const cssLinks = [...html.matchAll(/href="(https:\/\/fonts\.googleapis\.com\/[^"]+)"/g)].map((m) =>
    m[1].replace(/&amp;/g, "&"),
  );
  for (const cssUrl of cssLinks) {
    const cssRes = await fetch(cssUrl);
    if (!cssRes.ok) continue;
    await cache.put(cssUrl, cssRes.clone());
    const css = await cssRes.text();
    const fontUrls = [...css.matchAll(/url\((https:\/\/fonts\.gstatic\.com\/[^)]+)\)/g)].map((m) => m[1]);
    await cache.addAll([...new Set(fontUrls)]);
  }
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE);
      const res = await fetch("/", { cache: "no-cache" });
      await cache.put("/", res.clone());
      const html = await res.text();
      // The built JS/CSS have hashed names, so read them from the page itself.
      const assets = [...html.matchAll(/(?:src|href)="(\/[^"]+)"/g)].map((m) => m[1]);
      await cache.addAll([...new Set(assets)]);
      try {
        await precacheFonts(cache, html);
      } catch {
        // Fonts are optional: offline text falls back to a system font.
      }
      await self.skipWaiting();
    })(),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const names = await caches.keys();
      await Promise.all(names.filter((name) => name !== CACHE).map((name) => caches.delete(name)));
      await self.clients.claim();
    })(),
  );
});

async function cacheFirst(request) {
  const cached = await caches.match(request);
  if (cached) return cached;
  const res = await fetch(request);
  if (res.ok) {
    const cache = await caches.open(CACHE);
    await cache.put(request, res.clone());
  }
  return res;
}

async function networkFirstShell(request) {
  try {
    const res = await fetch(request);
    if (res.ok) {
      const cache = await caches.open(CACHE);
      await cache.put("/", res.clone());
    }
    return res;
  } catch {
    const cached = await caches.match("/");
    if (cached) return cached;
    throw new Error("Offline and the app is not cached yet.");
  }
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);

  if (url.origin === self.location.origin) {
    if (url.pathname.startsWith("/api/")) return;
    // The app uses hash routes, so every page load is the same shell.
    if (request.mode === "navigate") {
      event.respondWith(networkFirstShell(request));
    } else {
      event.respondWith(cacheFirst(request));
    }
    return;
  }

  if (FONT_HOSTS.includes(url.hostname)) {
    event.respondWith(cacheFirst(request));
  }
});
