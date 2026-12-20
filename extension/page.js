// Only injected into the top document of a tracked tab.
(() => {
  "use strict";
  const url = location.href;
  function randomId() {
    return Array.from(crypto.getRandomValues(new Uint32Array(4)), n => n.toString(16)).join("-");
  }
  const key = randomId();
  const sensitive =
      /password|passcode|one.?time|auth.?code|verification|security.?code|token|secret|credit.?card|card.?number|cc-|cvv|cvc|pin\b|\botp\b/i;
  const excluded =
      "script,style,noscript,template,svg,canvas,iframe,object,embed,[hidden],[inert],[aria-hidden=true],[contenteditable]:not([contenteditable=false])";
  const blockedText = excluded + ",input,textarea,select,option,[role=textbox]";
  const allowedInput =
      ["text", "search", "email", "url", "tel", "number", "button", "submit", "checkbox", "radio"];
  let docId, mode, until;
  const refs = new Map();

  function visible(el) {
    return el.isConnected && !el.closest(excluded) &&
        el.checkVisibility({visibilityProperty: true, opacityProperty: true}) &&
        el.getClientRects().length > 0;
  }

  function label(el) {
    return (el.getAttribute("aria-label") || el.labels?.[0]?.innerText || el.placeholder ||
            (el.matches("a,button") ? el.innerText : "") || el.title || el.name || "")
        .trim()
        .slice(0, 160);
  }

  function permitted(el) {
    if (!visible(el) || el.matches(":disabled,[aria-disabled=true]")) return false;
    if (el.matches("input") && !allowedInput.includes(el.type)) return false;
    if (el.matches("a") && !["http:", "https:"].includes(el.protocol)) return false;
    return !sensitive.test([el.name, el.id, el.autocomplete, el.placeholder, label(el)].join(" "));
  }

  function pageText() {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const bits = [];
    let length = 0;
    for (let node = walker.nextNode(); node && length < 200000; node = walker.nextNode()) {
      const parent = node.parentElement;
      if (!parent || !node.textContent.trim() || parent.closest(blockedText) || !visible(parent))
        continue;
      const text = node.textContent.trim().slice(0, 200000 - length);
      bits.push(text);
      length += text.length + 1;
    }
    return bits.join("\n");
  }

  function snapshot(msg) {
    const offset = msg.offset ?? 0, start = msg.text_offset ?? 0;
    if (![offset, start].every(n => Number.isSafeInteger(n) && n >= 0))
      throw new Error("Invalid page offsets.");
    refs.clear();
    docId = randomId();
    const text = pageText();
    const controls = [];
    let seen = 0;
    for (const el of document.querySelectorAll("a[href],button,input,textarea,select")) {
      if (!permitted(el)) continue;
      seen++;
      if (seen <= offset) continue;
      if (controls.length === 60) break;
      const ref = "e" + seen;
      const type = el.type || el.localName;
      const name = label(el);
      refs.set(ref, {el, type, name, href: el.href});
      const c = {ref, type, label: name};
      if (["checkbox", "radio"].includes(type)) c.checked = el.checked;
      if (el.localName === "select")
        c.options = Array.from(el.options).slice(0, 16).map(o => o.text.slice(0, 80));
      controls.push(c);
    }
    return {
      document_id: docId,
      mode,
      origin: location.origin,
      text: text.slice(start, start + 8000),
      next_text_offset: text.length > start + 8000 ? start + 8000 : null,
      controls,
      next_offset: seen > offset + controls.length ? offset + controls.length : null
    };
  }

  function act(msg) {
    if (mode !== "control") throw new Error("Read-only page.");
    const target = refs.get(msg.ref);
    if (!target || msg.document_id !== docId)
      throw new Error("Read the page for a current control reference.");
    const {el, type, name, href} = target;
    if (!permitted(el) || (el.type || el.localName) !== type || label(el) !== name ||
        href !== el.href)
      throw new Error("Control changed. Read the page again.");
    const value = msg.value ?? "";
    if (typeof value !== "string" || value.length > 10000) throw new Error("Invalid value.");
    refs.clear();  // Require a fresh snapshot after every attempted action.
    switch (msg.action) {
      case "click":
        if (!el.matches(
                "a[href],button,input[type=button],input[type=submit],input[type=checkbox],input[type=radio]"))
          throw new Error("Unsupported click target.");
        el.click();
        break;
      case "fill": {
        if (!el.matches("input,textarea") || el.readOnly ||
            !["text", "search", "textarea", "email", "url", "tel", "number"].includes(type))
          throw new Error("Choose an ordinary text field.");
        const proto = el.localName === "textarea" ? HTMLTextAreaElement.prototype :
                                                    HTMLInputElement.prototype;
        Object.getOwnPropertyDescriptor(proto, "value").set.call(el, value);
        el.dispatchEvent(
            new InputEvent("input", {bubbles: true, inputType: "insertText", data: value}));
        el.dispatchEvent(new Event("change", {bubbles: true}));
        break;
      }
      case "select": {
        if (!el.matches("select:not([multiple])"))
          throw new Error("Choose a single select control.");
        const matches =
            Array.from(el.options).filter(o => o.text === value && !o.matches(":disabled"));
        if (matches.length !== 1)
          throw new Error("Expected one enabled option matching this text.");
        el.selectedIndex = matches[0].index;
        el.dispatchEvent(new Event("input", {bubbles: true}));
        el.dispatchEvent(new Event("change", {bubbles: true}));
        break;
      }
      case "check":
      case "uncheck":
        if (type !== "checkbox") throw new Error("Choose a checkbox.");
        if (el.checked !== (msg.action === "check")) el.click();
        break;
      case "hover":
        for (const event of ["mouseover", "mousemove"])
          el.dispatchEvent(new MouseEvent(event, {bubbles: true}));
        break;
      default:
        throw new Error("Unsupported action.");
    }
    return {sent: true, notice: "Read the page again to verify the result."};
  }

  function listen(port) {
    if (port.name !== key) return;
    browser.runtime.onConnect.removeListener(listen);
    const stop = () => {
      refs.clear();
      port.disconnect();
    };
    window.addEventListener("pagehide", stop, {once: true});
    port.onDisconnect.addListener(() => {
      refs.clear();
      window.removeEventListener("pagehide", stop);
    });
    port.onMessage.addListener(msg => {
      if (location.href !== url) return stop();
      if (msg.init && !mode) {
        mode = msg.mode;
        until = msg.until;
        return;
      }
      if (!mode || Date.now() >= until) return stop();
      try {
        if (!["read", "act"].includes(msg.op)) throw new Error("Unknown request.");
        port.postMessage({id: msg.id, result: msg.op === "read" ? snapshot(msg) : act(msg)});
      } catch (e) {
        port.postMessage({id: msg.id, error: e.message});
      }
    });
  }
  browser.runtime.onConnect.addListener(listen);
  setTimeout(() => browser.runtime.onConnect.removeListener(listen), 10000);
  return {key, url};
})();
