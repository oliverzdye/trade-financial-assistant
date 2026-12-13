import tempfile
import unittest
from unittest.mock import patch

from app import config, database as db


class ResearchSearchTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(config, "DB_PATH", directory + "/search.db"))
        self.enterContext(patch.object(db, "_CONN", None))
        db.init_db()
        self.addCleanup(db.get_conn().close)

    def test_regulations_search_body_and_normalize_document_numbers(self):
        db.upsert_regulation({
            "id": "rule", "title": "企业会计准则第14号——收入",
            "doc_no": "财会〔２０１７〕 ２２号", "source_type": "采集",
            "clauses": ["取得商品控制权后确认收入。"], "fields": ["accounting"],
        })
        options = {"business_related": False, "field": "accounting"}
        for keyword in ("控制权", "收入 控制权", "财会[2017]22号"):
            with self.subTest(keyword=keyword):
                result = db.list_regulations(q=keyword, **options)
                self.assertEqual([item["id"] for item in result["items"]], ["rule"])
                self.assertEqual(result["items"][0]["clauses"], [])
        self.assertEqual(db.list_regulations(q="%", **options)["total"], 0)
        self.assertEqual(db.list_regulations(q="控制权", business="B")["total"], 0)

    def test_topics_and_cases_search_details_without_exposing_unverified_records(self):
        for ident, demo in (("live", 0), ("demo", 1)):
            db.upsert_topic({"id": ident, "business": "A", "field": "accounting", "title": "收入专题", "content": {"basis": "商品控制权"}, "demo": demo})
        for ident, verified in (("live", "captured"), ("hidden", "unverified")):
            db.upsert_case({"id": ident, "title": "财务披露", "structure": "判断商品控制权", "verified": verified})
        self.assertEqual([item["id"] for item in db.list_topics(q="控制权")["items"]], ["live"])
        self.assertEqual([item["id"] for item in db.list_cases(q="控制权")["items"]], ["live"])
