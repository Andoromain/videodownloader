/**
 * overlay.js — Bouton « Télécharger » affiché au survol d'une vidéo.
 *
 * Styles posés par script et racine fermée : ni la politique de sécurité de la
 * page ni ses propres styles ne peuvent les altérer.
 */
const VD_HIDE_MS = 1500;
const VD_RESULT_MS = 4000;
const VD_MARGIN = 12;
const VD_FONT = "13px system-ui, sans-serif";

function vdElement(tag, style, text) {
  const element = document.createElement(tag);
  Object.assign(element.style, style);
  if (text) element.textContent = text;
  return element;
}

function vdIcon() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const path = document.createElementNS(ns, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", "16");
  svg.setAttribute("height", "16");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", "M12 4v11m0 0-5-5m5 5 5-5M5 20h14");
  path.setAttribute("fill", "none");
  path.setAttribute("stroke", "currentColor");
  path.setAttribute("stroke-width", "2.2");
  path.setAttribute("stroke-linecap", "round");
  path.setAttribute("stroke-linejoin", "round");
  svg.append(path);
  return svg;
}

class VdOverlay {
  constructor() {
    this.video = null;
    this.timer = null;
    this.host = vdElement("div", {
      all: "initial", position: "fixed", zIndex: "2147483647", display: "none",
    });
    this.host.dataset.videodownloader = "";
    this.button = this.makeButton();
    this.menu = vdElement("div", {
      display: "none", marginTop: "6px", padding: "4px", borderRadius: "8px",
      background: "#1f2933", boxShadow: "0 6px 20px rgba(0,0,0,.45)", minWidth: "190px",
    });
    this.menu.setAttribute("role", "menu");
    this.host.attachShadow({ mode: "closed" }).append(this.button, this.menu);
    // Le clic ne doit pas mettre la vidéo en pause ni suivre un lien.
    ["click", "dblclick", "pointerdown", "pointerup", "mousedown", "mouseup"].forEach((name) =>
      this.host.addEventListener(name, (event) => event.stopPropagation()));
    this.host.addEventListener("pointerenter", () => clearTimeout(this.timer));
    this.host.addEventListener("pointerleave", () => this.hideLater());
  }

  makeButton() {
    const button = vdElement("button", {
      display: "flex", alignItems: "center", gap: "6px", marginLeft: "auto",
      padding: "7px 12px", border: "0", borderRadius: "8px", cursor: "pointer",
      background: "#2563eb", color: "#fff", font: `600 ${VD_FONT}`,
      boxShadow: "0 2px 8px rgba(0,0,0,.4)",
    });
    button.type = "button";
    this.label = vdElement("span", {}, "Télécharger");
    button.append(vdIcon(), this.label);
    // isTrusted : la page ne peut pas cliquer à la place de l'utilisateur.
    button.addEventListener("click", (event) => event.isTrusted && this.toggle());
    return button;
  }

  makeItem(text, source, quality) {
    const item = vdElement("button", {
      display: "block", width: "100%", padding: "8px 10px", border: "0", textAlign: "left",
      borderRadius: "5px", background: "transparent", color: "#fff", font: VD_FONT,
      cursor: "pointer",
    }, text);
    item.type = "button";
    item.setAttribute("role", "menuitem");
    const shade = (color) => () => { item.style.background = color; };
    ["pointerenter", "focus"].forEach((name) => item.addEventListener(name, shade("#3b4754")));
    ["pointerleave", "blur"].forEach((name) => item.addEventListener(name, shade("transparent")));
    item.addEventListener("click", (event) => event.isTrusted && this.send(source, quality));
    return item;
  }

  show(video) {
    clearTimeout(this.timer);
    if (video !== this.video) this.reset();
    this.video = video;
    if (!this.host.isConnected) document.documentElement.append(this.host);
    this.host.style.display = "block";
    this.place();
  }

  place() {
    const box = vdBox(this.video);
    this.host.style.top = `${Math.max(box.top, 0) + VD_MARGIN}px`;
    this.host.style.right = `${Math.max(document.documentElement.clientWidth - box.right, 0) + VD_MARGIN}px`;
  }

  hideLater() {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.hide(), VD_HIDE_MS);
  }

  hide() {
    this.host.style.display = "none";
    this.reset();
    this.video = null;
  }

  reset() {
    this.menu.style.display = "none";
    this.label.textContent = "Télécharger";
  }

  toggle() {
    if (this.menu.style.display !== "none") {
      this.menu.style.display = "none";
      return;
    }
    // Lu au clic : sur YouTube, l'adresse change sans recharger la page.
    const source = vdSource(this.video);
    if (!source) {
      this.label.textContent = "Ouvrez d'abord la vidéo";
      return;
    }
    if (source.kind === "file") {
      this.send(source);
      return;
    }
    this.menu.replaceChildren(...VD_QUALITIES.map(([quality, text]) =>
      this.makeItem(text, source, quality)));
    this.menu.style.display = "block";
  }

  async send(source, quality) {
    this.menu.style.display = "none";
    this.label.textContent = "Envoi…";
    try {
      const answer = await chrome.runtime.sendMessage({ action: "download", items: [{ ...source, quality }] });
      this.label.textContent = answer.message;
    } catch (err) {
      this.label.textContent = "Extension mise à jour : rechargez la page";
    }
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.hide(), VD_RESULT_MS);
  }
}

const vdOverlay = new VdOverlay();
let vdPending = false;

function vdOnMove(event) {
  if (vdPending || event.target === vdOverlay.host) return;
  vdPending = true;
  const { clientX, clientY } = event;
  requestAnimationFrame(() => {
    vdPending = false;
    if (document.fullscreenElement) {
      vdOverlay.hide();
      return;
    }
    // Les lecteurs recouvrent la vidéo de commandes : on cherche dessous.
    const video = document.elementsFromPoint(clientX, clientY)
      .map(vdVideoOf)
      .find((element) => element && vdIsPlayer(element));
    if (video && vdSource(video)) vdOverlay.show(video);
    else if (vdOverlay.video) vdOverlay.hideLater();
  });
}

document.addEventListener("pointermove", vdOnMove, { capture: true, passive: true });
document.addEventListener("scroll", () => vdOverlay.video && vdOverlay.place(), { capture: true, passive: true });
