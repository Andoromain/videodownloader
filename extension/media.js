/**
 * media.js — Reconnaît les vidéos d'une page. Partagé par les autres scripts.
 */
const VD_FILE = /\.(mp4|webm|mkv|avi|mov|m4v|mp3|m4a|ogg|flac)$/i;
const VD_STREAM = /\.(m3u8|mpd)$/i;
const VD_MIN_WIDTH = 200;
const VD_MIN_HEIGHT = 110;
const VD_QUALITIES = [
  ["best", "Meilleure qualité"],
  ["1080", "1080p maximum"],
  ["720", "720p maximum"],
  ["480", "480p maximum"],
  ["audio", "Audio seulement"],
];
// Dans une liste de vidéos, l'adresse de la page n'est pas celle de la vidéo.
const VD_YOUTUBE = /(^|\.)youtube(-nocookie)?\.com$/i;
const VD_YOUTUBE_VIDEO = /^\/(watch|shorts\/|live\/|embed\/)/;
const VD_YOUTUBE_LINK = 'a[href*="/watch?"], a[href*="/shorts/"]';
const VD_YOUTUBE_CARD = "ytd-video-preview, ytd-rich-item-renderer, ytd-video-renderer, "
  + "ytd-compact-video-renderer, ytd-grid-video-renderer, yt-lockup-view-model";
// Avant la lecture, YouTube place la vidéo hors de l'écran : on suit son cadre.
const VD_FRAME = ".html5-video-player";
const VD_X = /(^|\.)(x|twitter)\.com$/i;

function vdParse(url) {
  try {
    const parsed = new URL(url, location.href);
    return /^https?:$/.test(parsed.protocol) ? parsed : null;
  } catch (err) {
    return null; // Adresse mal formée dans la page.
  }
}

// "file" : fichier direct ; "stream" : flux à assembler ; null : autre chose.
function vdKind(url) {
  const parsed = vdParse(url);
  if (!parsed) return null;
  if (VD_STREAM.test(parsed.pathname)) return "stream";
  return VD_FILE.test(parsed.pathname) ? "file" : null;
}

function vdName(url) {
  const last = vdParse(url).pathname.split("/").pop();
  try {
    return decodeURIComponent(last);
  } catch (err) {
    return last; // Encodage non standard : nom affiché tel quel.
  }
}

function vdBox(video) {
  return (video.closest(VD_FRAME) || video).getBoundingClientRect();
}

function vdVideoOf(element) {
  if (element instanceof HTMLVideoElement) return element;
  return element.matches(VD_FRAME) ? element.querySelector("video") : null;
}

function vdIsPlayer(video) {
  const box = vdBox(video);
  return box.width >= VD_MIN_WIDTH && box.height >= VD_MIN_HEIGHT;
}

// Adresse de la page qui contient la vidéo, ou null si elle est inconnue.
function vdPageUrl(video) {
  if (VD_YOUTUBE.test(location.hostname)) {
    const onPlayer = !video || !video.closest(VD_YOUTUBE_CARD);
    if (onPlayer) return VD_YOUTUBE_VIDEO.test(location.pathname) ? location.href : null;
    const link = video.closest(VD_YOUTUBE_CARD).querySelector(VD_YOUTUBE_LINK);
    return link ? link.href : null;
  }
  if (VD_X.test(location.hostname) && video) {
    const post = video.closest("article");
    const link = post && post.querySelector('a[href*="/status/"]');
    if (link) return link.href;
  }
  return location.href;
}

// Ce qu'il faut télécharger pour un lecteur : son fichier, sinon sa page.
function vdSource(video) {
  const direct = video.currentSrc || video.src;
  if (/^https?:/i.test(direct) && !VD_YOUTUBE.test(location.hostname)) {
    const kind = vdKind(direct) || "file";
    return { kind, url: direct };
  }
  const page = vdPageUrl(video);
  return page ? { kind: "page", url: page } : null;
}
