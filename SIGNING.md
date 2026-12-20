# Local signing candidate

Version 0.4.0 is **unsigned**. Building and testing the extension locally does not submit it. Permanent installation on standard release builds needs a Mozilla-signed XPI.

## Verify the archive

Run `python3 tools/build.py` in this repository. Check the printed SHA-256 against the copy you intend to use. The archive contains seven files, with manifest.json at its root. The scripts are readable and match the extension source byte for byte. No Python, tests, package manager files, logs, profile data or credentials belong in the signing ZIP.

## Self-distribution

1. Review the extension source, privacy notice and test results. Use the stable ID `zen-tab-bridge@zen-tab-bridge.local`. Increment the version before a subsequent submission.
2. Sign in to the [Mozilla Add-on Developer Hub](https://addons.mozilla.org/developers/) with your own account and choose **On your own** for self-distribution. See [Mozilla’s submission guide](https://extensionworkshop.com/documentation/publish/submitting-an-add-on/).
3. Upload only `dist/mcp-tab-bridge-0.4.0-unsigned.zip`. This shares the extension with Mozilla for review and signing. Keep the native connector separate. Supply the privacy notice and reviewer notes below. Include the native companion's source separately for reviewers if requested and authorized.
4. After approval, download the signed XPI. Remove any temporary copy and open `about:addons` in Zen or Firefox. Choose the gear menu and **Install Add-on From File** to load the signed XPI. Run the smoke test in the README. Keep signing credentials outside this project.

This project does not host an automatic update feed. For future unlisted releases, install a newer signed XPI manually. See [Mozilla’s self-distribution guide](https://extensionworkshop.com/documentation/publish/self-distribution/).

## Notes for a reviewer

This Linux desktop add-on works with the Zen and Firefox Flatpaks and a local native messaging companion. No code generation, bundling or minification is used. The add-on requests nativeMessaging for the local connector, storage for its pause flag, and HTTP and HTTPS host access to work in new inactive tabs without a user gesture on each page. Packaged page.js is injected only in a tracked top-level document. The native interface cannot execute arbitrary scripts or grant access to an existing browser tab by ID. The user can explicitly share an existing tab using the extension popup. Data categories cover information that may be visible to a connected local agent.

With the Linux companion installed and the add-on enabled, run verify.py and smoke.py using the MCP interpreter. Pass `--browser firefox` for Firefox. The second test creates a new background tab containing a disposable local form, fills and clicks it, verifies the result and requests cleanup. Switch to another app to complete deferred closes. Select an agent-created tab to end its grant. Use Stop all & pause in the popup to revoke all grants and block future automatic opens. The reviewer can test manual read-only access on example.org with Share read-only. Attempts to act or close a manually shared read-only tab must fail.
