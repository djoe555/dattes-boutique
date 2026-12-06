import base64
import hashlib
from decimal import Decimal

from django.test import SimpleTestCase

from shop import cmi


class CmiHashTests(SimpleTestCase):
    def test_hash_matches_reference_algorithm(self):
        params = {"oid": "A|1", "amount": "10.00", "clientid": "123", "encoding": "UTF-8", "Hash": "ignored"}
        # tri insensible à la casse : amount, clientid, oid ; '|' échappé ; encoding et hash exclus
        plain = "10.00|123|A\\|1|KEY\\\\"
        expected = base64.b64encode(hashlib.sha512(plain.encode()).digest()).decode()
        self.assertEqual(cmi.compute_hash(params, "KEY\\"), expected)

    def test_verify_roundtrip(self):
        params = {"oid": "DT2612-ABCDE-1", "amount": "120.00", "ProcReturnCode": "00", "Response": "Approved"}
        params["HASH"] = cmi.compute_hash(params, "secret")
        self.assertTrue(cmi.verify_hash(params, "secret"))
        params["amount"] = "1.00"
        self.assertFalse(cmi.verify_hash(params, "secret"))

    def test_verify_rejects_missing_hash_or_key(self):
        self.assertFalse(cmi.verify_hash({"oid": "x"}, "secret"))
        self.assertFalse(cmi.verify_hash({"oid": "x", "HASH": "abc"}, ""))

    def test_amount_helpers(self):
        self.assertEqual(cmi.format_amount(Decimal("120")), "120.00")
        self.assertTrue(cmi.amount_matches("120.0", Decimal("120.00")))
        self.assertTrue(cmi.amount_matches("120,00", Decimal("120.00")))
        self.assertFalse(cmi.amount_matches("119.99", Decimal("120.00")))
        self.assertFalse(cmi.amount_matches(None, Decimal("120.00")))

    def test_reference_from_oid(self):
        self.assertEqual(cmi.reference_from_oid("DT2612-ABCDE-3"), "DT2612-ABCDE")
        self.assertEqual(cmi.reference_from_oid("DT2612-ABCDE"), "DT2612-ABCDE")
