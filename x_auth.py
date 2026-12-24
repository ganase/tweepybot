"""Account-bound X authentication; no posting or queue processing."""
import base64
import os
DETADON_ACCOUNT = "DATA_Noodler"

REQUIRED = {'tweet.write','tweet.read','users.read','offline.access'}

def check(response):
    if response.status_code not in (200,201):
        raise RuntimeError('HTTP '+str(response.status_code))
    return response.json()


def identity(state,http):
    from lifeloop_bot import ACCOUNT
    from cryptography.fernet import Fernet
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from cryptography.hazmat.primitives import hashes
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


def oauth1_credentials():
    from requests_oauthlib import OAuth1
    names = ('CONSUMER_KEY','CONSUMER_SECRET','ACCESS_TOKEN','ACCESS_SECRET')
    return OAuth1(*(os.environ.pop(k).strip() for k in names))


def verify_detadon(http, options):
    me = http.get('https://api.x.com/2/users/me', **options)
    me.raise_for_status()
    if me.json()['data']['username'].casefold() != DETADON_ACCOUNT.casefold():
        raise PermissionError('account')
