"""Mac only. Check first; never publish or contact X."""
import base64
import json
import os
import subprocess
import sys

REPO = "ganase/tweepybot"
NAME = "LIFELOOP_REFRESH_TOKEN"


def read_token():
    raw = subprocess.check_output(
        ["/usr/bin/security", "find-generic-password", "-s",
         "LIFELOOP-X-OAuth2", "-a", "local", "-w"],
        stderr=subprocess.DEVNULL).strip()
    data = json.loads(base64.urlsafe_b64decode(raw + b"==="))
    scopes = set(data["scope"].split())
    if not {"tweet.read", "tweet.write", "users.read", "offline.access"} <= scopes:
        raise ValueError
    token = data["refresh_token"]
    if not isinstance(token, str) or not token or any(c.isspace() for c in token):
        raise ValueError
    return token.encode()


def gh(*args, payload=b""):
    binary = next((p for p in ["/opt/homebrew/bin/gh", "/usr/local/bin/gh"]
                   if os.access(p, os.X_OK)), None)
    if not binary:
        raise FileNotFoundError
    env = {k: os.environ[k] for k in ("HOME", "PATH", "LANG") if k in os.environ}
    env.update(GH_HOST="github.com", GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1")
    return subprocess.check_output([binary, *args], input=payload,
                                   stderr=subprocess.DEVNULL, env=env).strip()


def link():
    token = read_token()
    print("Macの保存項目と権限名を確認。Xでの有効性・アカウントは未照合です。")
    if gh("api", "user", "--jq", ".login") != b"ganase":
        print("GitHubのログイン先が異なります。中止しました。")
        return

    def names():
        return gh("secret", "list", "-R", REPO, "--json", "name",
                  "--jq", ".[].name").decode().splitlines()

    if NAME in names():
        print("登録済みのため上書きしません。")
        return
    print("送信先", REPO, NAME)
    print("このリポジトリのワークフローが更新トークンを使えるようになります。")
    if input("登録する場合のみ LINK と入力。確認だけならEnter：") != "LINK":
        print("送信せず終了しました。")
        return
    gh("secret", "set", NAME, "-R", REPO, payload=token)
    print("登録確認済み" if NAME in names() else "登録結果を確認できません。")


if __name__ == "__main__":
    if sys.platform != "darwin" or not sys.stdin.isatty():
        sys.exit("Macのターミナルで実行してください。")
    try:
        link()
    except FileNotFoundError:
        sys.exit("GitHub CLI (gh) が見つかりません。")
    except (Exception, KeyboardInterrupt) as exc:
        sys.exit("処理停止。キーチェーンまたはghの認証を確認してください。 " + type(exc).__name__)
