import datetime as dt
import os
import unittest
from unittest.mock import patch

import bot_policy as p
import detadon

MON = dt.date(2026, 12, 28)
WED = dt.date(2026, 12, 30)
LIVE = dict(GITHUB_EVENT_NAME="schedule", GITHUB_REF="refs/heads/main",
            GITHUB_RUN_ATTEMPT="1", GITHUB_REPOSITORY="ganase/tweepybot",
            LIFELOOP_ENABLED="yes", DETADON_ENABLED="yes")


class PolicyTests(unittest.TestCase):
    def setUp(self):
        # Fixed fixtures keep the tests independent of operator overrides.
        self.enterContext(patch.dict(p.CONFIG["pricing"], identity=10, linked_post=200, historical_floor=210))
        for bot in p.BOTS:
            self.enterContext(patch.dict(p.CONFIG[bot], enabled=True, budget=5000,
                                        initial_reserve=10, max_attempts=22))
        self.enterContext(patch.dict(p.CONFIG["detadon"], first=MON, last=dt.date(2027,5,24), warn_days=14))

    def test_timezone(self):
        with patch("pathlib.Path.read_text", return_value="    - cron: '30 23 * * 0'"):
            when = p.schedule("detadon")
            self.assertEqual((when.weekday(), when.hour, when.minute), (0, 8, 30))

    def test_invalid_schedule(self):
        with patch("pathlib.Path.read_text", return_value="    - cron: '30 23 * * *'"):
            with self.assertRaises(ValueError):
                p.schedule("detadon")

    def test_guards(self):
        with patch.dict(os.environ, LIVE, clear=True):
            with patch.object(p, "schedule", side_effect=lambda bot: MON if bot=="detadon" else WED):
                p.require_live("detadon", MON)
                p.require_live("lifeloop", WED)
            for key, val in [("GITHUB_EVENT_NAME", "workflow_dispatch"),
                             ("GITHUB_RUN_ATTEMPT", "2"), ("GITHUB_REF", "other"),
                             ("GITHUB_REPOSITORY", "another/repo")]:
                with patch.dict(os.environ, {key: val}), self.assertRaises(PermissionError):
                    p.require_live("lifeloop", WED)

    def test_migration(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertTrue(p.enabled("detadon"))
            self.assertFalse(p.enabled("lifeloop"))
        with patch.dict(os.environ, LIVE | {"DETADON_PAUSED": "yes"}, clear=True):
            self.assertFalse(p.enabled("detadon"))
            self.assertTrue(p.enabled("lifeloop"))

    def test_off(self):
        for name in p.BOTS:
            with patch.dict(os.environ, {name.upper()+"_ENABLED":"no"}):
                self.assertFalse(p.enabled(name))
            with patch.dict(p.CONFIG[name], enabled=False):
                self.assertFalse(p.enabled(name))

    def test_caps(self):
        for name in p.BOTS:
            self.assertTrue(p.affordable(name, 21))
            self.assertFalse(p.affordable(name, 22))
            with patch.dict(p.CONFIG["pricing"], linked_post=250):
                self.assertFalse(p.affordable(name, 19))
            with patch.dict(p.CONFIG[name], budget=430):
                self.assertTrue(p.affordable(name, 1))
                self.assertFalse(p.affordable(name, 2))

    def test_notice(self):
        end = p.CONFIG["detadon"]["last"]
        with patch.dict(os.environ, {}, clear=True), patch("builtins.print") as out:
            p.status("detadon", end - dt.timedelta(days=14))
            self.assertIn("::warning::", out.call_args.args[0])
        self.assertFalse(p.in_window("detadon", end + dt.timedelta(days=7)))

    def test_source_off(self):
        with patch.dict(detadon.SOURCE, enabled=False), patch("detadon.feed") as feed:
            self.assertEqual(detadon.collect(), [])
            feed.assert_not_called()

    def test_source_limit(self):
        with patch.dict(detadon.SOURCE, enabled=True, max_pages=3), patch("detadon.feed") as feed:
            detadon.collect()
            feed.assert_called_once_with(3)

    def test_windows(self):
        now = dt.datetime(2026,12,28,8,30,tzinfo=p.JST)
        events = [(detadon.PREFIX+"demo/",dict(name="Tokyo",startDate="2026-12-28T11:00:00+09:00"))]
        with patch.dict(detadon.SOURCE, min_hours=3):
            self.assertIsNone(detadon.select(events, set(), now))
        with patch.dict(detadon.SOURCE, min_hours=2):
            self.assertIsNotNone(detadon.select(events, set(), now))

    def test_bad_config(self):
        for entry, value in [(detadon.SOURCE, dict(max_pages=-1)),
                             (p.CONFIG["pricing"], dict(identity=0)),
                             (p.CONFIG["lifeloop"], dict(budget=5001))]:
            with patch.dict(entry, value), self.assertRaises(ValueError):
                p.validate()
