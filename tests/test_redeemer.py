#!/usr/bin/env python3
"""Offline unit tests: no network, no account needed. Run: python3 tests/test_redeemer.py"""

import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "wos-gift-codes" / "scripts"))

import redeemer  # noqa: E402


class Signing(unittest.TestCase):
    def test_signature_is_md5_of_sorted_pairs_plus_client_key(self):
        payload = {"fid": "12345678", "kid": "4351", "cdk": "GOGOWOS", "time": "1700000000"}
        expected = hashlib.md5(
            (f"cdk=GOGOWOS&fid=12345678&kid=4351&time=1700000000{redeemer.SECRET}").encode()
        ).hexdigest()
        self.assertEqual(redeemer.sign(payload), expected)

    def test_key_order_does_not_change_signature(self):
        a = {"fid": "1", "kid": "2", "cdk": "X", "time": "3"}
        b = {"time": "3", "cdk": "X", "kid": "2", "fid": "1"}
        self.assertEqual(redeemer.sign(a), redeemer.sign(b))


class Classify(unittest.TestCase):
    def test_known_statuses(self):
        cases = {
            ("SUCCESS", 20000): "SUCCESS",
            ("RECEIVED", 40008): "RECEIVED",
            ("TIME ERROR", 40007): "TIME ERROR",
            ("CDK NOT FOUND", 40014): "CDK NOT FOUND",
            ("USED", 40005): "USED",
            ("TOO FREQUENT", 40019): "TOO FREQUENT",
            # what a wrong state actually returns in practice
            ("USER INFO ERROR.", 40020): "USER INFO ERROR",
        }
        for (msg, err), expected in cases.items():
            with self.subTest(msg=msg):
                self.assertEqual(redeemer.classify({"msg": msg, "err_code": err}), expected)

    def test_role_not_exist(self):
        self.assertEqual(
            redeemer.classify({"msg": "role not exist", "err_code": 40001}), "ROLE NOT EXIST"
        )

    def test_unknown_is_passed_through(self):
        self.assertEqual(redeemer.classify({"msg": "SOMETHING NEW", "err_code": 1}), "SOMETHING NEW")


class Dedupe(unittest.TestCase):
    def test_collect_codes_dedupes_and_keeps_order(self):
        original_api, original_scrape = redeemer.fetch_codes_from_api, redeemer.fetch_codes_from_scrape
        redeemer.fetch_codes_from_api = lambda: ["AAA111", "BBB222"]
        redeemer.fetch_codes_from_scrape = lambda: ["BBB222", "CCC333"]
        try:
            self.assertEqual(redeemer.collect_codes(None), ["AAA111", "BBB222", "CCC333"])
        finally:
            redeemer.fetch_codes_from_api, redeemer.fetch_codes_from_scrape = original_api, original_scrape


class Players(unittest.TestCase):
    def test_legacy_single_account(self):
        players = redeemer.build_players({"playerId": "111", "state": "4351"}, None, None)
        self.assertEqual([p["playerId"] for p in players], ["111"])

    def test_list_inherits_state_and_dedupes(self):
        config = {
            "playerId": "111",
            "state": "4351",
            "players": ["222", {"playerId": "333", "name": "Nick"}, {"playerId": "444", "state": "999"}, "111"],
        }
        players = redeemer.build_players(config, None, None)
        self.assertEqual([p["playerId"] for p in players], ["111", "222", "333", "444"])
        self.assertEqual([p["state"] for p in players], ["4351", "4351", "4351", "999"])
        self.assertEqual(redeemer.label(players[2]), "Nick")
        self.assertEqual(redeemer.label(players[1]), "...222")

    def test_bad_id_rejected(self):
        with self.assertRaises(ValueError):
            redeemer.build_players({"state": "1", "players": ["12a"]}, None, None)
        with self.assertRaises(ValueError):
            redeemer.build_players({"players": ["123"]}, None, None)  # no state anywhere

    def test_run_players_shares_dead_codes_and_stops_on_wrong_state(self):
        import tempfile
        calls = []
        original, original_sleep = redeemer.redeem, redeemer.time.sleep
        def fake(pid, state, code):
            calls.append((pid, code))
            if pid == "222":
                return "USER INFO ERROR"
            return {"AAA": "SUCCESS", "BBB": "USED"}[code]
        redeemer.redeem, redeemer.time.sleep = fake, lambda *_: None
        try:
            with tempfile.TemporaryDirectory() as tmp:
                dead: set = set()
                a = redeemer.run_player({"playerId": "111", "state": "1", "name": ""}, ["AAA", "BBB"], dead, Path(tmp) / "a.json", 0)
                b = redeemer.run_player({"playerId": "222", "state": "1", "name": ""}, ["AAA", "BBB"], dead, Path(tmp) / "b.json", 0)
                c = redeemer.run_player({"playerId": "333", "state": "1", "name": ""}, ["AAA", "BBB"], dead, Path(tmp) / "c.json", 0)
        finally:
            redeemer.redeem, redeemer.time.sleep = original, original_sleep
        self.assertEqual(a["redeemed"], ["AAA"])
        self.assertEqual(dead, {"BBB"})
        self.assertEqual(b["checked"], 1)  # BBB already dead, so only AAA tried, then stop
        self.assertEqual(b["failed"], {"AAA": "wrong state for this player ID"})
        self.assertEqual(c["redeemed"], ["AAA"])
        self.assertNotIn(("333", "BBB"), calls)


if __name__ == "__main__":
    unittest.main(verbosity=2)
