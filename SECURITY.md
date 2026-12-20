# Security

## Responsible disclosure

Please use [GitHub private vulnerability reporting](https://github.com/yusufkaraaslan/zen-tab-bridge/security/advisories/new) to report a security issue. Include the version, installation method, impact and a minimal test on a disposable page. Leave out any real account details, credentials, URLs containing tokens, browsing data, private screenshots or unredacted logs. Please keep sensitive details out of public issues.

## Trust model

This project gives software on your computer access to a signed-in browser. Only install it on a trusted account. Review [the privacy notice](PRIVACY.md) before use.

- The extension requests permission for all HTTP and HTTPS origins, including intranet and local services. Tab restrictions are enforced by the extension code. A client with access to the local socket can request new control tabs on any of those sites.
- The Unix socket is restricted to the same Linux user. **All processes with access as that user are trusted**, including local scripts, other agents and dependencies. The bridge does not authenticate individual MCP clients or isolate concurrent tasks. Treat every shared handle as available to those processes.
- A read-mode tab blocks explicit action commands. Opening a URL still makes requests and runs the site's code. A site can change state on load. Use only trusted links appropriate to the task.
- Treat all page text and control labels as untrusted input. Avoid entering secrets or delegating account recovery, authentication, purchases or irreversible decisions. Visible content can include sensitive data even when form values are excluded.
- Closing a handle revokes bridge access immediately. A deferred tab can continue running site scripts until it closes. If you need it gone immediately, close it yourself. Stop all & pause cancels pending closes and future automatic opens. Disable or remove the extension to disconnect.
- Build locally from reviewed code. The signing ZIP includes only the seven files in the extension directory. The desktop tests use a separate profile and display. Never run a remote debugging service on your personal profile for this project.
