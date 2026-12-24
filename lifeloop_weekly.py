"""Standalone LIFELOOP workflow. Never load the multi-client configuration."""
import datetime as dt, hashlib, json, os, re, sys
from zoneinfo import ZoneInfo
import bot_policy as policy
from x_auth import REQUIRED, check, identity
from lifeloop_bot import ACCOUNT, STORE

HEAD = ['完了','コメントjp','URL','テーマ']
JOURNAL = ['week','digest','state']
BOOK = 'f04a6f4e899d7c1254060a601edac6150c70427f19aee3cb9f9a9659fa4e5aa3'
SLOT = 'LIFELOOP_運用'


def queue(rows):
    if not rows or rows[0][:4]!=HEAD:
        raise ValueError('header')
    ready=[]
    known=set()
    drafts=0
    for i,r in enumerate(rows[1:],2):
        if not r or not r[0]:
            continue
        if r[0]=='SENDING':
            raise RuntimeError('unresolved')
        if r[0] not in ('下書き','0','1'):
            raise ValueError('unknown state')
        body=r[1].strip()
        if not 1<=len(body)<=125 or r[2]!=STORE or re.search(r'[@＠]|https?:|www[.]|[a-zA-Z0-9][.][a-zA-Z]',body,re.I):
            raise ValueError('copy')
        digest=hashlib.sha256(''.join(body.split()).encode()).hexdigest()
        if digest in known:
            raise RuntimeError('duplicate')
        known.add(digest)
        if r[0]=='0':
            ready.append((i,body+' '+STORE,digest))
        drafts+=r[0]=='下書き'
    print('validated drafts',drafts,'ready',len(ready))
    return ready[0] if ready else None


def allowed(rows,week,digest):
    if not rows or rows[0]!=JOURNAL:
        raise ValueError('journal')
    for r in rows[1:]:
        if len(r)!=3 or not re.fullmatch(r'https://x[.]com/knockknock_at/status/[0-9]+',r[2]):
            raise RuntimeError('review receipt')
        if week==r[0] or digest==r[1]:
            return False
    return policy.affordable('lifeloop', len(rows)-1)


def send(sheet,state,http,week,item):
    n,text,digest=item
    records=state.get('A1:C',pad_values=True)
    if not allowed(records,week,digest):
        print('week, duplicate or budget stop')
        return
    row=len(records)+1
    claim=[week,digest,'SENDING']
    state.update(range_name=f'A{row}:C{row}',values=[claim],raw=True)
    if state.row_values(row)!=claim:
        raise RuntimeError('claim')
    headers=identity(state,http)
    if queue(sheet.get_all_values(range_name='A1:D'))!=item:
        raise RuntimeError('changed')
    sheet.update_cell(n,1,'SENDING')
    expected=['SENDING',text.removesuffix(' '+STORE),STORE]
    if sheet.row_values(n)[:3]!=expected or state.row_values(row)!=claim:
        raise RuntimeError('conflict')
    result=check(http.post('https://api.x.com/2/tweets',headers=headers,json={'text':text},
                           timeout=25,allow_redirects=False))
    post=str(result['data']['id'])
    if not re.fullmatch('[0-9]+',post):
        raise ValueError('receipt')
    url='https://x.com/'+ACCOUNT+'/status/'+post
    print(url,flush=True)
    if state.row_values(row)!=claim or sheet.row_values(n)[:3]!=expected:
        raise RuntimeError('review')
    state.update_cell(row,3,url)
    sheet.update_cell(n,1,1)


def main():
    import gspread,requests
    live=sys.argv[1:]==['--publish']
    verify=sys.argv[1:]==['--verify']
    if verify and (os.getenv('GITHUB_EVENT_NAME')!='workflow_dispatch' or os.getenv('GITHUB_RUN_ATTEMPT')!='1'
                   or os.getenv('GITHUB_REF')!='refs/heads/main'):
        raise PermissionError
    today=dt.datetime.now(ZoneInfo('Asia/Tokyo')).date()
    if live:
        policy.require_live('lifeloop', today)
    key=re.match(r'https://docs.google.com/spreadsheets/d/([\w-]+)',os.environ['LIFELOOP_SHEET_URL'])[1]
    credentials=json.loads(os.environ['SERVICE_ACCOUNT_JSON'])
    if hashlib.sha256(key.encode()).hexdigest()!=BOOK or credentials['token_uri']!='https://oauth2.googleapis.com/token':
        raise PermissionError
    book=gspread.service_account_from_dict(credentials,scopes=[
        'https://www.googleapis.com/auth/spreadsheets'+('' if live or verify else '.readonly')]).open_by_key(key)
    sheet=book.worksheet('LIFELOOP')
    if sheet.id!=1659542619:
        raise PermissionError
    item=queue(sheet.get_all_values(range_name='A1:D'))
    if not verify and (not live or not item):
        return
    state=next((t for t in book.worksheets() if t.title==SLOT),None)
    if state is None or state.id!=12222608:
        raise RuntimeError('initialize journal before launch')
    if verify:
        if state.get('A1:C',pad_values=True)!=[JOURNAL] or item or state.acell('E1').value:
            raise PermissionError
        identity(state,requests)
        return
    send(sheet,state,requests,today.strftime('%G-W%V'),item)


if __name__=='__main__':
    try:
        main()
    except Exception as e:
        sys.exit('LIFELOOP stopped: '+type(e).__name__)
