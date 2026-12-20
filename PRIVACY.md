# MCP Tab Bridge privacy notice

MCP Tab Bridge lets local programs open new background tabs in your regular Zen or Firefox profile, including sites where you are signed in. The extension requests HTTP and HTTPS host permissions, native messaging and local storage. It uses no analytics, ads, remote scripts or developer-operated data collection service.

## What is accessible

HTTP and HTTPS permissions apply across sites. The extension code restricts automatic access to tabs returned by its own background creation requests. It keeps a temporary map of those tabs, and of existing pages you explicitly share through the popup or shortcut. It provides no native command to enumerate ordinary browser tabs, grant an existing tab by ID, execute arbitrary JavaScript or resume paused background access. It does not request the cookies, history, clipboard, downloads or saved-password APIs.

An authorized tab can return its origin, visible text, control names and types, checkbox state and selection labels. The extension omits input values from snapshots and skips passwords, hidden controls and many sensitive labels. Ordinary page text can still contain private messages, authentication information, identity, location, search, financial or health information. A local client can request control of newly opened pages and send clicks, text and selections. Actions can change signed-in accounts and affect other pages. Browser history and site requests follow normal browser behavior.

## Who can use it

Any process running as your OS user can use the local Unix socket, even outside Codex. This includes access to regular websites and local web services via the browser. Clients can send page data to AI providers or retain it in transcripts under their own policies. Use this bridge only if you trust programs on your desktop with that power.

## Retention and control

Each browser stores its own pause flag locally. If both browsers are connected, pause each separately. Tab handles and page references stay in memory. The native connector does not log actions or save page text. Choose **Stop all & pause** in the popup or press **Ctrl+Shift+F9** to revoke current grants and block future automatic tabs. Manual sharing is still available. Removing or reinstalling a temporary extension can reset its settings. Disable or remove it to turn off the bridge.

Selecting an agent tab ends its grant. Background grants follow navigation in that tab for up to 15 minutes. Manual shares end on navigation or reload. All grants expire after 15 minutes or earlier on close, detachment or disconnection. A closed connection can automatically reconnect for new requests. Revocation cannot undo previous actions or recover information already sent.
