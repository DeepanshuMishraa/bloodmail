"""Black-box MCP checks. All data is synthetic, including the relay test."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

EXE = Path(os.environ.get("BLOODMAIL_BIN", "build/bloodmail")).resolve()


def rpc(method, params=None, request_id=1):
    return json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method,
                       "params": {} if params is None else params}).encode()


def call(name, args=None, **kw):
    return rpc("tools/call", {"name": name, "arguments": args or {}}, **kw)


def run(lines, demo=True):
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("BLOODMAIL_") or key == "DISPLAY":
            del env[key]
    with tempfile.TemporaryDirectory() as isolated:
        env["BLOODMAIL_HOME"] = isolated
        result = subprocess.run([EXE, "--mcp"] + (["--demo"] if demo else []),
                                input=b"\n".join(lines) + b"\n", capture_output=True,
                                env=env, timeout=10, check=True)
        assert not list(Path(isolated).iterdir())
        assert not result.stderr, result.stderr
        return [json.loads(line) for line in result.stdout.splitlines()]


class Stdio(unittest.TestCase):
    def test_discovery_and_compatibility(self):
        meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                "io.modelcontextprotocol/clientCapabilities": {}}
        future = {**meta, "io.modelcontextprotocol/protocolVersion": "9999-12-31"}
        init, catalog, modern, failed, pong = run([
            rpc("initialize", {"protocolVersion": "2025-03-26"}),
            b'{"jsonrpc":"2.0","method":"notifications/initialized"}',
            rpc("tools/list", request_id="tools"), rpc("server/discover", {"_meta": meta}),
            rpc("ping", {"_meta": future}), rpc("ping", {"_meta": meta})])
        self.assertEqual(init["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(catalog["id"], "tools")
        tools = catalog["result"]["tools"]
        self.assertEqual(len(tools), 23)
        reply = next(t for t in tools if t["name"] == "propose_reply")
        self.assertEqual(set(reply["inputSchema"]["required"]), {"id", "body"})
        self.assertTrue(all(not t["inputSchema"]["additionalProperties"] for t in tools))
        self.assertTrue(all("delete" not in t["name"] for t in tools))
        send = next(t for t in tools if t["name"] == "mail_send")
        self.assertFalse(send["annotations"]["readOnlyHint"])
        self.assertEqual(set(send["inputSchema"]["required"]), {"request_id", "to", "subject", "body"})
        self.assertIn("2026-07-28", modern["result"]["supportedVersions"])
        self.assertEqual(failed["error"]["code"], -32022)
        self.assertEqual(pong["result"]["resultType"], "complete")

    def test_metadata_only_and_missing_key(self):
        listing, details, rejected, orders = run([
            call("mail_search", {"query": "amazon"}), call("mail_get", {"id": "m2"}),
            call("mail_get", {"id": "m19"}), call("delivery_list")])
        self.assertIn("Amazon.nl", str(listing))
        self.assertIn("permission_required", str(details))
        self.assertTrue(rejected["result"]["isError"])
        self.assertNotIn("580293", str(rejected))
        self.assertNotIn("tracking", str(orders))
        disabled, = run([call("today")], demo=False)
        self.assertTrue(disabled["result"]["isError"])
        self.assertNotIn("Priya", str(disabled))

    def test_input_validation_and_frame_recovery(self):
        errors = run([b"{", b'{"jsonrpc":"2.0"}{}', b"\xff", b"x" * 65537 + rpc("tools/list"),
                      rpc("nope"), call("mail_search", {"limit": -2}),
                      call("propose_reply", {"id": "m2", "to": "override@example.net", "body": "Hello"}),
                      call("propose_mail_change", {"action": "spam", "id": "m1"}),
                      call("propose_draft", {"to": "person@example.com", "subject": "Hello\nBcc: a@b.com",
                                             "body": "See you soon"}), rpc("ping", request_id=0)])
        self.assertEqual([x["error"]["code"] for x in errors[:-1]],
                         [-32700, -32700, -32700, -32600, -32601, -32602, -32602, -32602, -32602])
        self.assertEqual(errors[-1]["id"], 0)

    def test_proposal_leaves_message_unchanged(self):
        before, pending, after = run([call("mail_get", {"id": "m2"}),
                                      call("propose_mail_change", {"id": "m2", "action": "mark_read"}),
                                      call("mail_get", {"id": "m2"})])
        self.assertIn("pending", str(pending))
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
