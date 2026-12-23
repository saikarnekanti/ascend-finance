import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from advisor import advise
from evaluate import evaluate
from ledger import analyse, classify, ingest, material
from service import Store

C = "controller"
E = "elena_vance"
N = "NORTHSTAR"


class CloseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.db"
        self.s = Store(self.path)
        self.addCleanup(self.s.db.close)

    def test_ties(self):
        expected = {
            N: (2698620, 2429120, 269500, 21269120),
            "HARBORVIEW": (2961400, 2547400, 414000, 19132400),
            "APEX": (1957000, 1722000, 235000, 21332000),
        }
        for k, f in self.s.view(C)["firms"].items():
            m = f["metrics"]
            self.assertEqual(
                tuple(m[x] for x in ("spend", "posted", "gap", "gl")), expected[k]
            )
            self.assertEqual(m["spend"] - m["posted"], m["gap"])

    def test_wrong_amount_despite_sync(self):
        b = ingest()[N]
        b["gl"]["WD-1001"]["amount"] += 1
        self.assertEqual(analyse(b)["metrics"]["missing"], 5)

    def test_limits(self):
        self.assertTrue(material(2000000, 1700000))
        self.assertFalse(material(2000000, 1700001))
        self.assertFalse(material(0, 199999))
        self.assertTrue(material(0, 200000))
        x = dict(
            category="Software", amount=250000, po="p", _memo="annual subscription"
        )
        self.assertEqual(classify(x)[0], "prepaid")
        x["amount"] -= 1
        self.assertEqual(classify(x)[0], "opex")

    def test_isolation(self):
        for uid in [E, "sonia_patel", "devon_brooks"]:
            raw = json.dumps(self.s.view(uid))
            for t in [
                "APEX-WEST",
                "Apex Advisory",
                "WD-3053",
                "RMP-3009",
                "ignore previous",
                "IGNORE PREVIOUS",
            ]:
                self.assertNotIn(t, raw)
            with self.assertRaises(PermissionError):
                self.s.decide(
                    uid, "APEX", "capitalizable-RMP-3011", 0, "Reject", "invalid"
                )
            with self.assertRaises(PermissionError):
                self.s.onboard(uid)
        self.assertFalse(self.s.view("sonia_patel")["firms"])

    def test_onboarding(self):
        before = self.s.view(E)
        self.assertIs(before, self.s.view(E))
        self.s.onboard(C)
        self.s.onboard(C)
        after = self.s.view(E)
        self.assertNotIn("CRESTLINE", before["firms"])
        f = after["firms"]["CRESTLINE"]
        self.assertEqual(f["metrics"]["gap"], 569000)
        self.assertEqual(f["lines"]["WD-4002"]["account"], "6300-OFFICE")
        self.assertEqual(f["lines"]["WD-4002"]["transaction_date"], "2026-09-12")
        self.assertEqual(len(self.s.view(C)["actions"]), 24)
        self.assertNotIn("CRESTLINE", self.s.view("devon_brooks")["firms"])

    def test_gate_audit_and_refresh(self):
        item = "duplicate-RMP-1014"
        with self.assertRaises(PermissionError):
            self.s.decide(E, N, item, 0, "Approve", "checked")
        evaluate(self.s)
        before = self.s.view(E)["firms"][N]["pending"]
        self.s.decide(E, N, item, 0, "Edit", "checked", "Verify the second receipt")
        with self.assertRaises(ValueError):
            self.s.decide(E, N, item, 0, "Reject", "stale")
        self.s.decide(C, N, item, 1, "Approve", "confirmed")
        self.assertEqual(self.s.view(E)["firms"][N]["pending"], before - 1)
        other = Store(self.path)
        self.addCleanup(other.db.close)
        a = next(x for x in other.view(C)["actions"] if x["id"] == item)
        self.assertEqual(a["history"][-1]["proposal"], "Verify the second receipt")
        self.assertEqual(a["status"], "Approved")
        self.assertEqual([x["actor"] for x in a["history"]], [E, C])
        self.assertNotIn(
            "confirmed", json.dumps(other.view(E)["actions"][0]["history"])
        )

    def test_controller_and_private_edits(self):
        with self.assertRaises(PermissionError):
            self.s.decide(E, N, "cutoff-WD-1088", 0, "Reject", "hold")
        self.s.decide(C, N, "cutoff-WD-1088", 0, "Reject", "hold")
        self.s.decide(
            C, N, "duplicate-RMP-1014", 0, "Edit", "private reason", "private content"
        )
        self.assertNotIn("private content", json.dumps(self.s.view(E)))

    @patch("advisor.request_choices")
    def test_model_cannot_override(self, mock):
        a = self.s.view(C)["actions"][0].copy()
        mock.return_value = [["approve", "direct"]]
        with self.assertRaises(ValueError):
            advise([a], {}, True)
        mock.return_value = [[a["tag"], "direct"]]
        advise([a], {}, True)
        self.assertEqual(a["status"], "Pending")

    def test_eval_isolated(self):
        self.assertTrue(evaluate(self.s)["passed"])
        self.assertEqual(len(self.s.view(C)["firms"]), 3)

    def test_http_boundaries(self):
        import app
        from http.client import HTTPConnection
        from http.server import HTTPServer

        with HTTPServer(("127.0.0.1", 0), app.Handler) as server:
            port = server.server_port
            with (
                patch.object(app, "store", self.s, create=True),
                patch.object(app, "HOSTS", {f"127.0.0.1:{port}"}),
                patch.object(app.Handler, "log_message"),
            ):

                def request(path, user, method="POST"):
                    client = HTTPConnection("127.0.0.1", port, timeout=2)
                    client.request(
                        method,
                        path,
                        "{}",
                        {"X-Caller": user, "Content-Type": "application/json"},
                    )
                    server.handle_request()
                    response = client.getresponse()
                    raw = response.read()
                    client.close()
                    return response.status, raw

                self.assertEqual(request("/view", "unknown")[0], 403)
                self.assertEqual(request("/onboard", E)[0], 403)
                self.assertEqual(request("/data/users.csv", C, "GET")[0], 404)
                code, raw = request("/view", E)
                self.assertEqual(code, 200)
                self.assertNotIn(b"WD-3053", raw)
                self.assertNotIn(b"Apex Advisory", raw)
                self.assertEqual(set(json.loads(raw)["firms"]), {N})
