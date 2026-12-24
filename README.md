# tweepybot 運用ガイド

本番は独立した2本の週次ワークフローです。旧マルチクライアント方式の追加手順は廃止しました。

| 対象 | 実行時刻（日本時間） | 入力 | 投稿履歴 |
|---|---|---|---|
| [デタドン](.github/workflows/detadon-weekly.yml) @DATA_Noodler | 月曜 08:30 | [Tableau取得](tableau_source.py)・既存URL | デタドン週次 |
| [LIFELOOP](.github/workflows/lifeloop-weekly.yml) @knockknock_at | 水曜 08:30 | LIFELOOP の完了列が 0 の原稿 | LIFELOOP_運用 A:C |

## 停止と再開

[設定ファイル](bot_settings.toml) の各Botの enabled を false にすると送信を停止します。再開には true と下表の条件が必要です。緊急停止には GitHub Actions の該当ワークフローを無効化してください。すでに実行中の処理がある場合は実行状況と投稿履歴を確認してください。

| Actions の Variables | 有効 | 停止 |
|---|---|---|
| LIFELOOP_ENABLED | yes | 未設定・no・その他 |
| DETADON_ENABLED | yes または移行前の未設定 | no・その他 |
| DETADON_PAUSED（旧設定） | 未設定・no の場合のみ実行を許可 | yes、その他の値は常に停止 |

デタドンを変数で停止する場合は no を保存してください。変数の削除は既存運用を維持するため有効扱いです。
手動実行はプレビュー専用です。停止中もプレビューで情報を取得する場合があります。X投稿は main の定期実行の初回だけです。

## 変更する場所

- 曜日と時刻は各ワークフローの cron だけを編集します。UTCの週1回、単一引用符、数値の分・時・曜日（日曜0〜土曜6）を使用します。bot_policy.py が日本時間の曜日に変換し、翌日まで遅れた実行を拒否します。
- デタドンは 2026-12-28 から 2027-05-24 まで。最終日の14日前から定期実行時に Actions の警告と実行サマリーを表示します。メール通知や自動延長はありません。
- detadon.source.enabled=false はWeb取得を停止します。代替原稿は自動送信しません。max_pages は詳細ページ上限、min_hours と max_days は開催までの時間の下限・上限（境界を除外）です。現在は Tableau のみ対応します。
- 取得だけの確認は Python 3.12、Chrome、selenium==4.34.2 の環境で次を実行します。Google と X の認証は不要です。公開サイトへのアクセスが発生します。

```sh
python -c 'import detadon; print(len(detadon.collect()))'
```

## 予算・障害時の運用

各Bot独立。単位は 0.001 米ドル。初回照合の確保額10、1枠につき本人照合10＋リンク投稿200、22枠で計4630（4.63ドル）の見積もり。予算5000または22枠の早い方で止まります。枠は投稿前に履歴へ予約し、失敗時も消費します。履歴を削除・初期化しないでください。

[公式料金](https://docs.x.com/x-api/getting-started/pricing)を確認し、変更時は pricing を手動更新します。historical_floor は過去の最高単価合計以上を維持します。履歴は現在と過去の高い方で評価します。Xの残高照会、他の利用分や税の計算、自動チャージは行いません。

成功時は投稿URLを確認します。SENDING が残った場合は再送を停止し、該当アカウントの投稿と Actions の記録を照合します。URLが確認できるまで手動再送・フラグのリセットをしないでください。

## 開発・検証

Python 3.12 と cryptography を使用します。以下は外部送信を伴わない確認です。ローカルの有効表示はその環境変数に基づき、GitHubの実設定を照会しません。

```sh
python bot_policy.py
python -m unittest test_bot_policy test_weekly test_lifeloop test_mac_link test_weekly_life
```

[共通判定](bot_policy.py) と [認証処理](x_auth.py) を分離しています。デタドンはOAuth 1.0a、LIFELOOPはOAuth 2.0です。認証情報を設定ファイルやログに保存しないでください。Googleのサービスアカウントは共用、投稿先とシートは別です。新しいBotはまだ設定だけで追加できません。

旧 bot.yml は実行無効です。tweepybot.py、plugin_loader.py、plugins/cl0001.py は旧方式の参照用です。直接実行や import をしないでください。現行の lifeloop_bot.py は定数の参照に必要です。

## 投稿から独立したWeb取得プレビュー

[sources.toml](sources.toml) の各セクションが取得先の台帳です。初期状態ではすべて停止しています。既存のTableau専用取得と週次ワークフローには影響しません。Python 3.12の環境で次の例を実行できます。

```sh
python -m pip install -r requirements-preview.txt
python web_sources.py events --fixture examples/events.json
python -m unittest test_web_sources
```

サンプルは架空のデータです。--fixture は指定したローカルファイルだけを使います。ネットワークへの接続はありません。

実サイトでは取得が許可された公開HTTPS URLを使います。台帳の該当セクションを複製し、新しい名前・URL・項目を設定して enabled = true にします。例えば news を設定した場合は次を実行します。

```sh
python web_sources.py news
```

| kind | 設定 | 対応内容 |
|---|---|---|
| rss | url | RSS item、Atom entry |
| json | items、title、link、任意のdate | ドット区切りの階層。ルート配列ではitemsを省略 |
| html | link_class、任意のencoding | 指定クラスのa要素から見出し、href、任意のdata-dateを取得 |

1件1行のJSONで source、title、url、date を返します。date は原文で、イベント開始日時とは限りません。空の見出し、他ホストのリンク、重複URLは除外します。limit は1〜100。リダイレクト、ログイン、JavaScript描画、ページ送り、2MiBを超えるWeb応答には未対応です。

このコマンドにGoogleやXの権限は不要です。信頼できる管理者が設定し、認証情報は書かないでください。標準出力に外部の内容が含まれます。自動投稿や実行コマンドとして使用しないでください。候補0件は設定・取得先を点検できるよう異常終了します。
