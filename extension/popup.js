"use strict";
const el = id => document.getElementById(id);
let state;

async function update(op = "state", mode) {
  try {
    state = await browser.runtime.sendMessage({op, mode, id: state?.id, url: state?.url});
    if (!state) throw new Error("Could not reach the extension.");
    el("origin").textContent = state.url ? new URL(state.url).origin : "Unavailable here";
    el("count").textContent = state.count + " shared";
    el("all").hidden = state.paused && !state.count;
    el("resume").hidden = !state.paused;
    el("automatic").textContent = state.paused ? "Automatic tabs paused." :
        "Local agents can open and control new background tabs using your site logins. Select an agent tab to take it over.";
    el("stop").hidden = !state.mode;
    el("options").hidden = !!state.mode || !state.url;
    el("note").textContent = state.mode ?
        (state.mode === "control" ? "Local agents can read this page and act on its controls." :
                                    "Local agents can read this page. Actions are blocked.") :
        state.url ?
        "Share visible text and controls with local agents. Content may reach your AI provider. Actions can change your account." :
        "Open a regular website outside private browsing.";
    el("time").textContent = state.until ? "Ends at " + new Date(state.until).toLocaleTimeString() :
                                           "Access lasts 15 minutes";
    el("error").hidden = !state.error;
    el("error").textContent = state.error || "";
  } catch (e) {
    el("error").hidden = false;
    el("error").textContent = e.message;
  }
}
browser.runtime.onMessage.addListener((msg, sender) => {
  if (msg.op === "refresh-panel" && sender.id === browser.runtime.id && !sender.tab) update();
});
el("read").onclick = () => update("share", "read");
el("control").onclick = () => update("share", "control");
el("stop").onclick = () => update("stop");
el("all").onclick = () => update("stop-all");
update();
el("resume").onclick = () => update("resume");
