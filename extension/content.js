/**
 * content.js — Détection des URLs vidéo sur la page web courante.
 * V2 : détection élargie (HLS, DASH, streaming, blob) + écoute des messages du background.
 */

const VIDEO_EXTS = [".m3u8", ".mpd", ".mp4", ".webm", ".ts", ".m4s", ".f4m", ".mkv", ".avi", ".mov"];

function extractUrls() {
  const candidates = new Set();

  // 1) Balises vidéo / audio / source
  document.querySelectorAll("video, source, audio").forEach((el) => {
    const src = el.src || el.getAttribute("src") || el.currentSrc;
    if (src && src.startsWith("http")) {
      candidates.add(src);
    }
    // poster / thumbnail
    const poster = el.getAttribute("poster");
    if (poster && poster.startsWith("http")) candidates.add(poster);
  });

  // 2) Liens vers des fichiers médias dans le HTML
  document.querySelectorAll("a[href]").forEach((a) => {
    const href = a.href;
    if (VIDEO_EXTS.some((ext) => href.toLowerCase().includes(ext))) {
      candidates.add(href);
    }
  });

  // 3) Chaînes dans les scripts (manifest URLs, blobs, player config)
  const scripts = document.querySelectorAll("script");
  scripts.forEach((s) => {
    const text = s.textContent || s.innerHTML || "";
    VIDEO_EXTS.forEach((ext) => {
      const regex = new RegExp(`["']([^"']*${ext})["']`, "gi");
      let match;
      while ((match = regex.exec(text)) !== null) {
        let url = match[1];
        if (url.startsWith("http") || url.startsWith("//")) {
          candidates.add(url);
        } else if (url.startsWith("/")) {
          candidates.add(new URL(url, window.location.href).href);
        }
      }
    });
  });

  // 4) Performance entries (requêtes réseau déjà effectuées) — types média
  try {
    const entries = performance.getEntriesByType("resource");
    entries.forEach((e) => {
      const name = e.name;
      if (VIDEO_EXTS.some((ext) => name.toLowerCase().includes(ext))) {
        candidates.add(name);
      }
      if (name.includes(".m3u8") || name.includes(".mpd") || name.includes(".m4s")) {
        candidates.add(name);
      }
    });
  } catch (err) {
    // performance API non disponible
  }

  return Array.from(candidates);
}

// Le service worker envoie les adresses : la page ne voit jamais le code.
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.action === "scan") sendResponse({ urls: extractUrls() });
});
