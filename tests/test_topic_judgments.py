import unittest

from app.topic_judgments import build_judgments, SOURCES


class TopicJudgmentTests(unittest.TestCase):
    def test_processing_topic_shows_conditional_checks_with_traceable_basis(self):
        source = {"id": "reply", "source_url": SOURCES["trade"], "title": "广州国资委答复"}
        points = build_judgments("REAL-B-sasac", [source])
        self.assertEqual(len(points), 2)
        self.assertTrue(all(p["facts_needed"] and p["branches"] for p in points))
        self.assertTrue(all(p["sources"][0]["id"] == "reply" for p in points))
        self.assertIn("委托方式", str(points[1]["branches"]))

    def test_missing_source_never_produces_a_judgment(self):
        self.assertEqual(build_judgments("REAL-B-sasac", []), [])

    def test_outsourced_processing_covers_each_configured_field(self):
        from app import config
        from app.topic_judgments import PROCESSING_TOPICS

        self.assertEqual({topic_id.split("-")[-1] for topic_id in PROCESSING_TOPICS}, set(config.FIELDS))
        for topic_id, (title, question) in PROCESSING_TOPICS.items():
            self.assertIn("委托加工", title + question)
            sources = [{"id": key, "source_url": url} for key, url in SOURCES.items()]
            self.assertTrue(build_judgments(topic_id, sources))

    def test_client_topics_have_independent_checks_in_each_field(self):
        from app import config
        from app.topic_judgments import CLIENT_PROCESSING_TOPICS

        self.assertEqual({key.rsplit("-", 1)[1] for key in CLIENT_PROCESSING_TOPICS}, set(config.FIELDS))
        sources = [{"id": key, "source_url": url} for key, url in SOURCES.items()]
        for key, (title, _) in CLIENT_PROCESSING_TOPICS.items():
            self.assertIn("委托方", title)
            self.assertIn("委托加工", title)
            self.assertTrue(all(point["sources"] and point["facts_needed"] for point in build_judgments(key, sources)))
            self.assertTrue(build_judgments(key, sources))
