/**
 * server.js — Vérifie l'identité de l'application avant de lui envoyer le code.
 * Partagé entre le service worker et la page de connexion.
 */
const PORT = 8090;
const BASE_URL = `http://127.0.0.1:${PORT}`;
const PROOF_PREFIX = "videodownloader-server:";

function toHex(buffer) {
  return Array.from(new Uint8Array(buffer), (b) => b.toString(16).padStart(2, "0")).join("");
}

// Lève une erreur si l'application est injoignable.
async function verifyServer(token) {
  const challenge = toHex(crypto.getRandomValues(new Uint8Array(32)));
  const res = await fetch(`${BASE_URL}/api/version?challenge=${challenge}`);
  const { proof } = await res.json();
  if (typeof proof !== "string" || !/^[0-9a-f]{64}$/.test(proof)) return false;
  const encoder = new TextEncoder();
  const key = await crypto.subtle.importKey(
    "raw", encoder.encode(token), { name: "HMAC", hash: "SHA-256" }, false, ["verify"]);
  const bytes = Uint8Array.from(proof.match(/../g), (pair) => parseInt(pair, 16));
  return crypto.subtle.verify("HMAC", key, bytes, encoder.encode(`${PROOF_PREFIX}${PORT}:${challenge}`));
}
