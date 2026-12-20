// Test the extension's background events with deterministic time and fake
// browser ports.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {webcrypto} = require('node:crypto');

function harness() {
  let now = 0;
  const timers = new Map();
  const hooks = () => ({
    addListener(f) {
      this.fire = f;
    }
  });
  const makePort = () => ({
    onDisconnect: hooks(),
    onMessage: hooks(),
    disconnect() {
      this.closed = true;
    },
    postMessage(msg) {
      this.sent = msg;
    }
  });
  const port = makePort();
  const browser = {
    storage: {local: {async get() {return {};}, async set() {}}},
    windows: {onFocusChanged: hooks(), WINDOW_ID_NONE: -1, async getAll() {return [{id: 5, incognito: false}];}},
    browserAction:
        {async setBadgeText() {}, async setBadgeBackgroundColor() {}},
    runtime: {
      id: 'test-id',
      getURL: n => 'moz-extension://test/' + n,
      getManifest: () => ({version: 'test'}),
      onMessage: hooks(),
      connectNative: () => port,
      async sendMessage() {}
    },
    commands: {onCommand: hooks()},
    tabs: {
      onActivated: hooks(),
      onUpdated: hooks(),
      onRemoved: hooks(),
      onDetached: hooks(),
      connect: makePort,
      async executeScript() {
        return [{url: 'https://example.org/', key: 'key'}];
      }
    }
  };
  const context = vm.createContext({
    browser,
    Date: class extends Date { static now() { return now; } },
    crypto: webcrypto,
    URL,
    setTimeout(fn, ms) { timers.set(fn, now + ms); return fn; },
    clearTimeout(fn) { timers.delete(fn); }
  });
  vm.runInContext(fs.readFileSync('extension/background.js', 'utf8'), context);
  return {
    context,
    port,
    browser,
    advance: ms => {
      now += ms;
      for (const [fn, time] of timers) {
        if (time <= now) {
          timers.delete(fn);
          fn();
        }
      }
    }
  };
}
test('Only the browser popup or command can share a page', async () => {
  const {context: c, browser: b} = harness();
  await assert.rejects(c.dispatch({op: 'share'}), /Unsupported/);
  assert.equal(
      await b.runtime.onMessage.fire(
          {op: 'share'}, {id: 'test-id', url: 'https://example.org/', tab: {}}),
      undefined);
  await assert.rejects(
      c.share({url: 'https://example.org/', incognito: true}, 'control'),
      /regular/);
  await assert.rejects(c.share({url: 'about:config'}, 'read'), /regular/);
});
test('Independent page handles, 15 minute limit and revocation', async () => {
  const {context: c, browser: b, advance, port} = harness();
  await c.share({id: 1, url: 'https://example.org/'}, 'read');
  const a = (await c.dispatch({op: 'tabs'})).tabs[0];
  await assert.rejects(c.dispatch({op: 'act', tab: a.tab}), /Read-only/);
  advance(500);
  await c.share({id: 2, url: 'https://example.org/'}, 'control');
  assert.equal((await c.dispatch({op: 'tabs'})).tabs.length, 2);
  advance(15 * 60 * 1000 - 500);
  const remaining = (await c.dispatch({op: 'tabs'})).tabs;
  assert.equal(remaining.length, 1);
  assert.equal(remaining[0].mode, 'control');
  await assert.rejects(c.dispatch({op: 'read', tab: a.tab}), /no longer/);
  b.tabs.onUpdated.fire(2, {url: 'https://example.org/changed'});
  assert.equal(port.closed, undefined);
  assert.equal((await c.dispatch({op: 'tabs'})).tabs.length, 0);
});
test('Lost native connection ends all grants', async () => {
  const {context: c, port} = harness();
  await c.share({id: 1, url: 'https://example.org/'}, 'control');
  port.onDisconnect.fire();
  assert.equal((await c.dispatch({op: 'tabs'})).tabs.length, 0);
});

test("Native clients can only use handles for tabs created by this instance", async () => {
  const {context: c, browser: b, advance} = harness();
  await c.dispatch({op: "status"});
  const removed = [];
  const fake = {id: 20, url: "https://example.org/", active: false};
  b.tabs.create = async opts => {
    assert.equal(opts.active, false);
    assert.equal(opts.windowId, 5);
    return fake;
  };
  b.tabs.get = async id => {
    assert.equal(id, fake.id);
    return fake;
  };
  b.tabs.remove = async id => removed.push(id);
  const open = {op: "open_tab", url: fake.url, mode: "read"};
  for (const url of ["file:///abc", "javascript:alert(1)", "about:config",
                     "https://user:pass@host", "http://a b", "http://a\\b"]) {
    await assert.rejects(c.dispatch({...open, url}));
  }
  for (const op of ["read", "act", "close_tab"])
    await assert.rejects(c.dispatch({op, tab: "20"}), /no longer/);
  const first = await c.dispatch(open);
  await assert.rejects(c.dispatch({op: "act", tab: first.tab}), /Read-only/);
  b.tabs.onActivated.fire({tabId: 20});
  await assert.rejects(c.dispatch({op: "close_tab", tab: first.tab}), /no longer/);
  b.windows.onFocusChanged.fire(-1);
  advance(400);
  const next = await c.dispatch(open);
  assert.notEqual(next.tab, first.tab);
  await c.dispatch({op: "close_tab", tab: next.tab});
  assert.deepEqual(removed, [20]);
  await c.share({id: 10, url: fake.url}, "control");
  const manual = (await c.dispatch({op: "tabs"})).tabs[0];
  await assert.rejects(c.dispatch({op: "close_tab", tab: manual.tab}), /manually/);
});

test("Pause stops pending creates and new opens, and only the popup can resume", async () => {
  const {context: c, browser: b} = harness();
  await c.dispatch({op: "status"});
  const open = {op: "open_tab", url: "https://example.org/", mode: "control"};
  b.tabs.create = async () => {
    await b.commands.onCommand.fire("stop-all");
    return {id: 4, active: false};
  };
  await assert.rejects(c.dispatch(open), /cancelled/);
  assert.equal((await c.dispatch({op: "tabs"})).tabs.length, 0);
  await assert.rejects(c.dispatch(open), /paused/);
  await assert.rejects(c.dispatch({op: "resume"}), /Unsupported/);
  b.tabs.query = async () => [];
  await b.runtime.onMessage.fire({op: "resume"}, {id: "test-id", url: b.runtime.getURL("popup.html")});
  assert.equal((await c.dispatch({op: "status"})).background_enabled, true);
  b.windows.getAll = async () => [{id: 1, incognito: true}];
  await assert.rejects(c.dispatch(open), /regular browser/);
});

async function pendingClose() {
  const {context: c, browser: b, advance, port} = harness();
  await c.dispatch({op: 'status'});
  const tab = {id: 21, windowId: 5, active: false, url: 'https://example.org/'};
  const removed = [];
  b.tabs.create = async () => tab;
  b.tabs.get = async () => tab;
  b.tabs.remove = async id => removed.push(id);
  const opened = await c.dispatch({op: 'open_tab', url: tab.url, mode: 'control'});
  const result = await c.dispatch({op: 'close_tab', tab: opened.tab});
  assert.ok(result.deferred && !result.closed);
  assert.equal((await c.dispatch({op: 'tabs'})).tabs.length, 0);
  await assert.rejects(c.dispatch({op: 'read', tab: opened.tab}), /no longer/);
  assert.equal((await c.dispatch({op: 'status'})).pending_closes, 1);
  return {c, b, advance, tab, port, removed};
}

test('Release immediately, wait across window switches and close once on stable blur', async () => {
  const {c, b, advance, removed} = await pendingClose();
  b.windows.onFocusChanged.fire(-1);
  advance(399);
  b.windows.onFocusChanged.fire(6);
  advance(1000);
  assert.deepEqual(removed, []);
  b.windows.onFocusChanged.fire(-1);
  advance(400);
  await new Promise(setImmediate);
  assert.deepEqual(removed, [21]);
  assert.equal((await c.dispatch({op: 'status'})).pending_closes, 0);
});

test('Cancel cleanup on takeover, movement, navigation, pin, expiry, pause or disconnect', async () => {
  for (const cancel of [
    ({b}) => b.tabs.onActivated.fire({tabId: 21}),
    ({b}) => b.tabs.onDetached.fire(21),
    ({b}) => b.tabs.onRemoved.fire(21),
    ({b}) => b.tabs.onUpdated.fire(21, {url: 'https://example.org/new'}),
    ({b}) => b.tabs.onUpdated.fire(21, {pinned: true}),
    ({tab}) => { tab.active = true; },
    ({tab}) => { tab.windowId = 6; },
    ({advance}) => advance(900000),
    ({b}) => b.commands.onCommand.fire('stop-all'),
    ({port}) => port.onDisconnect.fire()
  ]) {
    const h = await pendingClose();
    await cancel(h);
    h.b.windows.onFocusChanged.fire(-1);
    h.advance(400);
    await new Promise(setImmediate);
    assert.deepEqual(h.removed, []);
    assert.equal((await h.c.dispatch({op: 'status'})).pending_closes, 0);
  }
});
