# X 募集ポストの自動投稿

@PostMineClan に、募集ポスター付きのメンバー募集ポストを **2 週に 1 回、土曜 21 時ごろ（JST）** に自動で投稿します。
GitHub Actions（[`.github/workflows/x-post.yml`](../.github/workflows/x-post.yml)）が X API を使って投稿します。

- 最初の投稿は **2027-03-06（土）**。2 月までは X 本体の予約投稿が入っているので、それより前は何もしません。
- 文面は `posts/01.txt` 〜 `06.txt` を順番に使います（6 回で 1 周、約 3 か月）。
- 画像は毎回 `poster.webp` を付けます。
- 費用は 1 回約 $0.03（投稿 $0.015 ＋ 画像アップロード分）。2 週に 1 回なら年 $0.7 くらいです。

## 変えたいとき

| 変えたいもの | 場所 |
| --- | --- |
| 文面 | `posts/*.txt` を編集・追加・削除（ファイル名の順に使われる） |
| ポスター画像 | `poster.webp` を差し替え（WebP、5MB まで） |
| 曜日・時刻 | ワークフローの `cron`（UTC で書く。JST − 9 時間） |
| 開始日・最初の文面・間隔 | ワークフローの `START_DATE` / `FIRST_INDEX` / `INTERVAL_WEEKS` |

文面のルールはスクリプトがチェックし、違反があれば投稿しないで止まります。

- X の数え方で 280 以内にする（日本語は 1 文字 2、英数字は 1）
- URL を入れない（URL 入りは 1 件 $0.20 と約 13 倍になるため）

ローカルで確認するとき（X には何も送りません）:

```sh
X_POST_TODAY=2027-03-06 python x-post/post.py --mode dry-run
python x-post/post.py --mode dry-run --now --text 3   # 今すぐ 3 番を使う場合の表示
```

## 最初の設定（1 回だけ）

### 1. X Developer Console（@PostMineClan でログインして行う）

1. [developer.x.com](https://developer.x.com) に **@PostMineClan のアカウントで** ログインし、開発者登録をする。個人アカウントで作ると、個人アカウントから投稿されてしまいます。
2. アプリを作る。
3. アプリの **User authentication settings** で、App permissions を **Read and write** にする。
   - Type of App: Automated App or Bot
   - Callback URI / Website URL: `https://pmchp.pages.dev/`
4. **Keys and tokens** で次の 4 つを作り、控えておく。**必ず 3. の後に作ること。** 先に作ったトークンは読み取り専用のままで、投稿すると 403 エラーになります。
   - API Key / API Key Secret
   - Access Token / Access Token Secret（「Read and Write」と表示されていれば OK）
5. **Billing** でカードを登録し、クレジットを買う（$5 あれば数年もちます）。使いすぎ防止のため、自動チャージは切るか上限を低くしておく。

### 2. GitHub（リポジトリの管理者権限が必要）

1. リポジトリの **Settings → Environments → New environment** で `x-post` を作る。
2. **Deployment branches and tags** を「Selected branches and tags」にして、`main` だけを追加する。
   メンバーがブランチからキーを使えないようにするためです。
3. 同じ画面の **Environment secrets** に 4 つ追加する。

   | 名前 | 中身 |
   | --- | --- |
   | `X_API_KEY` | API Key |
   | `X_API_SECRET` | API Key Secret |
   | `X_ACCESS_TOKEN` | Access Token |
   | `X_ACCESS_TOKEN_SECRET` | Access Token Secret |

### 3. 動作確認

**Actions → X 募集ポスト → Run workflow** で mode を選んで実行します。

- `dry-run`: 今日ならどの文面を使うかを表示するだけです。無料です。
- `check-auth`: キーが正しいかと、どのアカウントで投稿されるかを確認します。投稿はしません。
- `post`: 開始日やお休みの週に関係なく、**今すぐ本当に投稿します**（約 $0.03）。書き込み権限や画像アップロードまで含めて動くかは、これを 1 回やって初めて確認できます。
  - 2 月までの予約投稿と文面がかぶると、X に重複と判定されて弾かれることがあります。そのときは `text` で、最近使っていない番号を選んでください。

## 注意

- **スケジュール実行の対象:** 自動で動くのは `main` ブランチにあるワークフローだけです。
- **60 日ルール:** 公開リポジトリは、60 日間コミットなどの動きがないと、GitHub がスケジュール実行を自動で止めます。止まる前にメールが来るので、Actions 画面の「Enable workflow」を押せば再開します。サイトを更新していれば止まりません。
- **失敗したとき:** 投稿に失敗した回は、Actions のログに X API のエラー内容が出ます。二重投稿を避けるため、自動でのリトライはしません。
- **重複扱い:** 同じ文面は 12 週ごとに回ってきます。X に重複と判定されて弾かれたら、その文面を 1 行変えてください。
