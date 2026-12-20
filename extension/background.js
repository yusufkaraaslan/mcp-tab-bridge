"use strict";

// Only tabs.create results and explicit browser UI grants can enter this map.
// Never accept a browser tab ID from a native client.
const shares = new Map();
const lifetime = 15 * 60 * 1000;
let native = null;
let generation = 0;
let lastError = "";
let paused = true;
let retryDelay = 1000;

function badge(id, mode) {
  const text = mode === "control" ? "ACT" : mode ? "R" : "";
  browser.browserAction.setBadgeBackgroundColor(
      {tabId: id, color: mode === "control" ? "#b24a1e" : "#087565"}).catch(() => {});
  browser.browserAction.setBadgeText({tabId: id, text}).catch(() => {});
}

function resetDocument(item) {
  const old = item.link;
  item.link = null;
  item.revision++;
  old?.disconnect();
  for (const finish of item.requests.values())
    finish({error: "Page changed or access ended. Verify any pending action."});
  item.requests.clear();
}

function stop(item) {
  if (!item || shares.get(item.id) !== item) return;
  shares.delete(item.id);
  clearTimeout(item.timer);
  badge(item.id, null);
  resetDocument(item);
  browser.runtime.sendMessage({op: "refresh-panel"}).catch(() => {});
}

function stopAll() {
  for (const id of closing.keys()) cancelClose(id);
  generation++;
  for (const item of shares.values()) stop(item);
}

async function setPaused(value) {
  if (value) {
    paused = true;
    stopAll();
  }
  await browser.storage.local.set({paused: value});
  paused = value;
}

function expire() {
  for (const item of shares.values()) {
    if (Date.now() >= item.until) stop(item);
  }
}

function allowed(tab) {
  return tab && !tab.incognito && /^https?:\/\//i.test(tab.url || "");
}

function register(id, url, mode, agent) {
  if (shares.has(id)) throw new Error("Tab already shared.");
  const item = {
    id, url, agent, mode, tab: crypto.randomUUID(), until: Date.now() + lifetime,
    link: null, revision: 0, requests: new Map()
  };
  shares.set(id, item);
  item.timer = setTimeout(() => stop(item), lifetime);
  badge(id, mode);
  return item;
}

function describe(item) {
  return {
    tab: item.tab, origin: item.url ? new URL(item.url).origin : null,
    mode: item.mode, agent_created: item.agent, expires_at: new Date(item.until).toISOString()
  };
}

function check(item) {
  expire();
  if (!item || shares.get(item.id) !== item) throw new Error("Page no longer shared.");
}

async function current(item) {
  const tab = await browser.tabs.get(item.id);
  check(item);
  if (tab.incognito || (item.agent && tab.active)) {
    stop(item);
    throw new Error("Tab is private or has been taken over.");
  }
  return tab;
}

async function openTab(msg) {
  if (paused) throw new Error("Background tabs paused. Resume in MCP Tab Bridge.");
  if (!["read", "control"].includes(msg.mode)) throw new Error("Invalid mode.");
  if (typeof msg.url !== "string" || msg.url.length > 4096 ||
      !/^https?:\/\//i.test(msg.url) || /[\s\\\x00-\x1f]/.test(msg.url))
    throw new Error("Expected an ordinary HTTP(S) URL.");
  const url = new URL(msg.url);
  if (url.username || url.password) throw new Error("Embedded credentials forbidden.");
  const start = generation;
  const windows = await browser.windows.getAll({windowTypes: ["normal"]});
  const normal = windows.filter(w => !w.incognito);
  const win = normal.find(w => w.focused) || normal[0];
  if (!win) throw new Error("Open a regular browser window first.");
  if (start !== generation || paused) throw new Error("Opening cancelled.");
  const tab = await browser.tabs.create({windowId: win.id, active: false, url: url.href});
  if (start !== generation || paused || tab.incognito || tab.active)
    throw new Error("Access cancelled. A tab may have opened.");
  const item = register(tab.id, url.href, msg.mode, true);
  await current(item);
  return describe(item);
}

async function attach(item) {
  const revision = item.revision;
  const [result] = await browser.tabs.executeScript(item.id, {file: "page.js", frameId: 0});
  check(item);
  if (item.revision !== revision || !result || result.url !== item.url)
    throw new Error("Page changed. Read again.");
  const link = browser.tabs.connect(item.id, {frameId: 0, name: result.key});
  item.link = link;
  link.onDisconnect.addListener(() => {
    if (item.link === link) {
      if (item.agent) resetDocument(item);
      else stop(item);
    }
  });
  link.onMessage.addListener(response => {
    if (item.link === link) item.requests.get(response.id)?.(response);
  });
  link.postMessage({init: true, mode: item.mode, until: item.until});
}

async function share(tab, mode) {
  if (!allowed(tab)) throw new Error("Choose a regular HTTP or HTTPS page.");
  if (!["read", "control"].includes(mode)) throw new Error("Invalid mode.");
  const item = register(tab.id, tab.url, mode, false);
  try {
    await attach(item);
  } catch (error) {
    stop(item);
    throw error;
  }
}

async function prepare(item, op) {
  if (item.agent) {
    let tab = await current(item);
    for (let i = 0; op === "read" && i < 40 &&
         (tab.status === "loading" || tab.url === "about:blank"); i++) {
      await new Promise(resolve => setTimeout(resolve, 100));
      tab = await current(item);
    }
    if (!allowed(tab)) throw new Error("Page unavailable. Wait for an HTTP(S) page.");
    if (tab.url !== item.url || tab.status === "loading") {
      resetDocument(item);
      item.url = tab.url;
    }
    if (!item.link && op === "read") await attach(item);
  }
  check(item);
  if (!item.link) throw new Error("Read the current page first.");
}

// Removing even an inactive tab can blur the field being edited in Zen.
// Keep no document port or usable handle while waiting for desktop focus to move.
const closing = new Map();
let outsideBrowser = false;
let focusTimer;

function cancelClose(id) {
  const job = closing.get(id);
  if (!job) return;
  clearTimeout(job.timer);
  closing.delete(id);
}

async function finishClose(job) {
  if (!outsideBrowser || closing.get(job.id) !== job) return false;
  let tab;
  try {
    tab = await browser.tabs.get(job.id);
  } catch {
    if (closing.get(job.id) === job) cancelClose(job.id);
    return false;
  }
  if (closing.get(job.id) !== job) return false;
  if (tab.active || tab.incognito || tab.pinned || tab.windowId !== job.windowId ||
      Date.now() >= job.until || shares.has(job.id) || paused) {
    cancelClose(job.id);
    return false;
  }
  if (!outsideBrowser) return false;
  cancelClose(job.id);
  await browser.tabs.remove(job.id);
  return true;
}

browser.windows.onFocusChanged.addListener(id => {
  clearTimeout(focusTimer);
  outsideBrowser = false;
  if (id !== browser.windows.WINDOW_ID_NONE) return;
  // Some window managers report NONE briefly when switching Zen windows.
  focusTimer = setTimeout(() => {
    outsideBrowser = true;
    for (const job of closing.values())
      finishClose(job).catch(() => { lastError = "Could not close a background tab."; });
  }, 400);
});

async function closeAgentTab(item) {
  if (!item.agent) throw new Error("Cannot close a manually shared tab.");
  const tab = await current(item);
  check(item);
  stop(item);
  if (tab.pinned) return {closed: false, deferred: false, notice: "Kept pinned tab."};
  const job = {id: item.id, windowId: tab.windowId, until: item.until};
  closing.set(job.id, job);
  job.timer = setTimeout(() => cancelClose(job.id), Math.max(0, job.until - Date.now()));
  const closed = await finishClose(job);
  return {closed, deferred: closing.get(job.id) === job};
}

async function dispatch(msg) {
  expire();
  if (msg.op === "status")
    return {connected: true, version: browser.runtime.getManifest().version,
            approved_count: shares.size, pending_closes: closing.size, background_enabled: !paused};
  if (msg.op === "tabs") return {tabs: [...shares.values()].map(describe)};
  if (msg.op === "open_tab") return openTab(msg);
  if (!["read", "act", "close_tab"].includes(msg.op)) throw new Error("Unsupported operation.");
  const item = [...shares.values()].find(s => s.tab === msg.tab);
  check(item);
  if (msg.op === "close_tab") return closeAgentTab(item);
  if (msg.op === "act" && item.mode !== "control") throw new Error("Read-only page.");
  await prepare(item, msg.op);
  check(item);
  return new Promise((resolve, reject) => {
    const timeout = setTimeout(() => {
      item.requests.delete(msg.id);
      reject(new Error("Page did not respond. Verify the outcome before retrying."));
    }, 6000);
    item.requests.set(msg.id, response => {
      clearTimeout(timeout);
      item.requests.delete(msg.id);
      if (response.error) reject(new Error(response.error));
      else resolve(response.result);
    });
    try {
      item.link.postMessage(msg);
    } catch (error) {
      clearTimeout(timeout);
      item.requests.delete(msg.id);
      reject(error);
    }
  });
}

function connect() {
  if (native) return;
  const port = browser.runtime.connectNative("org.zen_tab_bridge.host");
  native = port;
  port.onDisconnect.addListener(() => {
    if (native !== port) return;
    native = null;
    lastError = "Local connector disconnected. Retrying automatically.";
    stopAll();
    setTimeout(connect, retryDelay);
    retryDelay = Math.min(60000, retryDelay * 2);
  });
  port.onMessage.addListener(async msg => {
    if (port !== native) return;
    retryDelay = 1000;
    lastError = "";
    let reply;
    try {
      reply = {id: msg.id, result: await dispatch(msg)};
    } catch (error) {
      reply = {id: msg.id, error: String(error.message)};
    }
    if (port === native) port.postMessage(reply);
  });
}

async function active() {
  const [tab] = await browser.tabs.query({active: true, currentWindow: true});
  return tab;
}

browser.runtime.onMessage.addListener(async (msg, sender) => {
  if (sender.id !== browser.runtime.id || sender.url !== browser.runtime.getURL("popup.html") ||
      sender.tab) return;
  expire();
  if (msg.op === "stop-all") await setPaused(true);
  if (msg.op === "resume") await setPaused(false);
  const tab = await active();
  if (msg.op === "share") {
    if (tab?.id !== msg.id || tab.url !== msg.url)
      throw new Error("Page changed. Reopen the panel.");
    await share(tab, msg.mode);
  }
  if (msg.op === "stop") stop(shares.get(msg.id));
  const item = shares.get(tab?.id);
  return {id: tab?.id, url: allowed(tab) ? tab.url : null, mode: item?.mode,
          count: shares.size, until: item?.until, error: lastError, paused};
});

browser.commands.onCommand.addListener(async command => {
  if (command === "stop-all") return setPaused(true);
  if (command !== "toggle-read") return;
  const tab = await active();
  const item = shares.get(tab?.id);
  if (item) return stop(item);
  try {
    await share(tab, "read");
  } catch (e) {
    lastError = e.message;
  }
});

browser.tabs.onUpdated.addListener((id, changes) => {
  if (changes.pinned || changes.url || changes.status === "loading") cancelClose(id);
  const item = shares.get(id);
  if (!item || !(changes.status === "loading" || (changes.url && changes.url !== item.url))) return;
  if (!item.agent) return stop(item);
  resetDocument(item);
  if (changes.url) item.url = allowed(changes) ? changes.url : null;
});
browser.tabs.onActivated.addListener(({tabId}) => {
  cancelClose(tabId);
  const item = shares.get(tabId);
  if (item?.agent) stop(item);
});
function forgetTab(id) {
  cancelClose(id);
  stop(shares.get(id));
}
browser.tabs.onRemoved.addListener(forgetTab);
browser.tabs.onDetached.addListener(forgetTab);

browser.storage.local.get("paused").then(state => {
  paused = state.paused === true;
  connect();
});
