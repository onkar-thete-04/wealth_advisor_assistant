import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from tests.helpers import holding, raw_client, txn
from wealth_advisor.models import InvalidClient, parse_client
from wealth_advisor.tools.client_data import load_client


class ParseClientTest(unittest.TestCase):
    def test_valid_record_parses(self):
        client, problems = parse_client(raw_client())
        self.assertEqual(problems, [])
        self.assertIsInstance(client.holdings[0].price, Decimal)

    def test_bad_items_are_excluded_and_reported(self):
        raw = raw_client(
            holdings=[holding(price=None), holding(price=-1), holding(price="NaN"), holding()],
            transactions=[txn("2027-01-01", -5), txn("not-a-date", -5),
                          txn("2026-12-01", float("inf"))])
        client, problems = parse_client(raw)
        self.assertEqual((len(client.holdings), len(client.transactions), len(problems)), (1, 0, 6))

    def test_unknown_profile_is_not_guessed(self):
        client, problems = parse_client(raw_client(risk_profile="yolo"))
        self.assertIsNone(client.risk_profile)
        self.assertEqual(problems[0].section, "risk_profile")

    def test_missing_required_fields_reject_the_record(self):
        for field in ("id", "as_of", "base_currency"):
            with self.subTest(field), self.assertRaises(InvalidClient):
                parse_client({k: v for k, v in raw_client().items() if k != field})

    def test_wrong_types_do_not_crash(self):
        client, problems = parse_client(raw_client(holdings="nope", transactions=[1, None]))
        self.assertEqual((client.holdings, client.transactions, len(problems)), ([], [], 3))
        with self.assertRaises(InvalidClient):
            parse_client([1, 2])

    def test_missing_sections_are_reported_but_empty_lists_are_fine(self):
        raw = {k: v for k, v in raw_client().items() if k not in ("holdings", "transactions")}
        _, problems = parse_client(raw)
        self.assertEqual([p.section for p in problems], ["holdings", "transactions"])
        self.assertEqual(parse_client(raw_client(holdings=[]))[1], [])

    def test_absurdly_large_numbers_are_bad_data(self):
        client, problems = parse_client(raw_client(holdings=[holding(quantity=1e15, price=1e15)]))
        self.assertEqual((client.holdings, len(problems)), ([], 1))

    def test_diversified_is_an_optional_true_or_false(self):
        client, problems = parse_client(raw_client(holdings=[holding(diversified=True), holding()]))
        self.assertEqual(([h.diversified for h in client.holdings], problems), ([True, False], []))
        self.assertEqual(len(parse_client(raw_client(holdings=[holding(diversified="yes")]))[1]), 1)

    def test_text_is_single_line_and_capped(self):
        client, _ = parse_client(raw_client(name="a\nb\x00" + "c" * 500))
        self.assertNotIn("\n", client.name)
        self.assertEqual(len(client.name), 200)


class LoadClientTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        (self.dir / "T1.json").write_text(json.dumps(raw_client()), "utf-8")
        (self.dir / "BAD.json").write_text("{", "utf-8")
        (self.dir / "T2.json").write_text(json.dumps(raw_client()), "utf-8")

    def test_loads_by_id(self):
        client, _ = load_client(self.dir, "T1")
        self.assertEqual(client.id, "T1")

    def test_unsafe_or_mismatched_ids_and_corrupt_files_are_refused(self):
        for client_id in ("../T1", "a/b", "", "BAD", "T2", "MISSING"):
            with self.subTest(client_id), self.assertRaises(InvalidClient):
                load_client(self.dir, client_id)
