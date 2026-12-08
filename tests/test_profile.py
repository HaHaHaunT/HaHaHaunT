import io
import json
import tempfile
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from scripts.github_api import APIError, GitHubAPI, collection_query, get_public_activity
from scripts.render_activity import coordinates, smooth_path
from scripts.svg import LAYOUT, ROOT, svg, text
from scripts.update_profile import collect, normalize_calendar, picture, public_url, publish_batch, render_all
from scripts.validate_assets import validate_svg, validate_tree


class Response(io.BytesIO):
    def __init__(self, value):
        super().__init__(json.dumps(value).encode())


def http_error(status, headers=None):
    return urllib.error.HTTPError("https://api.github.com/test", status, "failed", headers or {}, None)


def connection(nodes, more=False, cursor=None):
    return {"nodes": nodes, "pageInfo": {"hasNextPage": more, "endCursor": cursor}}


class APIRequestTests(unittest.TestCase):
    def test_temporary_failure_retries_then_succeeds(self):
        opener = Mock(side_effect=[http_error(503), http_error(429, {"Retry-After": "3"}), Response({"ok": True})])
        sleep = Mock()
        self.assertEqual(GitHubAPI("test", opener, sleep).request("/test"), {"ok": True})
        self.assertEqual(opener.call_count, 3)
        self.assertEqual([x.args[0] for x in sleep.call_args_list], [2, 4])

    def test_auth_failure_does_not_retry_or_leak_body(self):
        opener = Mock(side_effect=http_error(401))
        with self.assertRaisesRegex(APIError, "HTTP 401"):
            GitHubAPI("never-log-this", opener).request("/test")
        self.assertEqual(opener.call_count, 1)

    def test_rate_limit_does_not_sleep_for_hours(self):
        sleep = Mock()
        with self.assertRaises(APIError):
            GitHubAPI("test", Mock(side_effect=http_error(429, {"Retry-After": "3600"})), sleep).request("/test")
        sleep.assert_not_called()

    def test_network_failure_is_bounded(self):
        opener = Mock(side_effect=urllib.error.URLError("offline"))
        with self.assertRaises(APIError):
            GitHubAPI("test", opener, Mock()).request("/test")
        self.assertEqual(opener.call_count, 3)

    def test_only_confirmed_missing_release_returns_none(self):
        self.assertIsNone(GitHubAPI("test", Mock(side_effect=http_error(404))).request("/test", missing_ok=True))
        with self.assertRaises(APIError):
            GitHubAPI("test", Mock(side_effect=http_error(403))).request("/test", missing_ok=True)

    def test_token_never_sent_to_public_repository_discovery(self):
        opener = Mock(return_value=Response([]))
        self.assertEqual(GitHubAPI("private-token", opener).public_repositories("example"), [])
        self.assertNotIn("Authorization", opener.call_args.args[0].headers)

    def test_api_origin_is_fixed(self):
        with self.assertRaises(ValueError):
            GitHubAPI("secret").request("https://example.com/")
        with self.assertRaises(ValueError):
            GitHubAPI("secret").request("//example.com/")

    def test_repository_list_is_paginated(self):
        opener = Mock(side_effect=[Response([{"private": False}] * 100), Response([{"private": False}])])
        self.assertEqual(len(GitHubAPI("test", opener).public_repositories("example")), 101)

    def test_private_repository_in_discovery_fails_closed(self):
        with self.assertRaises(APIError):
            GitHubAPI("test", Mock(return_value=Response([{"private": True}]))).public_repositories("example")

    def test_graphql_errors_never_expose_response(self):
        api = GitHubAPI("test", Mock(return_value=Response({"errors": [{"message": "nonpublic detail"}]})))
        with self.assertRaises(APIError) as caught:
            api.graphql("query", {})
        self.assertNotIn("nonpublic", str(caught.exception))

    def test_query_declares_cursor_only_when_used(self):
        self.assertNotIn("$after", collection_query("totalCommitContributions"))
        self.assertIn("$after:String", collection_query("issueContributions(after:$after){nodes{occurredAt}}"))


class CalendarTests(unittest.TestCase):
    def test_public_only_counts_and_pagination(self):
        public = {"isPrivate": False}
        private = {"isPrivate": True}
        occurred = "2026-12-08T00:00:00Z"
        repo_node = lambda repository, restricted=False: {"occurredAt": occurred, "isRestricted": restricted, "repository": repository}
        api = Mock()
        api.graphql.side_effect = [
            {"contributionCalendar": {"weeks": [{"contributionDays": [{"date": "2026-12-08", "contributionCount": 90}]}]},
             "totalRepositoriesWithContributedCommits": 2,
             "commitContributionsByRepository": [
                 {"repository": public, "contributions": connection([{"occurredAt": occurred, "commitCount": 3}])},
                 {"repository": private, "contributions": connection([{"occurredAt": occurred, "commitCount": 80}])}]},
            {"issueContributions": connection([{"occurredAt": occurred, "isRestricted": False, "issue": {"repository": public}}], True, "next")},
            {"issueContributions": connection([{"occurredAt": occurred, "isRestricted": True}])},
            {"pullRequestContributions": connection([{"occurredAt": occurred, "isRestricted": False, "pullRequest": {"repository": private}}])},
            {"pullRequestReviewContributions": connection([repo_node(public)])},
            {"repositoryContributions": connection([repo_node(public), repo_node(private)])},
        ]
        days, totals = get_public_activity(api, "example", datetime(2026, 12, 8, tzinfo=timezone.utc), datetime(2026, 12, 8, 23, tzinfo=timezone.utc))
        self.assertEqual(days, {"2026-12-08": 6})
        self.assertEqual(totals, {"commits": 3, "issues": 1, "pull_requests": 0, "reviews": 1, "repositories": 1})
        self.assertEqual(api.graphql.call_args_list[2].args[1]["after"], "next")

    def test_missing_day_is_not_zero(self):
        with self.assertRaises(APIError):
            normalize_calendar({"2026-12-08": 0}, date(2026, 12, 7), date(2026, 12, 8))

    def test_real_zero_and_leap_day_are_retained(self):
        days = {"2024-02-28": 1, "2024-02-29": 0, "2024-03-01": 2}
        self.assertEqual([v["count"] for v in normalize_calendar(days, date(2024, 2, 28), date(2024, 3, 1))], [1, 0, 2])

    def test_negative_boolean_and_missing_values_are_rejected(self):
        for value in [-1, True, None, 1.2]:
            with self.assertRaises(APIError):
                normalize_calendar({"2026-12-08": value}, date(2026, 12, 8), date(2026, 12, 8))

    def test_coordinates_are_exact_and_never_overshoot(self):
        points, ceiling = coordinates([0, 4, 0, 9], 10, 20, 600, 200)
        self.assertEqual(points[0], (10, 220))
        self.assertEqual(ceiling, 12)
        self.assertAlmostEqual(points[-1][1], 70)
        self.assertTrue(all(20 <= y <= 220 for _, y in points))

    def test_zero_chart_has_valid_nonzero_axis(self):
        points, ceiling = coordinates([0] * 30, 0, 0, 600, 200)
        self.assertGreater(ceiling, 0)
        self.assertTrue(all(y == 200 for _, y in points))

    def test_smooth_curve_never_invents_peaks(self):
        points, _ = coordinates([0, 9, 0, 2, 8, 8], 0, 0, 600, 200)
        self.assertEqual(smooth_path(points).count(" C"), len(points) - 1)
        for (_, y0), (_, y1) in zip(points, points[1:]):
            for i in range(101):
                t = i / 100
                # The exact cubic used by the renderer has controls y0, y0, y1, y1.
                y = (1 - t) ** 3 * y0 + 3 * (1 - t) ** 2 * t * y0 + 3 * (1 - t) * t ** 2 * y1 + t ** 3 * y1
                self.assertGreaterEqual(y + 1e-10, min(y0, y1))
                self.assertLessEqual(y - 1e-10, max(y0, y1))

    def test_current_year_does_not_absorb_previous_december(self):
        now = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)
        api = Mock()
        api.public_repositories.return_value = []
        current = {"2027-01-01": 3, "2027-01-02": 4}
        earlier = {(date(2026, 12, 4) + timedelta(days=i)).isoformat(): 1 for i in range(28)}
        totals = {"commits": 7, "pull_requests": 0, "issues": 0, "reviews": 0, "repositories": 0}
        with patch("scripts.update_profile.get_public_activity", side_effect=[(current, totals), (earlier, {"commits": 28})]):
            data = collect(api, {"username": "example", "projects": [], "activity_days": 30}, now)
        self.assertEqual(data["year_total"], 7)
        self.assertEqual(sum(d["count"] for d in data["days"]), 35)
        self.assertEqual(len(data["days"]), 30)


class RenderingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = json.loads((ROOT / "config/profile.json").read_text(encoding="utf-8"))
        cls.data = json.loads((ROOT / "assets/generated/public-data.json").read_text(encoding="utf-8"))

    def test_all_generated_assets_are_valid_and_within_budget(self):
        output = render_all(self.config, self.data)
        for path, content in output.items():
            if path.endswith(".svg"):
                validate_svg(content, 500_000 if "/banner/" in path else 50_000)
        initial = [len(v.encode()) for k, v in output.items() if k.endswith("-dark.svg") and "-mobile" not in k]
        self.assertLess(sum(initial), 1_000_000)

    def test_xml_escaping_round_trips_untrusted_text(self):
        value = '<script>alert("test")</script> & Русский'
        result = svg(100, 100, text(1, 20, value, fill="#000"), value)
        validate_svg(result)
        root = ET.fromstring(result)
        self.assertEqual(root[-1].text, value)
        self.assertNotIn("<script>", result)

    def test_external_resources_events_and_scripts_are_rejected(self):
        for body in ['<script/>', '<image href="https://example.com/a.png"/>', '<path onload="x()"/>', '<path fill="url(https://example.com/a)"/>', '<foreignObject/>']:
            with self.assertRaises(ValueError):
                validate_svg(svg(100, 100, body, "test"))

    def test_releases_must_use_real_github_https_urls(self):
        for url in ["javascript:alert(1)", "http://github.com/x/y", "https://github.com.evil.test/x", "https://u:pass@github.com/x/y"]:
            with self.assertRaises(ValueError):
                public_url(url)
        self.assertEqual(public_url("https://github.com/example/project/releases/latest"), "https://github.com/example/project/releases/latest")

    def test_picture_has_theme_mobile_and_fallback(self):
        result = picture("assets/test", 'A " B')
        self.assertIn(f'max-width: {LAYOUT["mobile_breakpoint"]}px', result)
        self.assertIn("prefers-color-scheme: dark", result)
        self.assertIn('<img src="assets/test-light.svg"', result)
        self.assertIn("&quot;", result)

    def test_same_input_produces_identical_files(self):
        self.assertEqual(render_all(self.config, self.data), render_all(self.config, self.data))

    def test_invalid_batch_keeps_previous_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / ".cache").mkdir()
            (root / "README.md").write_text("known good")
            with self.assertRaises(ValueError):
                publish_batch(root, {"README.md": "new", "assets/broken.svg": "<svg"})
            self.assertEqual((root / "README.md").read_text(), "known good")

    def test_unchanged_files_are_not_rewritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / ".cache").mkdir()
            self.assertEqual(publish_batch(root, {"README.md": "same"}), 1)
            before = (root / "README.md").stat().st_mtime_ns
            self.assertEqual(publish_batch(root, {"README.md": "same"}), 0)
            self.assertEqual((root / "README.md").stat().st_mtime_ns, before)

    def test_api_failure_cannot_replace_good_graphics(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "README.md").write_text("known good")
            api = Mock()
            api.public_repositories.side_effect = APIError("offline")
            with self.assertRaises(APIError):
                data = collect(api, self.config, datetime.now(timezone.utc))
                publish_batch(root, render_all(self.config, data))
            self.assertEqual((root / "README.md").read_text(), "known good")

    def test_committed_tree_has_valid_xml(self):
        self.assertGreater(validate_tree(ROOT), 20)

    def test_stale_showcase_is_removed_only_after_valid_batch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / ".cache").mkdir()
            cards = root / "assets/generated"
            cards.mkdir(parents=True)
            old = cards / "project-0-dark.svg"
            old.write_text("old public card")
            with self.assertRaises(ValueError):
                publish_batch(root, {"assets/broken.svg": "<svg"})
            self.assertTrue(old.exists())
            publish_batch(root, {"README.md": "No public projects"})
            self.assertFalse(old.exists())

    def test_readme_images_and_relative_links_exist(self):
        import re
        output = render_all(self.config, self.data)
        for path in re.findall(r'(?:src|srcset)="([^"]+)"', output["README.md"]):
            self.assertIn(path, output)
        self.assertTrue((ROOT / "docs/MAINTENANCE.md").is_file())

    def test_sensitive_marker_in_svg_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_svg(svg(100, 100, text(1, 20, "ghp_" + "x" * 36), "test"))


if __name__ == "__main__":
    unittest.main()
