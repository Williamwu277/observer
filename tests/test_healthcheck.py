import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scrapers"))

from models import ScrapeStatus, StatusResult
from scrape import ping_healthcheck, scrape_internships


class HealthcheckTests(unittest.TestCase):
    url = "https://hc-ping.com/example-secret"

    def setUp(self):
        dotenv = patch("scrape.load_dotenv")
        get = patch("scrape.requests.get")
        self.addCleanup(dotenv.stop)
        self.addCleanup(get.stop)
        dotenv.start()
        self.get = get.start()

    def test_unset_or_blank_url_skips_request(self):
        for env in ({}, {"HEALTHCHECK_WEBHOOK_URL": "  "}):
            with self.subTest(env=env), patch.dict("os.environ", env, clear=True):
                ping_healthcheck()
                self.get.assert_not_called()

    def test_configured_url_is_pinged_once(self):
        self.get.return_value.status_code = 200
        with patch.dict("os.environ", {"HEALTHCHECK_WEBHOOK_URL": f" {self.url} "}):
            ping_healthcheck()
        self.get.assert_called_once_with(self.url, timeout=10, allow_redirects=False)

    def test_ping_failures_warn_without_logging_the_url(self):
        self.get.return_value.status_code = 503
        with patch.dict("os.environ", {"HEALTHCHECK_WEBHOOK_URL": self.url}):
            with self.assertLogs("scrape", level="WARNING") as logs:
                ping_healthcheck()
                self.get.side_effect = requests.Timeout(self.url)
                ping_healthcheck()
        self.assertIn("HTTP 503", logs.output[0])
        self.assertIn("Could not reach", logs.output[1])
        self.assertNotIn(self.url, "\n".join(logs.output))


class HealthcheckRunTests(unittest.TestCase):
    @patch("scrape.ping_healthcheck")
    @patch("scrape.send_discord_summary")
    @patch("scrape.update_scraper_results", return_value=0)
    @patch("scrape.SheetManager")
    @patch("scrape.run_scrapers")
    @patch("scrape.sync_playwright")
    @patch("scrape.shutil.rmtree")
    def test_ping_only_after_a_trusted_non_debug_run(
        self, cleanup, playwright, run_scrapers, sheet, reconcile, summary, ping
    ):
        for statuses, debug, should_ping in (
            ((ScrapeStatus.OPERATIONAL, ScrapeStatus.DOWN), False, True),
            ((ScrapeStatus.CONFIDENT,), False, True),
            ((ScrapeStatus.DOWN, ScrapeStatus.QUESTIONABLE), False, False),
            ((), False, False),
            ((ScrapeStatus.OPERATIONAL,), True, False),
        ):
            with self.subTest(statuses=statuses, debug=debug):
                ping.reset_mock()
                reconcile.reset_mock()
                summary.reset_mock()
                results = [
                    StatusResult(str(i), "", status, "now", 0, 0)
                    for i, status in enumerate(statuses)
                ]
                run_scrapers.return_value = ({}, results)
                sheet.return_value.read_sheet.return_value = []

                def verify_order():
                    reconcile.assert_called_once()
                    summary.assert_called_once()

                ping.side_effect = verify_order
                with patch("scrape.send_discord_notifications", return_value=(0, 0)):
                    scrape_internships([result.company_name for result in results], debug)
                self.assertEqual(ping.call_count, int(should_ping))

        # A Sheets failure prevents the ping even if a scraper passed.
        ping.reset_mock()
        reconcile.side_effect = RuntimeError("Sheets unavailable")
        with self.assertRaisesRegex(RuntimeError, "Sheets unavailable"):
            scrape_internships(["0"])
        ping.assert_not_called()
