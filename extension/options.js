const input = document.getElementById("token");
const state = document.getElementById("state");

async function check(token) {
  try {
    if (await verifyServer(token)) return "";
    return "Code invalide, ou un autre programme occupe le port 8090.";
  } catch (err) {
    return "Application injoignable. Démarrez VideoDownloader, puis réessayez.";
  }
}

document.getElementById("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const token = input.value.trim();
  const error = await check(token);
  if (error) {
    state.textContent = error;
    return;
  }
  await chrome.storage.local.set({ token });
  input.value = "";
  state.textContent = "Extension connectée. Vous pouvez fermer cette page.";
});
