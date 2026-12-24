"""Shared offline checks. No Google or X credentials required."""
import datetime as dt
import os
from pathlib import Path
import re
import tomllib
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
JST = ZoneInfo("Asia/Tokyo")
CONFIG = tomllib.loads((ROOT / "bot_settings.toml").read_text())
BOTS = ("detadon", "lifeloop")


def schedule(bot):
    # The Actions file is the sole source of timing. Reject unsupported cron.
    if bot not in BOTS:
        raise ValueError("unknown bot")
    workflow = (ROOT / ".github/workflows" / f"{bot}-weekly.yml").read_text()
    expressions = re.findall(r"^\s*- cron: '([^']+)'\s*$", workflow, re.M)
    if len(expressions) != 1:
        raise ValueError("expected one weekly schedule")
    minute, hour, day, month, weekday = expressions[0].split()
    if (day, month) != ("*", "*") or not 0 <= int(weekday) <= 6:
        raise ValueError("expected weekly UTC cron")
    sunday = dt.datetime(2023, 1, 1, int(hour), int(minute), tzinfo=dt.timezone.utc)
    return (sunday + dt.timedelta(days=int(weekday))).astimezone(JST)


def in_window(bot, date):
    cfg = CONFIG[bot]
    return (cfg.get("first", dt.date.min) <= date <= cfg.get("last", dt.date.max)
            and date.weekday() == schedule(bot).weekday())


def enabled(bot):
    # Preserve deployed switches during migration. Only Detadon has an
    # approved legacy schedule that predates the positive enable variable.
    flag = os.getenv(bot.upper() + "_ENABLED", "")
    if bot == "detadon" and not flag:
        flag = "yes"
    return (CONFIG[bot]["enabled"] is True and flag == "yes"
            and (bot != "detadon" or os.getenv("DETADON_PAUSED", "") in ("", "no")))


def require_live(bot, date):
    expected = dict(GITHUB_EVENT_NAME="schedule", GITHUB_REF="refs/heads/main",
                    GITHUB_RUN_ATTEMPT="1", GITHUB_REPOSITORY="ganase/tweepybot")
    if (any(os.getenv(k) != v for k, v in expected.items())
            or not enabled(bot) or not in_window(bot, date)):
        raise PermissionError("live gate")


def affordable(bot, attempts):
    cfg, price = CONFIG[bot], CONFIG["pricing"]
    unit = price["identity"] + price["linked_post"]
    history = attempts * max(unit, price["historical_floor"], 210)
    return (0 <= attempts < min(22, cfg["max_attempts"])
            and history + max(10, cfg["initial_reserve"]) + max(unit, 210)
            <= min(5000, cfg["budget"]))


def validate():
    for key in ("identity", "linked_post", "historical_floor"):
        if type(CONFIG["pricing"][key]) is not int or CONFIG["pricing"][key] <= 0:
            raise ValueError(key)
    for bot in BOTS:
        cfg = CONFIG[bot]
        schedule(bot)
        if type(cfg["enabled"]) is not bool:
            raise ValueError("enabled")
        for key, limit in (("budget", 5000), ("initial_reserve", 5000), ("max_attempts", 22)):
            if type(cfg[key]) is not int or not 0 < cfg[key] <= limit:
                raise ValueError(key)
    cfg = CONFIG["detadon"]
    src = cfg["source"]
    if (cfg["first"] > cfg["last"] or type(cfg["warn_days"]) is not int
            or cfg["warn_days"] < 0 or type(src["enabled"]) is not bool
            or src["kind"] != "tableau"
            or any(type(src[k]) is not int for k in ("max_pages", "min_hours", "max_days"))
            or not 1 <= src["max_pages"] <= 20
            or not 0 <= src["min_hours"] < src["max_days"] * 24):
        raise ValueError("invalid campaign or source")


def status(bot, date):
    cfg = CONFIG[bot]
    when = schedule(bot)
    print(bot, "JST", when.strftime("%a %H:%M"), "enabled", enabled(bot))
    if "last" in cfg:
        days = (cfg["last"] - date).days
        if days <= cfg["warn_days"]:
            message = f"{bot} final date {cfg['last']} JST, days left: {days}"
            print("::warning::" + message)
            if os.getenv("GITHUB_STEP_SUMMARY"):
                with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
                    print(message, file=out)


validate()
if __name__ == "__main__":
    import sys
    names = sys.argv[1:] or BOTS
    for name in names:
        today = dt.datetime.now(JST).date()
        status(name, today)
        if len(names) == 1 and os.getenv("GITHUB_OUTPUT"):
            ready = enabled(name) and in_window(name, today)
            if name == "detadon" and not CONFIG[name]["source"]["enabled"]:
                ready = False
            with open(os.environ["GITHUB_OUTPUT"], "a") as out:
                print("ready=" + str(ready).lower(), file=out)
