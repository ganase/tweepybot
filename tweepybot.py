"""Detadon only. Scheduled runs are read-only until explicitly commissioned."""
import os
import json
import re
import sys

HEAD = ["URL", "完了", "コメントjp"]


def target(book):
    tabs = book.worksheets()
    gid = int(os.environ.get("GID", "803084007"))
    for tab in tabs:
        if tab.id == gid:
            return tab
    if len(tabs) == 1 and 'GID' not in os.environ:
        return tabs[0]
    raise ValueError("Sheet ID missing")


def connect():
    import gspread
    creds = json.loads(os.environ['SERVICE_ACCOUNT_JSON'])
    if creds.get('token_uri') != 'https://oauth2.googleapis.com/token':
        raise ValueError("Invalid endpoint")
    key = re.match(r'https://docs.google.com/spreadsheets/d/([a-zA-Z0-9_-]+)', os.environ['SPREADSHEET_URL'])
    if not key:
        raise ValueError("Invalid sheet URL")
    client = gspread.service_account_from_dict(creds, scopes=[
        'https://www.googleapis.com/auth/spreadsheets.readonly'])
    return target(client.open_by_key(key[1]))


def read(sheet):
    rows = sheet.get_all_values()
    if not rows:
        raise ValueError("Missing sheet")
    if rows[0][:3] == ["URL", "完了", "コメント"]:
        if len(rows[0]) > 7 and rows[0][7] != "コメントjp":
            raise ValueError("Unexpected translated column")
        return [r[:2] + [(r[7].strip() if len(r)>7 else "") or (r[2] if len(r)>2 else "")] for r in rows[1:]]
    if rows[0][:3] != HEAD:
        raise ValueError("Invalid headers")
    return rows[1:]


def valid(url):
    return bool(re.fullmatch(r'https://usergroups[.]tableau[.]com/events/details/[^\s]+', url))


def pending(rows):
    seen = set()
    for row in rows:
        if len(row) >= 2 and row[1].strip() == "SENDING":
            raise RuntimeError("Check previous submission")
        if len(row) >= 2 and row[1].strip() == "1":
            seen.add(row[0].strip())
    for n, row in enumerate(rows, 2):
        if len(row) < 2 or row[1].strip() != "0":
            continue
        url = row[0].strip()
        if url in seen:
            continue
        if not valid(url) or len(row) < 3 or not row[2].strip():
            continue
        seen.add(url)
        yield n, url, row[2].strip()


def send_one(sheet, api, expected, current_urls):
    """Adapter for a future authenticated job. Never called by preview."""
    item = next(pending(read(sheet)), None)
    if not item or item[1] not in current_urls:
        return
    if not expected or api.get_me(user_auth=False).data.username.casefold() != expected.casefold():
        raise PermissionError("Account mismatch")
    if next(pending(read(sheet)), None) != item:
        raise RuntimeError("Sheet changed")
    n, url, title = item
    sheet.update_cell(n, 2, "SENDING")
    receipt = api.create_tweet(text=title[:120]+" "+url, user_auth=False)
    post = str(receipt.data["id"])
    if not post.isascii() or not post.isdecimal():
        raise RuntimeError("Invalid receipt")
    if sheet.row_values(n)[:2] != [url, "SENDING"]:
        raise RuntimeError("Review receipt before retry")
    sheet.update_cell(n, 2, 1)
    return post


def main():
    from plugin_loader import additions
    from plugins.cl0001 import scrape
    rows = read(connect())
    del os.environ['SERVICE_ACCOUNT_JSON'], os.environ['SPREADSHEET_URL']
    events = scrape()
    new = additions(rows, events)
    current = {e["URL"] for e in events}
    ready = [r for r in pending(rows) if r[1] in current]
    print("PASS preview only; scraped", len(events), "new", len(new),
          "pending on current feed", len(ready))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        sys.exit("Detadon failed: "+type(exc).__name__)
