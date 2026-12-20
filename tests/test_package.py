import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import tomllib

import install
from src import bridge, native
from tools.build import FILES, ROOT, build


class Package(unittest.TestCase):
    def test_exact_archive(self):
        archive = build()
        first = archive.read_bytes()
        self.assertEqual(first, build().read_bytes())
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(z.namelist(), list(FILES))
            for name in FILES:
                self.assertEqual(z.read(name), (ROOT / "extension" / name).read_bytes())
            m = json.loads(z.read("manifest.json"))
            self.assertEqual(
                m["browser_specific_settings"]["gecko"]["id"], native.EXTENSION
            )
            self.assertEqual(
                set(m["permissions"]),
                {"storage", "nativeMessaging", "http://*/*", "https://*/*"},
            )
            self.assertNotIn("host_permissions", m)
            self.assertNotIn("content_scripts", m)
            self.assertNotIn("optional_permissions", m)
            self.assertIn("connect-src 'none'", m["content_security_policy"])

    def test_upgrading_the_interpreter_preserves_other_commands(self):
        command = json.dumps(str(install.HOME / ".local/share/zen-mcp/zen.py"))
        other = '[mcp_servers.other]\ncommand = "leave-alone"\n'
        cfg = (
            '[mcp_servers.zen]\ncommand = "python3"\nargs = [' + command + "]\n" + other
        )
        upgraded = install.configure(cfg, "isolated-python")
        self.assertIn(other, upgraded)
        self.assertEqual(
            tomllib.loads(upgraded)["mcp_servers"]["zen"]["command"], "isolated-python"
        )
        self.assertEqual(upgraded, install.configure(upgraded, "isolated-python"))

    def test_refuse_unrelated_servers(self):
        for name in bridge.APPS:
            with self.assertRaises(SystemExit):
                install.configure(
                    f'[mcp_servers.{name}]\ncommand = "other"\n', "python", name
                )

    def test_firefox_launch_when_zen_is_default(self):
        with (
            patch.object(bridge, "BROWSER", "firefox"),
            patch.object(bridge.shutil, "which", return_value="xdg-settings"),
            patch.object(bridge.subprocess, "run") as default,
            patch.object(bridge.subprocess, "Popen") as proc,
        ):
            default.return_value.stdout = "app.zen_browser.zen.desktop"
            bridge.open_link("https://example.org")
            self.assertEqual(
                proc.call_args.args[0],
                ["flatpak", "run", "org.mozilla.firefox", "https://example.org"],
            )

    def test_install_preserves_other_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config.toml"
            agents = root / "AGENTS.md"
            native_dir = bridge.host_dir(root, "zen")
            manifest = (
                root
                / ".var/app/app.zen_browser.zen/.mozilla/native-messaging-hosts/org.zen_tab_bridge.host.json"
            )
            config.write_text('[mcp_servers.other]\ncommand="other"\n')
            agents.write_text(
                "Before\n<!-- zen-mcp:start -->\nold\n<!-- zen-mcp:end -->\nAfter\n"
            )
            with (
                patch.multiple(
                    install,
                    CODEX=root,
                    CONF=config,
                    AGENTS=agents,
                    HOME=root,
                    CLIENT=root / "local",
                ),
                patch.object(install.shutil, "which", return_value="mock"),
                patch.object(install.subprocess, "run") as run,
                patch.object(install, "ensure_interpreter"),
                patch.object(install.os, "getuid", return_value=1000),
            ):
                install.install("firefox")
                self.assertIn("use the firefox MCP", agents.read_text())
                self.assertNotIn("Little Zen", agents.read_text())
                self.assertFalse(manifest.exists())
                install.install("both")
                self.assertIn("use the zen MCP", agents.read_text())
                once = (config.read_bytes(), agents.read_bytes())
                install.install("both")
                self.assertEqual(once, (config.read_bytes(), agents.read_bytes()))
                self.assertIn("Before", agents.read_text())
                self.assertTrue(agents.read_text().endswith("After\n"))
                self.assertEqual(
                    set(tomllib.loads(config.read_text())["mcp_servers"]),
                    {"zen", "firefox", "other"},
                )
                self.assertEqual(
                    json.loads(manifest.read_text())["allowed_extensions"],
                    [native.EXTENSION],
                )
                self.assertEqual(native_dir.stat().st_mode & 0o777, 0o700)
                self.assertTrue(os.access(native_dir / "native.py", os.X_OK))
                for browser, app in bridge.APPS.items():
                    entry = tomllib.loads(config.read_text())["mcp_servers"][browser]
                    self.assertEqual(
                        entry["args"],
                        [str(root / "local/bridge.py"), "--browser", browser],
                    )
                    host = json.loads(install.manifest_path(browser).read_text())
                    self.assertEqual(
                        host["path"], str(bridge.host_dir(root, browser) / "native.py")
                    )
                    run.assert_any_call(
                        [
                            "flatpak",
                            "override",
                            "--user",
                            "--persist=" + install.PERSIST,
                            app,
                        ],
                        check=True,
                    )
                self.assertNotEqual(
                    bridge.host_dir(root, "zen"), bridge.host_dir(root, "firefox")
                )
                manifest.write_text('{"path": "/unrelated"}')
                with self.assertRaises(SystemExit):
                    install.install()
                self.assertEqual(json.loads(manifest.read_text())["path"], "/unrelated")


class Protocol(unittest.TestCase):
    def test_valid(self):
        for q in [
            dict(op="status"),
            dict(op="tabs"),
            dict(op="open_tab", url="https://example.org", mode="read"),
            dict(op="close_tab", tab="a"),
            dict(op="read", tab="a", offset=0, text_offset=0),
            dict(
                op="act",
                tab="a",
                document_id="d",
                ref="e1",
                action="fill",
                value="test",
            ),
        ]:
            self.assertEqual(native.validate(q), q)

    def test_unsupported(self):
        for q in [
            None,
            {},
            dict(op="grant"),
            dict(op="share"),
            dict(op="open_tab", url="https://example.org", mode="all"),
            dict(op="close_tab", tab=12),
            dict(op="open_tab", url="https://example.org", mode="read", id=1),
            dict(op="status", init=True),
            dict(op="tabs", id="fake"),
            dict(op="read", tab="a", offset=-1, text_offset=0),
            dict(op="read", tab="a", offset=False, text_offset=0),
            dict(op="act", tab="a", document_id="d", ref="e1", action="eval", value=""),
            dict(
                op="act",
                tab="a",
                document_id="d",
                ref="e1",
                action="fill",
                value="Z" * 10001,
            ),
        ]:
            with self.subTest(q=str(q)[:90]), self.assertRaises(ValueError):
                native.validate(q)

    def test_read_waits_only_for_known_transient_page_states(self):
        transient = ValueError("Page unavailable. Wait for an HTTP(S) page.")
        with patch.object(
            bridge, "request", side_effect=[transient, {"ok": True}]
        ) as req:
            self.assertEqual(bridge.read("agent"), {"ok": True})
            self.assertEqual(req.call_count, 2)
        with patch.object(
            bridge, "request", side_effect=ValueError("Page no longer shared.")
        ) as req:
            with self.assertRaises(ValueError):
                bridge.read("agent")
            self.assertEqual(req.call_count, 1)
        with patch.object(bridge, "request", side_effect=transient) as req:
            with self.assertRaises(ValueError):
                bridge.act("agent", "doc", "ref", "click")
            self.assertEqual(req.call_count, 1)

    def test_links(self):
        with (
            patch.object(bridge.subprocess, "Popen") as proc,
            patch.object(bridge.shutil, "which", return_value=None),
        ):
            for url in [
                "file:///tmp/test",
                "javascript:void(0)",
                "about:blank",
                "https://user@example.org",
                "https://example.org/a b",
            ]:
                with self.assertRaises(ValueError):
                    bridge.open_link(url)
            proc.assert_not_called()
            self.assertTrue(bridge.open_link("https://example.org")["requested"])
            self.assertEqual(
                proc.call_args.args[0],
                ["flatpak", "run", "app.zen_browser.zen", "https://example.org"],
            )


if __name__ == "__main__":
    unittest.main()
