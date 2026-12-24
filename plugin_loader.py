"""Build rows without CSV conversion, NaN values or duplicate URLs."""
from tweepybot import valid


def additions(rows, events):
    existing = {r[0].strip() for r in rows if r}
    result = []
    for event in events:
        url = event["URL"].strip()
        if not valid(url) or not event["コメントjp"].strip():
            raise ValueError("Invalid event")
        if url in existing:
            continue
        existing.add(url)
        result.append([url, 0, event["コメントjp"], 0, 0, event["日付"], event["date"]])
    return result
