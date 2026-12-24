"""Isolated weekly publisher. Default invocation only previews."""
import datetime as dt
import os, re, sys, json
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")
PREFIX = "https://usergroups.tableau.com/events/details/"
ACCOUNT = "DATA_Noodler"


def feed():
    from selenium import webdriver
    from selenium.webdriver.support.ui import WebDriverWait
    opts = webdriver.ChromeOptions()
    opts.add_argument("--headless")
    opts.page_load_strategy = "eager"
    with webdriver.Chrome(options=opts) as driver:
        driver.set_page_load_timeout(35)
        driver.get("https://usergroups.tableau.com/events/#/list")
        urls = WebDriverWait(driver, 40).until(lambda b: b.execute_script("""
          return Array.from(new Set(Array.from(document.querySelectorAll("a[href*='/events/details/']"),
            a=>a.href.split('?')[0].split('#')[0])));
        """))
        for url in urls[:8]:
            if not url.startswith(PREFIX):
                continue
            driver.get(url)
            if driver.current_url.rstrip("/") != url.rstrip("/"):
                continue
            scripts = driver.execute_script("""
              return Array.from(document.querySelectorAll('script[type="application/ld+json"]'),s=>s.textContent)
            """)
            for script in scripts:
                try:
                    obj = json.loads(script)
                except ValueError:
                    continue
                for event in obj if isinstance(obj,list) else [obj]:
                    if isinstance(event,dict) and event.get("startDate") and event.get("name"):
                        yield url,event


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
        if not start.tzinfo or not now + dt.timedelta(hours=2) < start < now + dt.timedelta(days=15):
            continue
        title = ' '.join(e['name'].split())
        if not title or re.search(r'[@＠]|https?:|www\.|\w+\.\w+|cancelled|canceled|中止',title,re.I):
            continue
        choices.append((start.astimezone(JST),url,title))
    return min(choices,default=None)


# One paid attempt per Monday, $0.21 per slot at launch prices.
LIMIT = 22
FIRST = dt.date(2026,12,28)


LAUNCH = dt.datetime(2026,12,25,8,28,tzinfo=JST)

def wait_launch(lead=0):
    import time
    delay=LAUNCH.timestamp()-lead-time.time()
    if delay>600:
        raise PermissionError
    if delay>0:
        time.sleep(delay)
    if not LAUNCH.timestamp()-lead <= time.time() < LAUNCH.timestamp()+59:
        raise RuntimeError("Expired launch window")


def publish(sheet, item, now, auth, once=False):
    import requests
    week = now.strftime('%G-W%V')
    if not item or (not once and now.weekday()!=0):
        return
    if once and now!=LAUNCH:
        raise PermissionError
    if not once and not FIRST <= now.date() < FIRST+dt.timedelta(weeks=LIMIT):
        print("Outside approved campaign")
        return
    start,url,title = item
    text = f"Tableauのイベントを紹介するドン！\n{start:%m/%d %H:%M}（日本時間）\n{title[:80]}\n{url}"
    def check():
        rows = sheet.get_all_values()
        if not rows or rows[0]!=HEADER:
            raise ValueError('Invalid journal')
        if len(rows)-1>=LIMIT:
            raise RuntimeError('Budget limit')
        if any(len(r)!=4 or not re.fullmatch(r'https://x[.]com/DATA_Noodler/status/[0-9]+',r[3]) or r[0]==week or r[1].rstrip('/')==url.rstrip('/') for r in rows[1:]):
            raise RuntimeError('Review journal')
        return len(rows)+1
    n=check()
    if once:
        if n!=2:
            raise PermissionError
        print("First event selected, waiting for launch",flush=True)
        wait_launch(18)
    record=[week,url,text,'SENDING']
    sheet.append_row(record,value_input_option='RAW')
    if sheet.row_values(n)!=record:
        raise RuntimeError('Reservation changed')
    options = dict(auth=auth,timeout=20,allow_redirects=False)
    me=requests.get('https://api.x.com/2/users/me',**options)
    me.raise_for_status()
    if me.json()['data']['username'].casefold()!=ACCOUNT.casefold():
        raise PermissionError
    if sheet.row_values(n)!=record:
        raise RuntimeError('Reservation changed')
    if once:
        print("Confirmed DATA_Noodler",flush=True)
        wait_launch()
        if sheet.row_values(n)!=record:
            raise RuntimeError("Changed")
        wait_launch()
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
    once = sys.argv[1:]==['--launch-20261225']
    if once and (os.getenv('LAUNCH_BASE')!='825f713567e4cc276980fcec36cc07249d6a8f00' or
                 not LAUNCH-dt.timedelta(minutes=10)<=dt.datetime.now(JST)<LAUNCH+dt.timedelta(seconds=59)):
        raise PermissionError
    live = once or sys.argv[1:]==['--publish']
    if live and (os.getenv('GITHUB_REPOSITORY')!='ganase/tweepybot' or os.getenv('GITHUB_EVENT_NAME')!=('push' if once else 'schedule') or os.getenv('GITHUB_REF')!='refs/heads/main' or os.getenv('GITHUB_RUN_ATTEMPT')!='1'):
        raise PermissionError
    creds=json.loads(os.environ.pop('SERVICE_ACCOUNT_JSON'))
    key=re.match(r'https://docs.google.com/spreadsheets/d/([\w-]+)',os.environ.pop('SPREADSHEET_URL'))[1]
    if creds['token_uri']!='https://oauth2.googleapis.com/token':
        raise ValueError
    auth=None
    if live:
        from requests_oauthlib import OAuth1
        auth=OAuth1(*(os.environ.pop(k).strip() for k in ('CONSUMER_KEY','CONSUMER_SECRET','ACCESS_TOKEN','ACCESS_SECRET')))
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
    events=list(feed())
    now=LAUNCH if once else dt.datetime.now(JST)
    item=select(events,seen,now)
    print("Event records",len(events),"candidate",bool(item))
    if not events:
        raise ValueError("Missing metadata")
    if live and item:
        if journal is None:
            journal=book.add_worksheet(title=TAB,rows=200,cols=4)
            journal.append_row(HEADER)
        publish(journal,item,now,auth,once=once)


if __name__=='__main__':
    try:
        main()
    except Exception as e:
        sys.exit("STOP "+type(e).__name__+" "+str(getattr(getattr(e,'response',None),'status_code',0)))
