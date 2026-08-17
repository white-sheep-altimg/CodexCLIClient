# Codex CLI Client

ログイン済みの Codex CLI を操作する Python CLI ツール。
`codex exec` コマンドを使用して非対話的にプロンプトを実行します。
APIキーは使用せず、既存の CLI セッションを共有します。

## 要件

- Python 3.12+
- `codex` CLI がインストールされ、ログイン済み
- **外部ターミナルから実行**（サンドボックス環境内ではソケットアクセスがブロックされます）

## インストール

```bash
# codex_client.py を直接使用（インストール不要）
python tools/codex_client.py --help
```

## 使い方

### Codex

普通に起動しておいてください。OpenAIでもローカルLLMでも，どちらでも大丈夫です。また，CLIでもCodex.app/ChatGPT.appでもどちらでも大丈夫です。

```bash
codex
```

### Codex app-server

ターミナルでの起動ではなく app-server でも動作します。

```bash
codex app-server daemon start/stop
```

ローカルLLMで使うときは以下の方が良い（と思う）。いつもの起動方法にオプションを追加するだけで app-server になるはず。ただしターミナルは占有しますので，普通に起動した方が良いとは思います。
```bash
codex app-server --listen unix://
```


### シングルプロンプト

```bash
python tools/codex_client.py --prompt "main.py のコードを説明して"
```

### 対話モード（REPL）

```bash
python tools/codex_client.py
```

プロンプトを入力してエンターで送信。以下のコマンドが利用可能:

| コマンド | 説明 |
|---------|------|
| `/threads` | 最近のスレッドを一覧表示 |
| `/quit` | 終了 |

### ファイル操作（ローカル実行）

```bash
# ファイル読み込み
python tools/codex_client.py --read-file src/main.py

# ファイル書き込み
python tools/codex_client.py --write-file output.txt --content "Hello, World!"

# ディレクトリ一覧
python tools/codex_client.py --list-dir src/

# シェルコマンド実行
python tools/codex_client.py --exec "ls -la src/"
```

### Web 検索（エージェント経由）

```bash
python tools/codex_client.py --web-search "Python 3.14 new features"
```

### スレッド操作

```bash
# スレッド一覧
python tools/codex_client.py --list-threads

# スレッド再開
python tools/codex_client.py --resume-thread <thread-id>

# スレッド削除
python tools/codex_client.py --delete-thread <thread-id>
```

### 作業ディレクトリ指定

```bash
python tools/codex_client.py --cwd /path/to/project --prompt "テストを書いて"
```

### モデル指定

```bash
python tools/codex_client.py --model o3 --prompt "複雑なアルゴリズムを説明して"
```

### サンドボックスモード

```bash
# 読み取り専用
python tools/codex_client.py --sandbox read-only --prompt "このコードをレビューして"

# 書き込み許可（デフォルト）
python tools/codex_client.py --sandbox workspace-write --prompt "ファイルを作成して"

# フルアクセス
python tools/codex_client.py --sandbox danger-full-access --prompt "システムを変更して"
```

## 全オプション

```
usage: codex_client.py [-h] [--prompt PROMPT] [--read-file PATH]
                       [--write-file PATH] [--content CONTENT]
                       [--list-dir PATH] [--exec CMD] [--web-search QUERY]
                       [--cwd DIR] [--model MODEL]
                       [--sandbox {read-only,workspace-write,danger-full-access}]
                       [--resume-thread ID] [--list-threads]
                       [--delete-thread ID] [--ephemeral] [--no-ephemeral]
```

| オプション | 説明 |
|-----------|------|
| `--prompt, -p` | プロンプトを送信して終了 |
| `--read-file PATH` | ファイルを読み込み |
| `--write-file PATH` | ファイルを書き込み（`--content` と併用） |
| `--content, -c` | `--write-file` の内容 |
| `--list-dir PATH` | ディレクトリ contents を一覧 |
| `--exec CMD` | シェルコマンドを実行 |
| `--web-search QUERY` | Web 検索（エージェント経由） |
| `--cwd DIR` | 作業ディレクトリ |
| `--model` | モデル指定（例: `o3`, `o4-mini`） |
| `--sandbox` | サンドボックスモード（デフォルト: `workspace-write`） |
| `--resume-thread ID` | 既存スレッドを再開 |
| `--list-threads` | 最近のスレッドを一覧 |
| `--delete-thread ID` | スレッドを削除 |
| `--ephemeral` | セッションを永続化しない（デフォルト） |
| `--no-ephemeral` | セッションをディスクに永続化 |

## 内部動作

```
┌──────────────┐     subprocess          ┌──────────────────┐
│  codex_      │ ──▶ codex exec ────────▶ │  Codex CLI       │
│  client.py   │                          │  (app-server)    │
└──────────────┘                          └──────────────────┘
       │                                         │
       │    ファイル操作・コマンド実行            │  AI 応答
       └─────────────────────────────────────────┘
```

1. `codex exec` サブプロセスを起動
2. プロンプトを送信し、応答を待機
3. ファイル操作・コマンド実行はローカルで実行
4. Web 検索はエージェント経由で実行

## プロトコル

`codex exec` コマンドを使用:

| オプション | 説明 |
|-----------|------|
| `-C DIR` | 作業ディレクトリ |
| `-s MODE` | サンドボックスモード |
| `-m MODEL` | モデル指定 |
| `--ephemeral` | セッションを永続化しない |

## 注意事項

- **外部ターミナルから実行してください** — サンドボックス環境内では `codex` コマンドのソケットアクセスがブロックされます
- `--content` は `--write-file` と併用時必须
- 一度に1つのアクションのみ実行可能（複数指定時はエラー）
- デフォルトではセッションがディスクに永続化されない（`--no-ephemeral` で永続化）
- ファイル操作・コマンド実行はローカルで実行される（エージェント経由ではない）
- Web 検索・プロンプト応答はエージェント経由
- Macでのみ動作確認しています

## サンドボックス環境での制限

この Claude Code のサンドボックス環境では、Unix ドメインソケットへのアクセスがブロックされるため、`codex exec` および `codex app-server proxy` は動作しません。

 workaround:
1. 通常ターミナルを開く
2. スクリプトを外部から実行:
   ```bash
   cd /path/to/project
   python tools/codex_client.py --prompt "hello"
   ```
