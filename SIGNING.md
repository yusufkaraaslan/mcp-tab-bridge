# Publish MCP Tab Bridge on Firefox Add-ons

## Upload 0.4.0

1. Run `python3 tools/build.py` from the repository root. Check that the ZIP matches the [v0.4.0 GitHub release](https://github.com/yusufkaraaslan/mcp-tab-bridge/releases/tag/v0.4.0). Only the seven files from `extension/` belong in the archive.
2. In the [Mozilla Developer Hub](https://addons.mozilla.org/developers/), choose **On this site** for a public listing. For subsequent versions, use the existing add-on and increment the manifest version. Preserve the internal ID `zen-tab-bridge@zen-tab-bridge.local` for native messaging and updates.
3. Upload `mcp-tab-bridge-0.4.0-unsigned.zip`. Read the validation results. Select **Firefox desktop** only. The companion supports Linux Flatpaks. Choose **No** for generated, transpiled, bundled or minified code. The ZIP contains the original readable extension files.
4. Complete the listing below. Supply the full [privacy notice](PRIVACY.md) in the privacy policy field. Check the public preview and submit the version. Track validation, review and signing in the Developer Hub. Keep signing credentials private.

See [Mozilla’s submission guide](https://extensionworkshop.com/documentation/publish/submitting-an-add-on/) for the current workflow.

## Listing settings

| Field | Value |
| --- | --- |
| Name | MCP Tab Bridge |
| URL slug, if available | mcp-tab-bridge |
| Category | Tabs |
| Experimental | Yes |
| Requires payment, non-free software or extra hardware | No |
| License | MIT |
| Homepage | https://github.com/yusufkaraaslan/mcp-tab-bridge |
| Support website | https://github.com/yusufkaraaslan/mcp-tab-bridge/issues |
| Privacy policy | Yes. Paste the full [privacy notice](PRIVACY.md). |

## Summary

Let local MCP agents work in signed-in background tabs in Firefox or Zen. Requires a separate Linux Flatpak companion.

## Description

Let a local AI agent read pages and use forms in background tabs while you keep working. Requires Firefox or Zen installed as a Linux Flatpak and a separate native companion. Existing tabs stay private unless you share them.

Setup requires Python 3.11 or later with venv. The included installer configures Codex CLI. Install the companion and follow the setup instructions at https://github.com/yusufkaraaslan/mcp-tab-bridge before using the add-on.

The agent can create tabs on regular HTTP and HTTPS sites, including signed-in accounts and local web services. Existing tabs require manual sharing. Choose read-only access or allow clicks and typing. Selecting an agent-created tab takes it back. Access expires after 15 minutes at most. Choose Stop all & pause to revoke access and block new automatic tabs.

The add-on needs broad website permissions. Any program running as your operating-system user can use the companion to open and control new tabs. Page text can include sensitive information. Your MCP client may send it to an AI provider. Use this only on a trusted device and review the privacy policy before installing.

Browser-protected pages, including Firefox Add-ons, cannot be read through the bridge. Test it on an ordinary website or use the local smoke test in the setup guide.

## Notes for reviewers

The native companion and test instructions are available at https://github.com/yusufkaraaslan/mcp-tab-bridge/tree/v0.4.0. The ZIP contains seven unchanged extension files. The build script only packages files. The original Zen Tab Bridge ID is retained for compatibility.

Use a disposable Linux account with the Firefox Flatpak, Codex CLI and Python 3.11+ with venv. From the source directory, run python3 install.py --browser firefox and restart Firefox. Install the submitted extension. Run ~/.local/share/mcp-tab-bridge/venv/bin/python verify.py --browser firefox and then ~/.local/share/mcp-tab-bridge/venv/bin/python smoke.py --browser firefox from the same directory. These checks require no website login. The second command serves a temporary loopback form, opens a background tab, fills a field, clicks a button and verifies the result. Switch to another application to finish deferred tab removal.

Native messaging connects the local companion. Storage remembers the pause setting. HTTP and HTTPS permissions allow access to new background tabs without a separate gesture per page. The extension injects its packaged page script only into tracked top-level documents. It declares the data categories that may appear in page text. Selecting an agent tab ends its grant. Stop all & pause revokes grants and prevents automatic opens. The popup also allows manual sharing of an existing page.
