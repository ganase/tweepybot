"""Isolated weekly publisher. Default invocation only previews."""
import datetime as dt
import os, re, sys, json
import bot_policy as policy
from bot_policy import JST
from tableau_source import PREFIX, feed
from x_auth import DETADON_ACCOUNT as ACCOUNT, oauth1_credentials, verify_detadon

SOURCE = policy.CONFIG["detadon"]["source"]


def collect():
    if not SOURCE["enabled"]:
        return []
    return list(feed(SOURCE["max_pages"]))


def select(events, seen, now):
    choices = []
    for url, e in events:
        if not re.fullmatch(re.escape(PREFIX)+r'[A-Za-z0-9_%-]+/?', url) or url.rstrip('/') in seen:
            continue
        if not str(e.get('eventStatus','EventScheduled')).endswith('EventScheduled'):
            continue
        try:
            start = dt.datetime.fromisoformat(e['startDate'].replace('Z','+00:00'))
        except (TypeError, ValueError, KeyError):
            continue
        earliest = now + dt.timedelta(hours=SOURCE['min_hours'])
        latest = now + dt.timedelta(days=SOURCE['max_days'])
        if not start.tzinfo or not earliest < start < latest:
            continue
        title = ' '.join(e['name'].split())
        if not title or re.search(r'[@＠]|https?:|www\.|\w+\.\w+|cancelled|canceled|中止',title,re.I):
            continue
        choices.append((start.astimezone(JST),url,title))
    return min(choices,default=None)


def publish(sheet, item, now, auth):
    import requests
    week = now.strftime('%G-W%V')
    if not item:
        return
    if not policy.in_window('detadon', now.date()):
        print("Outside approved campaign")
        return
    start,url,title = item
    text = f"Tableauのイベントを紹介するドン！\n{start:%m/%d %H:%M}（日本時間）\n{title[:80]}\n{url}"
    def check():
        rows = sheet.get_all_values()
        if not rows or rows[0]!=HEADER:
            raise ValueError('Invalid journal')
        if not policy.affordable('detadon', len(rows)-1):
            raise RuntimeError('Budget limit')
        if any(len(r)!=4 or not re.fullmatch(r'https://x[.]com/DATA_Noodler/status/[0-9]+',r[3]) or r[0]==week or r[1].rstrip('/')==url.rstrip('/') for r in rows[1:]):
            raise RuntimeError('Review journal')
        return len(rows)+1
    n=check()
    record=[week,url,text,'SENDING']
    sheet.append_row(record,value_input_option='RAW')
    if sheet.row_values(n)!=record:
        raise RuntimeError('Reservation changed')
    options = dict(auth=auth,timeout=20,allow_redirects=False)
    verify_detadon(requests, options)
    if sheet.row_values(n)!=record:
        raise RuntimeError('Reservation changed')
    result=requests.post('https://api.x.com/2/tweets',json={'text':text},**options)
    result.raise_for_status()
    post=str(result.json()['data']['id'])
    if not re.fullmatch('[0-9]+',post):
        raise ValueError('Receipt')
    receipt=f'https://x.com/{ACCOUNT}/status/{post}'
    print(receipt)
    if sheet.row_values(n)==record:
        sheet.update_cell(n,4,receipt)
    else:
        raise RuntimeError('Check receipt')


HEADER=['週','URL','投稿文','結果']
TAB='デタドン週次'


def main():
    import gspread
    live = sys.argv[1:]==['--publish']
    if live:
        policy.require_live("detadon", dt.datetime.now(JST).date())
    if not SOURCE["enabled"]:
        print("Web collection disabled; no automatic substitute")
        return
    creds=json.loads(os.environ.pop('SERVICE_ACCOUNT_JSON'))
    key=re.match(r'https://docs.google.com/spreadsheets/d/([\w-]+)',os.environ.pop('SPREADSHEET_URL'))[1]
    if creds['token_uri']!='https://oauth2.googleapis.com/token':
        raise ValueError
    auth=None
    if live:
        auth=oauth1_credentials()
    import time
    for attempt in range(3):
        try:
            book=gspread.service_account_from_dict(creds,scopes=["https://www.googleapis.com/auth/spreadsheets"+("" if live else ".readonly")]).open_by_key(key)
            tabs=book.worksheets()
            source=next(t for t in tabs if t.id==803084007)
            rows=source.get("A1:B",pad_values=True)
            break
        except gspread.exceptions.APIError as err:
            if err.response.status_code not in (429,500,502,503,504) or attempt==2: raise
            time.sleep(3*(attempt+1))
    if rows[0][:2]!=['URL','完了']:
        raise ValueError
    seen={r[0].rstrip('/') for r in rows[1:] if len(r)>1 and r[1]!='0'}
    journal=next((t for t in tabs if t.title==TAB),None)
    if journal:
        history=journal.get_all_values()
        if not history or history[0]!=HEADER or any(len(r)!=4 or r[3]=='SENDING' for r in history[1:]):
            raise RuntimeError('Review journal')
        seen.update(r[1].rstrip('/') for r in history[1:])
    events=collect()
    now=dt.datetime.now(JST)
    item=select(events,seen,now)
    print("Event records",len(events),"candidate",bool(item))
    if not events:
        raise ValueError("Missing metadata")
    if live and item:
        if journal is None:
            journal=book.add_worksheet(title=TAB,rows=200,cols=4)
            journal.append_row(HEADER)
        publish(journal,item,now,auth)


if __name__=='__main__':
    try:
        main()
    except Exception as e:
        sys.exit("STOP "+type(e).__name__+" "+str(getattr(getattr(e,'response',None),'status_code',0)))
