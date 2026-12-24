"""Standalone LIFELOOP workflow. Never load the multi-client configuration."""
import base64, datetime as dt, hashlib, json, os, re, sys
from zoneinfo import ZoneInfo
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
from lifeloop_bot import ACCOUNT, STORE

HEAD = ['完了','コメントjp','URL','テーマ']
JOURNAL = ['week','digest','state']
REQUIRED = {'tweet.write','tweet.read','users.read','offline.access'}
BOOK = 'f04a6f4e899d7c1254060a601edac6150c70427f19aee3cb9f9a9659fa4e5aa3'
SLOT = 'LIFELOOP_運用'
LIMIT = 22  # reserve $0.21 per attempt, including identity read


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
    return len(rows)-1<LIMIT


def check(response):
    if response.status_code not in (200,201):
        raise RuntimeError('HTTP '+str(response.status_code))
    return response.json()


def identity(state,http):
    client=os.environ['LIFELOOP_CLIENT_ID'].strip()
    secret=os.environ['LIFELOOP_CLIENT_SECRET'].strip()
    key=HKDF(algorithm=hashes.SHA256(),length=32,salt=client.encode(),
             info=b'lifeloop-refresh-v1').derive(secret.encode())
    cipher=Fernet(base64.urlsafe_b64encode(key))
    saved=state.acell('E1').value
    refresh=cipher.decrypt(saved.encode()).decode() if saved else os.environ['LIFELOOP_REFRESH_TOKEN'].strip()
    if not refresh:
        raise ValueError('token')
    data=check(http.post('https://api.x.com/2/oauth2/token',auth=(client,secret),
        data=dict(grant_type='refresh_token',refresh_token=refresh,client_id=client),
        timeout=25,allow_redirects=False))
    rotated=cipher.encrypt(data['refresh_token'].encode()).decode()
    state.update_acell('E1',rotated)
    if state.acell('E1').value!=rotated or not REQUIRED<=set(data['scope'].split()):
        raise PermissionError('token or scopes')
    headers={'Authorization':'Bearer '+data['access_token']}
    user=check(http.get('https://api.x.com/2/users/me',headers=headers,timeout=20,allow_redirects=False))
    if user['data']['username'].casefold()!=ACCOUNT:
        raise PermissionError('account')
    print('verified @'+ACCOUNT)
    return headers


LAUNCH=dt.datetime(2026,12,24,23,15,tzinfo=ZoneInfo('Asia/Tokyo')).timestamp()
FIRST='4cb7b68b95bd797eeb4ca901ca67674ce686a51deb07810a4965fa58f406fa18'


def wait_for_launch(offset=0):
    import time
    delay=LAUNCH-offset-time.time()
    if delay>900:
        raise PermissionError
    if delay>0:
        time.sleep(delay)
    if not LAUNCH-offset<=time.time()<LAUNCH+59:
        raise RuntimeError('outside approved minute')


def send(sheet,state,http,week,item,once=False):
    n,text,digest=item
    records=state.get('A1:C',pad_values=True)
    if once and (records!=[JOURNAL] or n!=2 or digest!=FIRST):
        raise PermissionError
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
    if once:
        print('Identity verified; waiting for 23:15 JST',flush=True)
        wait_for_launch()
    if sheet.row_values(n)[:3]!=expected or state.row_values(row)!=claim:
        raise RuntimeError('conflict')
    if once:
        wait_for_launch()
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
    once=sys.argv[1:]==['--launch-20261224']
    if once:
        if (os.getenv('GITHUB_EVENT_NAME')!='push' or os.getenv('GITHUB_RUN_ATTEMPT')!='1'
            or os.getenv('GITHUB_REF')!='refs/heads/main' or os.getenv('GITHUB_REPOSITORY')!='ganase/tweepybot'
            or os.getenv('LIFELOOP_ENABLED')!='yes' or os.getenv('LAUNCH_BASE')!='e5499330fd810e99096b9ff843307eea8e3aa2e5'):
            raise PermissionError
        print('Waiting for preflight on 2026-12-24 JST',flush=True)
        wait_for_launch(30)
    live=sys.argv[1:]==['--publish']
    verify=sys.argv[1:]==['--verify']
    if verify and (os.getenv('GITHUB_EVENT_NAME')!='workflow_dispatch' or os.getenv('GITHUB_RUN_ATTEMPT')!='1'
                   or os.getenv('GITHUB_REF')!='refs/heads/main'):
        raise PermissionError
    today=dt.datetime.now(ZoneInfo('Asia/Tokyo')).date()
    if live and (os.getenv('GITHUB_EVENT_NAME')!='schedule' or os.getenv('GITHUB_RUN_ATTEMPT')!='1'
                 or os.getenv('GITHUB_REF')!='refs/heads/main' or today.weekday()!=2
                 or os.getenv('LIFELOOP_ENABLED')!='yes'):
        raise PermissionError
    key=re.match(r'https://docs.google.com/spreadsheets/d/([\w-]+)',os.environ['LIFELOOP_SHEET_URL'])[1]
    credentials=json.loads(os.environ['SERVICE_ACCOUNT_JSON'])
    if hashlib.sha256(key.encode()).hexdigest()!=BOOK or credentials['token_uri']!='https://oauth2.googleapis.com/token':
        raise PermissionError
    book=gspread.service_account_from_dict(credentials,scopes=[
        'https://www.googleapis.com/auth/spreadsheets'+('' if live or verify or once else '.readonly')]).open_by_key(key)
    sheet=book.worksheet('LIFELOOP')
    if sheet.id!=1659542619:
        raise PermissionError
    item=queue(sheet.get_all_values(range_name='A1:D'))
    if not once and not verify and (not live or not item):
        return
    state=next((t for t in book.worksheets() if t.title==SLOT),None)
    if state is None or state.id!=12222608:
        raise RuntimeError('initialize journal before launch')
    if verify:
        if state.get('A1:C',pad_values=True)!=[JOURNAL] or item or state.acell('E1').value:
            raise PermissionError
        identity(state,requests)
        return
    send(sheet,state,requests,today.strftime('%G-W%V'),item,once=once)


if __name__=='__main__':
    try:
        main()
    except Exception as e:
        sys.exit('LIFELOOP stopped: '+type(e).__name__)
