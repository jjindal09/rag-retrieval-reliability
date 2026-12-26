"""Offline-only validation tests; never call the API."""
import unittest
from optional_openai import build_payload,validate,extract_response
from rag_lab import read_json,retrieve

class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.result=retrieve("meal reimbursement","employee","2026-12-25",read_json("corpus.json"),read_json("aliases.json"))
        self.valid={"answer":"EUR 35 per meal","source_id":"meal-v2","evidence_quote":"Policy requirement: EUR 35 per meal."}
    def test_schema_and_no_key_in_payload(self):
        body=build_payload("meal reimbursement",self.result,"local-user-selected-model")
        self.assertFalse(body["store"]);self.assertTrue(body["text"]["format"]["strict"])
        self.assertNotIn("api_key",body)
        self.assertNotIn("tools",body)
    def test_valid_quote(self):
        self.assertTrue(validate(self.result,self.valid))
    def test_wrong_version_rejected(self):
        self.assertFalse(validate(self.result,{**self.valid,"source_id":"meal-v1"}))
    def test_invented_answer_rejected(self):
        self.assertFalse(validate(self.result,{**self.valid,"answer":"EUR 45"}))
    def test_invented_quote_rejected(self):
        self.assertFalse(validate(self.result,{**self.valid,"evidence_quote":"Managers receive EUR 35 per meal."}))
    def test_missing_source_disallows_payload(self):
        with self.assertRaises(ValueError):build_payload("unknown",{"source":None},"model")
    def test_incomplete_response_rejected(self):
        with self.assertRaises(ValueError):extract_response({"status":"incomplete"})
    def test_refusal_rejected(self):
        with self.assertRaises(ValueError):extract_response({"status":"completed","output":[{"type":"message","content":[{"type":"refusal"}]}]})

if __name__=="__main__":unittest.main()
