## 閉店・在庫一掃セール速報サイト（MVP）

スクレイピング（週1）と投稿（管理者/一般ユーザー）でセール情報を集約し、一覧・検索・都道府県絞り込みで閲覧できるサイトです。

## ローカル起動（開発）

### 1) バックエンド依存をインストール

```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt
python -m playwright install chromium
```

### 2) 環境変数（例）

ローカルはSQLiteで動きます（`DATABASE_URL`未設定でOK）。

```bash
set DATABASE_URL=sqlite:///./dev.db
set SESSION_SECRET=change-me
set ADMIN_PASSWORD=change-me
set APP_BASE_URL=http://127.0.0.1:8000
```

（任意）メール送信（magic link）を実メールで送りたい場合:

```bash
set SMTP_HOST=smtp.example.com
set SMTP_PORT=587
set SMTP_USER=...
set SMTP_PASSWORD=...
set SMTP_FROM=no-reply@example.com
```

（任意）Turnstile CAPTCHA:

```bash
set TURNSTILE_SECRET=...
set TURNSTILE_SITEKEY=...
```

### 3) 起動

```bash
uvicorn app.main:app --reload
```

- 公開: `http://127.0.0.1:8000/`
- 管理: `http://127.0.0.1:8000/admin/`（`ADMIN_PASSWORD`）

## 週次スクレイピング

実行エントリ:

```bash
cd backend
python -m app.jobs.scrape_weekly
```

### GitHub Actionsで週1実行

- ワークフロー: [`.github/workflows/scrape-weekly.yml`](.github/workflows/scrape-weekly.yml)
- Secrets:
  - `DATABASE_URL`: Neon/Supabase等のPostgres接続文字列

### Sourceの登録

管理画面 `http://127.0.0.1:8000/admin/` から `Source` を登録してください。

- `rakuten` / `yahoo`: 検索結果URLや一覧URL
- `store_site`: 公式サイトの「お知らせ」等のURL
- `sns`: MVPでは単純なリンク抽出（取得できない場合は手動投稿推奨）

## 注意

- 対象サイトやSNSは規約/ブロック/DOM変更の影響を受けます。MVPは「低頻度・失敗隔離・フォールバック（手動投稿）」前提です。

