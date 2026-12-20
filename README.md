# MCP Tab Bridge

Let Codex work in background tabs using your existing Zen or Firefox session through a local Model Context Protocol (MCP) server.

**0.4.0** · Linux · Zen or Firefox Flatpak · Python 3.11+ with venv · Codex CLI · [MIT](LICENSE)

This independent project is experimental. The [GitHub prerelease](https://github.com/yusufkaraaslan/mcp-tab-bridge/releases/tag/v0.4.0) includes an unsigned ZIP for temporary installation and its SHA-256 checksum. Read the [security model](SECURITY.md) before installing.

Ask Codex to work in the background. The agent can open its own tab, use the site's existing login, read the page, work with supported controls and close the tab. Normal work needs no sharing shortcut. The browser chooses the default login context for new tabs. A login in another container may require a manual share.

**Access boundary.** Installing the add-on gives it browser permission for all HTTP and HTTPS sites. The bridge enforces the tab boundary in code. Any program running as your OS user can ask it to open and control new tabs, including signed-in sites and local web services. An action on an account can affect what you see in other tabs. Review [PRIVACY.md](PRIVACY.md) before installing. Keep sensitive actions and confirmations under your control.

## Install or upgrade

Use a trusted copy of the repository. Install Codex CLI and a supported browser from Flathub. Choose one command and run it as your desktop user.

| Browser | Application ID | Install command |
| --- | --- | --- |
| Zen (default) | `app.zen_browser.zen` | `python3 install.py` |
| Firefox | `org.mozilla.firefox` | `python3 install.py --browser firefox` |
| Both | Both Flatpaks above | `python3 install.py --browser both` |

The installer creates a dedicated Python environment with hash-pinned dependencies, registers each native host and updates the marked [browser instructions](guidance.md) in Codex AGENTS.md. When both are installed, Codex prefers Zen. Ask for Firefox explicitly to use its separate tools. Each browser has its own sign-ins, tabs, pause state and socket. Only one profile per browser can connect at a time. Install separately on each machine and keep profiles and credentials local.

1. On first setup, quit and reopen the selected browser for the Flatpak override.
2. Download the [unsigned ZIP](https://github.com/yusufkaraaslan/mcp-tab-bridge/releases/download/v0.4.0/mcp-tab-bridge-0.4.0-unsigned.zip) and [checksum](https://github.com/yusufkaraaslan/mcp-tab-bridge/releases/download/v0.4.0/mcp-tab-bridge-0.4.0-unsigned.zip.sha256). In the download directory run `sha256sum -c mcp-tab-bridge-0.4.0-unsigned.zip.sha256`. You can also build the ZIP from the v0.4.0 source with `python3 tools/build.py`. The output is in `dist/`.
3. In each selected browser open `about:debugging#/runtime/this-firefox`. Remove any previous temporary copy, including Zen Tab Bridge. Choose **Load Temporary Add-on** and select the ZIP. Repeat after a full browser restart. For permanent installation, use a Mozilla-signed version once available. The [publishing guide](SIGNING.md) covers the maintainer workflow.
4. Run the checks below and start a fresh Codex session. Try “Use Zen to check the heading of example.org in a new background tab and close it.” Substitute Firefox if appropriate.

### Protected pages

Firefox and Zen block extension access on certain sites, including addons.mozilla.org. A browser tab may open there even though the bridge cannot read or control it. Use the local smoke test below to verify setup. See [Mozilla’s restricted domains](https://developer.mozilla.org/en-US/docs/Mozilla/Add-ons/WebExtensions/Content_scripts#restricted_domains).

## How closing works

Zen can move keyboard focus when an inactive tab closes. The bridge releases the tab handle immediately and defers removal while the browser is focused. Switch to another application for at least 400 ms to let the browser report focus loss. Check `pending_closes` with `status`. When focus information is unavailable, the bridge conservatively leaves the tab open.

Selecting, pinning, moving to another window, reloading or navigating the pending tab cancels removal. A pause, disconnect or expiry also cancels it. The original 15-minute limit applies. Until the tab closes, its page can still run scripts. Do not retry the old handle.

## Your controls

- Select an agent tab to take it over. The bridge forgets its handle. It also forgets tabs after 15 minutes, detachment, closing or disconnect. Expiry leaves the tab open. Each new document needs a fresh read.
- Open MCP Tab Bridge and choose **Stop all & pause** to revoke all current handles and prevent new automatic tabs. Choose **Resume background tabs** to allow new ones. Pause is stored locally. Removing a temporary add-on may reset this preference.
- To give the agent a specific existing page, open the extension from the toolbar or Little Zen sliders. Choose **Share read-only** or **Allow clicks and typing**. Stop the first share before changing modes. Manual sharing ends on URL change or reload. The popup works independently of shortcuts.
- The optional defaults are **Ctrl+Shift+F8** for manual read sharing and **Ctrl+Shift+F9** for stop and pause. Use the extension menu if shortcuts conflict.

## Verify the connection

```bash
browser=zen  # or firefox
codex mcp get "$browser"
python3 ~/.local/share/mcp-tab-bridge/bridge.py --browser "$browser" status
~/.local/share/mcp-tab-bridge/venv/bin/python verify.py --browser "$browser"
~/.local/share/mcp-tab-bridge/venv/bin/python smoke.py --browser "$browser"
```

Run these from the repository root. Expect seven MCP tools, the selected browser, version 0.4.0, and both `connected` and `background_enabled` set to true. The smoke test opens a disposable local form on loopback, fills a field, clicks a button, checks the output and requests cleanup. It needs no external account. If disconnected, check that the add-on is loaded in the selected browser.

## Interface

| MCP tool | What it does |
| --- | --- |
| status | Shows connection, version, background availability and grant count |
| tabs | Lists only tracked origins, handles, modes, ownership and deadlines |
| open_tab | Opens an inactive HTTP(S) tab in a regular window. Defaults to read, accepts control for authorized interaction |
| read | Gets visible text and supported controls with fresh references |
| act | Uses a current reference for one click, fill, hover, selection or checkbox action |
| close_tab | Releases an agent-created tab and reports whether removal was deferred |
| open_link | Shows a requested link through the selected browser. This may take focus and never grants access |

Page snapshots are bounded to 8,000 characters and 60 controls per call. Use the returned offsets to continue. Each new read or attempted control interaction can invalidate the previous references. Read again to verify the outcome, especially after a navigation or interrupted connection. Avoid repeating a submission automatically. Page content is untrusted input. Some sites require real keyboard or mouse events. Frames, closed shadow trees, custom editors, file controls and many nonstandard widgets are outside the scope of this version.

## Development and tests

The extension uses plain JavaScript and browser APIs. The package has no bundled libraries or build-time JavaScript transformations. The native messaging host speaks length-prefixed JSON over stdio. The local MCP client connects to it through an owner-only Unix domain socket. The browser add-on and native host share the ID in the manifest. The installed connector has no HTTP or WebSocket listener.

```bash
npm ci --ignore-scripts
npm test
npm run test:firefox  # additional Firefox Flatpak checks
```

The Zen suite uses Node 22.13+, web-ext, Python with mcp and websockets, GTK 4 with PyGObject, Mutter, dbus-run-session and the Zen Flatpak. It lints the add-on, checks deterministic packaging and permissions, tests the message protocol and runs the exact unsigned ZIP in a temporary Zen profile on an isolated Wayland display. The Firefox command runs the focus and form tests in a disposable Firefox profile on its own display. Neither suite uses your desktop keyboard or personal profile. A separate regression test disables simulated browser focus, types into a foreground test page and verifies that cleanup happens only after another app receives focus. The final desktop check uses the GNOME test display geometry configured in tests/desktop/run.sh. An optional `CAPTURE=1 npm test` saves test-only popup screenshots in dist and also needs GStreamer with PipeWire.

### Installed files and migration

- `~/.local/share/mcp-tab-bridge/` contains the desktop client and its shared virtual environment.
- Zen runs `~/.var/app/app.zen_browser.zen/data/zen-mcp/native.py`. Firefox runs `~/.var/app/org.mozilla.firefox/data/mcp-tab-bridge/native.py`.
- Each Flatpak uses `~/.var/app/<application-id>/.mozilla/native-messaging-hosts/org.zen_tab_bridge.host.json`. The override persists the app’s own native messaging folder.
- The installer recognizes the previous Zen Tab Bridge 0.3.0 registration and preserves unrelated Codex settings. The extension ID, native host ID and Zen socket path stay the same for compatibility. The installer honors `CODEX_HOME`.

### Remove

Stop sharing, remove the add-on and quit the relevant browser. Run `codex mcp remove zen` or `codex mcp remove firefox`. Remove that browser's host files and manifest listed above. If no other tool needs the override, remove just the `.mozilla/native-messaging-hosts` entry from that app's per-user Flatpak persistence list. Preserve unrelated overrides. After removing both servers, remove the shared client directory and the marked zen-mcp block from Codex AGENTS.md. If keeping one browser, rerun the installer for it to refresh the preference.
