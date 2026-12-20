import unittest

from analysis import build_analysis, channel_baseline, row_to_metrics


class AnalysisTests(unittest.TestCase):
    def test_row_maps_metrics_and_ignores_video_dimension(self):
        headers = ["video", "views", "averageViewPercentage"]
        metrics = row_to_metrics(headers, ["abc", "120", "45.5"])
        self.assertEqual(metrics["views"], 120.0)
        self.assertEqual(metrics["averageViewPercentage"], 45.5)
        self.assertEqual(metrics["comments"], 0.0)

    def test_channel_baseline_uses_median(self):
        baseline = channel_baseline([{"views": 10}, {"views": 50}, {"views": 100}])
        self.assertEqual(baseline["views"], 50)

    def test_report_prompt_includes_evidence_and_no_unsupported_claims(self):
        target = {
            "views": 100, "estimatedMinutesWatched": 80, "averageViewDuration": 48,
            "averageViewPercentage": 40, "likes": 4, "comments": 1, "shares": 2,
            "subscribersGained": 3, "subscribersLost": 1,
        }
        peer = {**target, "views": 200, "averageViewPercentage": 55, "averageViewDuration": 60}
        result = build_analysis("abcdefghijk", "Lesson", target, [peer], "Grade 10", "Algebra", "2026-01-01 through 2026-01-31")
        self.assertIn("Views: 100", result["prompt"])
        self.assertIn("Grade 10", result["prompt"])
        self.assertIn("Do not claim to know CTR", result["prompt"])
        self.assertTrue(any("below the channel median" in note for note in result["insights"]))


if __name__ == "__main__":
    unittest.main()
