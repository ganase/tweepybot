"""One row per run. Never retry an uncertain X write automatically."""


ACCOUNT = "knockknock_at"
STORE = "https://apps.apple.com/jp/app/lifeloop/id6804181311"


def select(sheet):
    rows = sheet.get_all_values()
    if not rows:
        return
    header = rows[0]
    comment = 'コメントjp' if 'コメントjp' in header else 'コメント'
    for key in ('URL', '完了', comment):
        if header.count(key) != 1:
            raise ValueError('Invalid sheet header')
    done = header.index('完了')
    if any(len(row) > done and row[done].strip() == 'SENDING' for row in rows[1:]):
        raise RuntimeError('Check previous submission before retry')
    for number, row in enumerate(rows[1:], 2):
        fields = dict(zip(header, row))
        status = fields.get('完了', '').strip()
        if status != '0':
            continue
        url = fields.get('URL', '').strip()
        body = fields.get(comment, '').strip()
        if not url and not body:
            continue
        if (url != STORE or not body or len(body) > 125):
            raise ValueError('Check LIFELOOP link or copy')
        if not url.startswith(('https://', 'http://')):
            raise ValueError('Invalid URL')
        return number, done + 1, (body + ' ' + url).strip()


def process(sheet, api, *, live=False):
    item = select(sheet)
    if not item:
        print('EMPTY')
        return
    row, col, text = item
    if not live:
        print('DRY RUN', row, 'length', len(text))
        return
    user = api.get_me(user_auth=False).data
    if user.username.casefold() != ACCOUNT:
        raise PermissionError('Wrong X account')
    if select(sheet) != item:
        raise RuntimeError('Queue changed')
    sheet.update_cell(row, col, 'SENDING')
    result = api.create_tweet(text=text, user_auth=False)
    post = str(result.data['id'])
    if not post.isascii() or not post.isdecimal():
        raise RuntimeError('Missing post id')
    print('https://x.com/' + ACCOUNT + '/status/' + post, flush=True)
    sheet.update_cell(row, col, 1)
    return post


def main():
    """Preview only. No X credentials, no X calls, no sheet mutations."""
    import os
    import gspread
    if os.getenv('POST_MODE', 'preview') != 'preview':
        raise RuntimeError('Live CLI disabled')
    client = gspread.service_account(
        filename='credentials.json',
        scopes=['https://www.googleapis.com/auth/spreadsheets.readonly'])
    book = client.open_by_url(os.environ['LIFELOOP_SHEET_URL'])
    process(book.worksheet('LIFELOOP'), None)


if __name__ == '__main__':
    main()

