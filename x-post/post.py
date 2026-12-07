"""@PostMineClan の募集ポストを X API で投稿するスクリプト。

GitHub Actions (.github/workflows/x-post.yml) から毎週呼ばれる。

モード:
  dry-run     どの文面を使うかを表示するだけ。X には何も送らない(無料)
  check-auth  キーが正しいかを GET /2/users/me で確かめる(投稿はしない)
  post        ポスター画像をアップロードして、文面と一緒に投稿する

環境変数:
  START_DATE   最初に投稿する日 (JST, YYYY-MM-DD)。これより前の日は何もしない
  FIRST_INDEX  START_DATE に使う文面の番号 (1 始まり。posts/01.txt が 1)
  INTERVAL_WEEKS 何週に 1 回投稿するか (2 なら隔週)。ワークフロー自体は毎週動く
  X_API_KEY / X_API_SECRET / X_ACCESS_TOKEN / X_ACCESS_TOKEN_SECRET
               X Developer Console で作った OAuth 1.0a のキー(check-auth / post で必要)
  POST_NOW     "true" なら開始日・お休みの週を無視して今すぐ投稿する (手動テスト用)
  TEXT_NUMBER  使う文面の番号を指定する (省略すると順番どおり)
  X_POST_TODAY テスト用。今日の日付 (YYYY-MM-DD) を上書きする
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
POSTS_DIR = HERE / "posts"
POSTER = HERE / "poster.webp"
JST = dt.timezone(dt.timedelta(hours=9))

API = "https://api.x.com/2"
MAX_WEIGHT = 280
MAX_IMAGE_BYTES = 5 * 1024 * 1024
TIMEOUT = 60

# URL を含むポストは 1 件 $0.20 になる(普通は $0.015)。うっかり入れないように止める。
URL_LIKE = re.compile(r"https?://|www\.|\b[a-z0-9][a-z0-9-]*\.[a-z]{2,}\b", re.IGNORECASE)


def weighted_length(text: str) -> int:
    """X の文字数の数え方(twitter-text v3)。日本語などは 1 文字 2、英数字などは 1。"""
    ranges = ((0, 4351), (8192, 8205), (8208, 8223), (8242, 8247))
    total = 0
    for ch in unicodedata.normalize("NFC", text):
        cp = ord(ch)
        total += 1 if any(a <= cp <= b for a, b in ranges) else 2
    return total


def load_posts() -> list[tuple[str, str]]:
    files = sorted(POSTS_DIR.glob("*.txt"))
    posts = [(f.name, f.read_text(encoding="utf-8").strip()) for f in files]
    posts = [(name, text) for name, text in posts if text]
    if not posts:
        sys.exit(f"文面がありません: {POSTS_DIR}")
    return posts


def validate(posts: list[tuple[str, str]]) -> None:
    errors = []
    for name, text in posts:
        w = weighted_length(text)
        if w > MAX_WEIGHT:
            errors.append(f"{name}: 長すぎます ({w}/{MAX_WEIGHT})")
        m = URL_LIKE.search(text)
        if m:
            errors.append(f"{name}: URL のような文字列があります「{m.group(0)}」(URL 入りは 1 件 $0.20 になるため止めています)")
    if not POSTER.is_file():
        errors.append(f"ポスター画像がありません: {POSTER}")
    elif POSTER.stat().st_size > MAX_IMAGE_BYTES:
        errors.append(f"ポスター画像が 5MB を超えています: {POSTER.stat().st_size} bytes")
    if errors:
        sys.exit("\n".join(errors))


def today_jst() -> dt.date:
    override = os.environ.get("X_POST_TODAY")
    if override:
        return dt.date.fromisoformat(override)
    return dt.datetime.now(JST).date()


def pick(
    posts: list[tuple[str, str]], today: dt.date, *, now: bool = False, number: int | None = None
) -> tuple[int, str, str] | str:
    """START_DATE からの週数で、投稿する週かどうかと文面を決める。

    投稿する週なら (番号, ファイル名, 文面)、しない週ならその理由を返す。
    状態をどこにも保存しないので、何度実行しても同じ日なら同じ結果になる。
    now=True なら日付の条件を無視して今すぐ投稿する(手動テスト用)。
    number を渡すとその番号の文面を使う。
    """
    start = dt.date.fromisoformat(os.environ.get("START_DATE", "2027-03-06"))
    first = int(os.environ.get("FIRST_INDEX", "1"))
    interval = int(os.environ.get("INTERVAL_WEEKS", "2"))
    if not 1 <= first <= len(posts):
        sys.exit(f"FIRST_INDEX は 1〜{len(posts)} にしてください (今は {first})")
    if interval < 1:
        sys.exit(f"INTERVAL_WEEKS は 1 以上にしてください (今は {interval})")
    if number is not None and not 1 <= number <= len(posts):
        sys.exit(f"文面の番号は 1〜{len(posts)} にしてください (今は {number})")

    weeks = (today - start).days // 7 if today >= start else 0
    if not now:
        if today < start:
            return f"{today} は START_DATE ({start}) より前なので、何もしません。最初の投稿は {start} です。"
        if weeks % interval:
            nxt = start + dt.timedelta(weeks=(weeks // interval + 1) * interval)
            return f"{today} は {interval} 週に 1 回のお休みの週です。次の投稿は {nxt} の週です。"
    i = number - 1 if number is not None else (first - 1 + weeks // interval) % len(posts)
    name, text = posts[i]
    return i, name, text


def oauth():
    from requests_oauthlib import OAuth1

    keys = ["X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET"]
    missing = [k for k in keys if not os.environ.get(k)]
    if missing:
        sys.exit("GitHub の Secrets が足りません: " + ", ".join(missing))
    return OAuth1(*(os.environ[k] for k in keys))


def fail(what: str, resp) -> None:
    sys.exit(f"{what} に失敗しました: HTTP {resp.status_code}\n{resp.text}")


def check_auth() -> None:
    import requests

    resp = requests.get(f"{API}/users/me", auth=oauth(), timeout=TIMEOUT)
    if resp.status_code != 200:
        fail("認証の確認", resp)
    user = resp.json().get("data", {})
    print(f"認証OK: @{user.get('username')} (id {user.get('id')})")
    print("このアカウントで投稿されます。違うアカウントならキーを作り直してください。")


def upload_poster(session, auth) -> str:
    # 一度に送るシンプルなアップロード。リトライはしない(二重投稿・二重課金を避けるため)
    with POSTER.open("rb") as f:
        resp = session.post(
            f"{API}/media/upload",
            auth=auth,
            files={"media": (POSTER.name, f, "image/webp")},
            data={"media_category": "tweet_image"},
            timeout=TIMEOUT,
        )
    if resp.status_code not in (200, 201):
        fail("画像のアップロード", resp)
    media_id = (resp.json().get("data") or {}).get("id")
    if not media_id:
        fail("画像のアップロード (id が返ってこない)", resp)
    return str(media_id)


def create_post(session, auth, text: str, media_id: str) -> str:
    resp = session.post(
        f"{API}/tweets",
        auth=auth,
        json={"text": text, "media": {"media_ids": [media_id]}},
        timeout=TIMEOUT,
    )
    if resp.status_code not in (200, 201):
        fail("投稿", resp)
    post_id = (resp.json().get("data") or {}).get("id")
    if not post_id:
        fail("投稿 (id が返ってこない)", resp)
    return str(post_id)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=["dry-run", "check-auth", "post"], default=os.environ.get("MODE") or "dry-run")
    parser.add_argument(
        "--now",
        action="store_true",
        default=os.environ.get("POST_NOW") == "true",
        help="開始日・お休みの週を無視して今すぐ (手動テスト用)",
    )
    text_env = os.environ.get("TEXT_NUMBER", "")
    parser.add_argument(
        "--text",
        type=int,
        default=int(text_env) if text_env.isdigit() else None,
        help="使う文面の番号 (1 始まり)。省略すると順番どおり",
    )
    args = parser.parse_args()

    posts = load_posts()
    validate(posts)

    if args.mode == "check-auth":
        check_auth()
        return

    today = today_jst()
    chosen = pick(posts, today, now=args.now, number=args.text)
    if isinstance(chosen, str):
        print(chosen)
        return
    i, name, text = chosen
    print(f"今日 (JST): {today}")
    print(f"使う文面: {name} ({i + 1}/{len(posts)}, {weighted_length(text)}/{MAX_WEIGHT})")
    print(f"画像: {POSTER.name} ({POSTER.stat().st_size} bytes)")
    print("-" * 40)
    print(text)
    print("-" * 40)

    if args.mode == "dry-run":
        print("dry-run なので投稿していません。")
        return

    import requests

    auth = oauth()
    with requests.Session() as session:
        media_id = upload_poster(session, auth)
        print(f"画像をアップロードしました: media id {media_id}")
        post_id = create_post(session, auth, text, media_id)
    print(f"投稿しました: https://x.com/i/web/status/{post_id}")


if __name__ == "__main__":
    main()
