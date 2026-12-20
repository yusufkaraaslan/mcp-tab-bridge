# Zen Tab Bridge

Use your existing Zen login from Codex through a local Model Context Protocol (MCP) server.

**0.3.0** · Linux · Zen Flatpak · Python 3.11+ with venv · Codex CLI · [MIT](LICENSE)

This independent project is experimental and unsigned. Read the [security model](SECURITY.md) before installing.

Ask Codex to work in the background. The agent can open its own tab, use the site's existing login, read the page, work with supported controls and close the tab. Normal work needs no sharing shortcut. Zen chooses the default login context for new tabs. A login in another container may require a manual share.

**Access boundary.** Installing the add-on gives it browser permission for all HTTP and HTTPS sites. The bridge enforces the tab boundary in code. Any program running as your OS user can ask it to open and control new tabs, including signed-in sites and local web services. An action on an account can affect what you see in other tabs. Review [PRIVACY.md](PRIVACY.md) before installing. Keep sensitive actions and confirmations under your control.

## Install or upgrade

1. In a trusted local copy of this repo, run `python3 install.py` as your desktop user. It registers the native host, the zen MCP server and your browser preference. It creates a dedicated Python environment under `~/.local/share/zen-mcp/venv` using the hash-pinned packages in `requirements.txt`. It also updates the Zen section in your Codex AGENTS.md. Review [the instructions](guidance.md) first. On first setup only, fully quit and reopen Zen for the Flatpak override.
2. Run `python3 tools/build.py`. Copy `dist/zen-tab-bridge-0.3.0-unsigned.zip` to Downloads if necessary.
3. In Zen open `about:debugging#/runtime/this-firefox`. Remove a previous temporary Zen Tab Bridge. Choose **Load Temporary Add-on** and select the new ZIP. Each full browser restart removes this temporary install. The [signing guide](SIGNING.md) covers permanent installation.
4. Run `~/.local/share/zen-mcp/venv/bin/python verify.py` and `~/.local/share/zen-mcp/venv/bin/python smoke.py` from this folder. The first checks registration. The second opens an isolated local test form in a new background tab, types a unique test string, clicks a button, verifies the output and requests cleanup. No external site or account is needed. The test server binds only to loopback for the duration of the check.
5. Start a fresh Codex session to discover all seven tools. Try “Use Zen to check the heading of example.org in a new background tab and close it.”

## How closing works

Zen can move keyboard focus when an inactive tab closes. The bridge releases the tab handle immediately and defers removal while Zen is focused. Switch to another application for at least 400 ms to let Zen report focus loss. Check `pending_closes` with `status`. When focus information is unavailable, the bridge conservatively leaves the tab open.

Selecting, pinning, moving to another window, reloading or navigating the pending tab cancels removal. A pause, disconnect or expiry also cancels it. The original 15-minute limit applies. Until the tab closes, its page can still run scripts. Do not retry the old handle.

## Your controls

- Select an agent tab to take it over. The bridge forgets its handle. It also forgets tabs after 15 minutes, detachment, closing or disconnect. Expiry leaves the tab open. Each new document needs a fresh read.
- Open Zen Tab Bridge and choose **Stop all & pause** to revoke all current handles and prevent new automatic tabs. Choose **Resume background tabs** to allow new ones. Pause is stored locally. Removing a temporary add-on may reset this preference.
- To give the agent a specific existing page, open the extension from the toolbar or Little Zen sliders. Choose **Share read-only** or **Allow clicks and typing**. Stop the first share before changing modes. Manual sharing ends on URL change or reload. The popup works independently of shortcuts.
- The optional defaults are **Ctrl+Shift+F8** for manual read sharing and **Ctrl+Shift+F9** for stop and pause. Use the extension menu if shortcuts conflict.

## Verify the connection

```bash
codex mcp get zen
python3 ~/.local/share/zen-mcp/zen.py status
```

The host connects when the add-on loads. Expect `connected` and `background_enabled` to be true, even with zero shared tabs. If disconnected, check that 0.3.0 is still loaded. One Zen profile can own the host at a time. This setup targets `app.zen_browser.zen`. Install separately on each machine. Never transfer profiles or credentials.

## Interface

| MCP tool | What it does |
| --- | --- |
| status | Shows connection, version, background availability and grant count |
| tabs | Lists only tracked origins, handles, modes, ownership and deadlines |
| open_tab | Opens an inactive HTTP(S) tab in a regular window. Defaults to read, accepts control for authorized interaction |
| read | Gets visible text and supported controls with fresh references |
| act | Uses a current reference for one click, fill, hover, selection or checkbox action |
| close_tab | Releases an agent-created tab and reports whether removal was deferred |
| open_link | Shows a requested link through Zen. This may take focus and never grants access |

Page snapshots are bounded to 8,000 characters and 60 controls per call. Use the returned offsets to continue. Each new read or attempted control interaction can invalidate the previous references. Read again to verify the outcome, especially after a navigation or interrupted connection. Avoid repeating a submission automatically. Page content is untrusted input. Some sites require real keyboard or mouse events. Frames, closed shadow trees, custom editors, file controls and many nonstandard widgets are outside the scope of this version.

## Development and tests

The extension uses plain JavaScript and browser APIs. The package has no bundled libraries or build-time JavaScript transformations. The native messaging host speaks length-prefixed JSON over stdio. The local MCP client connects to it through an owner-only Unix domain socket. The browser add-on and native host share the ID in the manifest. The installed connector has no HTTP or WebSocket listener.

```bash
npm ci --ignore-scripts
npm test
```

The suite uses Node 22.13+, web-ext, Python with mcp and websockets, GTK 4 with PyGObject, Mutter, dbus-run-session and the Zen Flatpak. It lints the add-on, checks deterministic packaging and permissions, tests the message protocol and runs the exact unsigned ZIP in a temporary Zen profile on an isolated Wayland display. The real keyboard and browser profile are outside the test. A separate regression test disables simulated browser focus, types into a foreground test page and verifies that cleanup happens only after another app receives focus. The final desktop check uses the GNOME test display geometry configured in tests/desktop/run.sh. An optional `CAPTURE=1 npm test` saves test-only popup screenshots in dist and also needs GStreamer with PipeWire.

### Installed files and migration

- `~/.local/share/zen-mcp/zen.py` runs on the desktop.
- `~/.var/app/app.zen_browser.zen/data/zen-mcp/native.py` runs inside the Flatpak.
- `~/.var/app/app.zen_browser.zen/.mozilla/native-messaging-hosts/org.zen_tab_bridge.host.json` allows only this extension.
- The Flatpak override persists the app's own `.mozilla/native-messaging-hosts` folder. It grants no access to the host Firefox profile.
- The installer preserves unrelated Codex settings and updates the marked zen-mcp block in AGENTS.md. It honors CODEX_HOME.

### Remove

Stop sharing, remove the add-on and quit Zen. Run `codex mcp remove zen`. Remove the marked zen-mcp block from your Codex AGENTS.md and only the connector files listed above. If you no longer need the override, remove the .mozilla/native-messaging-hosts entry from the persistent list in the per-user Flatpak override for Zen. Preserve unrelated overrides and any Python environment used by other tools.
