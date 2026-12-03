# TFT Copilot

[中文说明](README.zh-CN.md)

[Bàn giao tiếng Việt: tiến độ giả lập S19 và phần còn làm tiếp](README_NEXT_STEPS.vi.md)

An Agent coach for Teamfight Tactics: **comp planning / augment picks / roll-or-save decisions / positioning**, live during a match.

How it works: your current board state is fed to an agent, which combines it with a built-in season data pack + meta-tier knowledge to give concise advice and a persistent "target comp". You can enter the board state two ways:

1. **Manually** — click through the left panel (units / items / augments / status...).
2. **Screenshot recognition** — upload or `Ctrl+V` paste a 1920x1080 in-game screenshot; a local vision service turns it into structured board state and fills it in for you.

## Screenshots

| Recognizing your board | Recognizing the opponent's board | Recognizing an augment pick |
|---|---|---|
| ![my board recognized](docs/screenshots/recognize-my-board.jpg) | ![enemy board recognized](docs/screenshots/recognize-enemy-board.jpg) | ![augments recognized](docs/screenshots/recognize-augments.jpg) |

The three screenshots above are from [`examples/`](examples/) — see "Try it with the example screenshots" below. Note the opponent board has no item icons: that's deliberate, not a bug (see the Design philosophy section and `known_issues.md`).

![agent recommendation](docs/screenshots/chat-recommend.jpg)

The agent's recommendation, with its tool calls (🔍 查询/核验阵容) visible above the target comp board.

---

## What's in this repository

This is the open-source release of the project: the full backend/vision/frontend **framework**, the season data pack, and the trained vision **model weights** (ONNX, distributed separately — see below).

**Not included**: the labeled training images/dataset used to train those models, and the model training code — training requires a private dataset this release doesn't include, so shipping the training scripts without it wouldn't be useful. What you get is the inference pipeline (which only needs `onnxruntime`, no torch), fully able to run recognition on your own screenshots.

**License**: [PolyForm Noncommercial 1.0.0](LICENSE.md) — free for personal/hobby/research use, contact the author for commercial use.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  frontend/  (static HTML/JS/CSS, served by the main backend)  │
│    left panel: enter board state   right panel: chat coach    │
└───────────┬───────────────────────────────┬─────────────────┘
            │ ① screenshot POST /api/recognize │ ② POST /api/chat (with state)
            ▼                                 ▼
┌───────────────────────────┐   ┌───────────────────────────────┐
│ vision service   :8010     │   │ main backend   :8000            │
│ vision/  (onnxruntime)     │   │ backend/ (FastAPI + agent)       │
│ local CV/OCR, screenshot   │   │ season data pack + knowledge     │
│ -> board state, no torch   │   │ SSE-streamed advice + target comp│
└───────────────────────────┘   └───────────────────────────────┘
```

Both are separate FastAPI services with CORS enabled, so they can be deployed independently if you want (e.g. the vision service on a different machine). `run.py` at the repo root starts both for you in one process.

---

## Design philosophy

The core bet behind this project: an agent is great at judgment, language, and adapting advice to your specific situation — and bad at exact arithmetic and recalling precise facts. So instead of just asking it to "be right," the backend gives it a small set of deterministic tools to call for anything that has one correct answer, and double-checks its final output the same way before it ever reaches you.

- **`verify_comp`** (`backend/knowledge.py`'s `analyze_comp`): counts trait breakpoints exactly — active/overflow/short-by-N for every trait in a comp, including traits carried by emblems. The agent is instructed to call this before recommending any final comp; the backend also re-runs the same check server-side on whatever comp the agent ends up proposing (`attach_trait_check` in `backend/app.py`) and attaches the ground-truth result regardless of whether the agent remembered to check itself — a wrong trait-count claim never reaches you unverified.
- **`lookup_details`**: forces the agent to pull this season's actual numbers (stats, ability text, item composition) from the data pack instead of recalling them from pretraining, which goes stale the moment the game patches.

The general shape: let the agent reason and communicate, but never let it be the source of truth for anything countable or lookup-able. If you extend this project with mechanics that need exact verification, this tool-calling + server-side re-check pattern (see `TOOL_HANDLERS` in `backend/app.py`) is where to hook in.

![deterministic trait verification](docs/screenshots/chat-trait-verify.jpg)

`verify_comp`'s actual output for a real recommendation: every trait's exact breakpoint, plus the positioning board.

---

## Environment setup

Requires **Python 3.10+**. No compilation, no packaging step, no license file needed to run this — just install the dependencies into whatever Python environment you normally use (system Python, a `venv`, conda, etc. — this project doesn't script that for you) and run it:

```bash
# 1) install dependencies into your environment of choice, e.g.:
python -m venv .venv && source .venv/bin/activate   # optional; or activate a conda env, or skip and use system Python
pip install -r requirements.txt

# 2) get the model weights (optional — skip if you only want manual entry)
#    download the onnx-models-*.zip from this repo's GitHub Releases,
#    extract it into vision/onnx/ (see vision/onnx/README.md)

# 3) sign in to Codex with ChatGPT (the default provider; no API key)
codex login
# Alternatively, copy .env.example to .env, set LLM_PROVIDER=deepseek or claude,
# and configure DEEPSEEK_API_KEY or ANTHROPIC_API_KEY.

# 4) run it (starts both the backend and the vision service)
python run.py
```

Open `http://localhost:8000` in your browser (or `http://<your-LAN-ip>:8000` from your phone on the same network).

### Use your Codex / ChatGPT account

Choose **Codex (ChatGPT)** in the AI panel, click **Save**, and check the sign-in status. The app uses the local Codex CLI's saved ChatGPT login; leave API keys out of this flow. It also detects the Codex Windows desktop app's bundled CLI. If necessary, install/update the [official Codex CLI](https://learn.chatgpt.com/docs/cli), run `codex login`, then click **Check sign-in**. You can set `TFT_CODEX_BIN` in `.env` to an explicit executable path.

On Windows, after installing requirements in `.venv`:

```powershell
cd C:\UnityProject\TFT-Copilot
.\.venv\Scripts\python.exe run.py
```

Codex follows the account and model configured in Codex (`CODEX_MODEL` can override the model). **Deep think** uses higher reasoning effort. Requests consume that account's Codex allowance. Keep the backend on `localhost` for this provider: Codex chat and sign-in checks accept only requests from this computer and a loopback website origin. LAN access from a phone is available with the other providers.

The adapter uses the Codex app-server protocol with native `lookup_meta`, `lookup_details` and `verify_comp` tools. Each question receives the match history in an ephemeral thread, keeps the selected response language and board JSON protocol, and still gets server-side trait verification and team codes. It runs outside the repository, disables inherited MCP servers, shell, apps and hooks for the coaching process, and leaves your Codex configuration and saved credentials in place. Calls are limited to one at a time, 16 TFT tool calls and a configurable 180-second timeout (`timeout_seconds` in `config.yaml`). Update Codex CLI if its experimental dynamic-tool protocol changes.

---

## Try it with the example screenshots

[`examples/`](examples/) has three ready-made 1920x1080 screenshots (`my_board.png`, `enemy_board.png`, `augments.png`) you can upload through the 📷 button to try screenshot recognition without having a match running.

**The game must be set to windowed mode at exactly 1920x1080**, and the screenshot must be exactly that resolution with no extra border — anything else won't line up with the fixed HUD coordinates the recognizer expects. To capture your own: use [Snipaste](https://www.snipaste.com/) and let it snap the game window directly (it grabs the exact client-area pixels with no scaling), rather than a generic OS screenshot tool. Screenshots at any other size will not work.

See [`known_issues.md`](known_issues.md) for the current known recognition mistakes.

---

## Language support

Use the language selector at the top of the left panel to choose **中文 / English / Tiếng Việt**. Buttons, labels, tooltips, placeholders and status messages follow this selection. The app defaults to your browser's language and remembers your choice in `localStorage`.

Each chat request also asks the coach to explain its advice in the selected language, including when continuing an existing session. Use your signed-in Codex account, or configure a provider API key for DeepSeek/Claude.

**Vietnamese game labels:** The active S19 pack has 94 champion entries, 49 traits, 357 augments and 140 equippable items with Vietnamese names and descriptions. Search accepts accents or unaccented text. Tool arguments, board state and team codes keep canonical identifiers; Vietnamese names work as lookup aliases.

The S19 display map is `data/packs/set19/localization.vi.json`, matched by API ID to tactics.tools’ public S19 Chinese/Vietnamese catalog. CommunityDragon currently lacks S19; the updater uses this catalog for units, traits, recipes, planner codes and translations. The historical S18 pack remains separate.

**Tiếng Việt:** Mặc định đã chuyển sang **S19, patch 19.1**. Chọn **Tiếng Việt**, rồi **Codex (ChatGPT)** → **Lưu**; đăng nhập bằng `codex login`, không cần khóa API. Có bộ lọc 7 vàng và điều kiện mở khóa cho 32 tướng (nguồn ghi điều kiện bằng tiếng Anh). Khi chuyển mùa, bàn đấu S18 được sao lưu trong trình duyệt, sau đó tạo bàn đấu và phiên chat mới. **Nhận diện ảnh S19 chưa hỗ trợ** vì mô hình hiện chỉ dành cho S18; hãy nhập bàn đấu thủ công. Ứng dụng không tự chụp màn hình.

Language regression checks (no model API key required):

```bash
python -m pip install fastapi pyyaml httpx
python -m unittest discover -s tests
node --test tests/i18n.test.cjs tests/game-data.test.cjs
```

---

## Frontend (`frontend/`)

Static page, served by the main backend's `GET /` (adds a cache-busting version query string to `app.js`/`style.css` based on file mtime).

- **Left panel — board state** (all optional): status bar (stage/level/gold/HP/streak), your units (star level, items, drag onto the board), held items (inventory + equipped in one panel, reassignable), augments (selected + pending pick-of-3), opponent info.
- **Search**: pinyin/initials/community nicknames all work; aliases in `data/aliases_cn.json`. An empty search box shows a browse panel (units filterable by cost/trait, items by category).
- **Screenshot recognition**: pick a mode at the top (my board / augment pick) → 📷 upload, or `Ctrl+V` paste a clipboard screenshot directly on the page → calls the vision API → fills in the board (⚙ configures the vision service address/key).
- **Right panel — chat coach**: quick-action buttons or free-text follow-ups; one session per game, the coach remembers the whole match. The "target comp" board stays pinned and only updates when the model's answer changes it (to save tokens); its "Team code" button copies a code you can paste in-game.
- **AI panel** (shown when `config.yaml`'s `llm.allow_user_key: true`): select Codex using local ChatGPT sign-in, or select a DeepSeek/Claude model and paste a key (stored in `localStorage`, takes priority over the server's key). Codex hides the key input and offers a sign-in status check.

---

## Backend API

### Main API — `backend/app.py` (default `:8000`)

#### `GET /`
Serves the frontend page.

#### `GET /api/data`
Everything the frontend needs on load:
```jsonc
{
  "version":   "...",
  "champions": [{ "name","cost","traits","icon", "forms?","all_traits?","form_of?" }],
  "items":     { "component|craftable|artifact|support|radiant": [{ "name","icon","composition","desc" }] },
  "augments":  [{ "name","icon","desc","tier","traits" }],
  "emblems":   ["...emblem names..."],
  "search":    { /* pinyin/alias search index */ },
  "actions":   { "recommend":"...", "augment":"...", ... },
  "config":    { "allow_user_key","default_provider","providers" }
}
```

#### `POST /api/session`
Creates a new session. Returns `{ "session_id": "MMDD-HHMMSS-xxxx" }` (optional — `/api/chat` auto-creates one if you don't pass a `session_id`).

#### `GET /api/codex/status`
Local access only. Returns `installed`, `authenticated` and `state` (`ready`, `missing_cli`, `login_required`, `other_auth` or `unavailable`). No credentials or account details are returned. `/api/data` also includes Codex's `requires_api_key: false` and `authentication` status (`local_only` for remote clients).

#### `POST /api/chat` — the core chat endpoint, SSE-streamed
Request body:
```jsonc
{
  "session_id": "…",        // omit to start a new session
  "state":      { … },      // current board state (see below); omit to reuse the last one
  "action":     "recommend",// optional quick action: recommend|augment|roll|position|counter|transition
  "message":    "should I sell my Jinx for a Jhin...",  // optional free-text follow-up
  "deep":       false,      // true = "deep think" (a stronger/slower model)
  "language":   "vi",       // optional: zh (default for API clients), en, vi
  "provider":   "deepseek", // optional, only used when allow_user_key is on
  "model":      "…",        // optional
  "api_key":    "sk-…"      // optional, your own key
}
```
Response is `text/event-stream`, one `data: <json>` per line:

| `type` | payload | meaning |
|---|---|---|
| `session` | `session_id` | which session this belongs to |
| `delta`   | `text` | streamed answer text, appended incrementally |
| `tool`    | `text` | a hint that the model is checking its own knowledge (lookup_details/verify_comp) |
| `done`    | `structured` | end of turn; `structured` is the target comp/positioning, or `null` |
| `error`   | `text` | error message |

`done.structured` (only present when the model gives/updates a target comp):
```jsonc
{
  "target_comp":  [{ "unit":"...","star":3,"items":["..."] }],
  "positioning":  [{ "unit":"...","row":0,"col":3 }],   // row 0 = frontmost; omitted if unchanged
  "trait_check":  ["Fighter 4 ✓", "Sorcerer 3 ✗ needs 1 more", …],  // server-side deterministic trait check
  "team_code":    "…"                                    // in-game importable team code
}
```

### Board state structure (`/api/chat`'s `state`, also the vision API's output)

| Field | Type | Meaning |
|---|---|---|
| `stage` | `"4-2"` | current stage |
| `level` | `int` | player level |
| `gold` | `int` | gold |
| `hp` | `int` | health |
| `streak` | `"W3"`/`"L2"` | win/loss streak |
| `augments` | `[name]` | augments already picked |
| `pending_augments` | `[name]` | the current 3 augment choices |
| `emblems` | `[name]` | held emblems |
| `items` | `{component,craftable,artifact,support,radiant: [name]}` | unequipped held items, by category |
| `board` | `[{unit,star,items:[name],pos:[row,col]}]` | units on the board, `row 0` = front row |
| `bench` | `[{unit,star,items?}]` | bench units |
| `shop` | `[name]` | current 5-slot shop |
| `opponent` | `{board:[{unit,pos}], note}` | opponent info (for late-game targeting) |
| `note` | `str` | free-text notes |

All fields optional; missing ones just don't render.

### Vision API — `vision/vision_api.py` (default `:8010`)

See `vision/API.md` for the full endpoint reference (`/api/recognize`, etc.) and `vision/README.md` for how the recognition pipeline itself works.

---

## Data & knowledge

**Giả lập trận chiến S19, không dùng token:** mở `/battle` trên web hoặc tab **Giả lập trận chiến** trong overlay. Có chế độ đánh thường cho 94 tướng, **đủ 94/94 kỹ năng & 33/33 nội tại** (`simulation/skills19/`), **49/49 tộc/hệ** (`simulation/traits19.py`, gồm K/DA theo tổng sao, Heartsteel Bias, EDM, R&B, Rock, Pentakill, True Damage, Cổ Điển, Hát Chính, Vệ Sĩ…) và **71 trang bị** (10 mảnh + 39 đồ ghép + 22 Ấn), hỗ trợ bù giờ (từ giây 30), hiển thị đầy đủ tộc/hệ kích hoạt, thanh/số mana (`hiện tại/tối đa`) và lượng máu cộng thêm tách riêng (đồ + tộc/hệ + kỹ năng/nội tại), hai bàn tùy chỉnh, diễn biến và xuất JSON. Chưa tính 357 lõi, Tạo Tác/Ánh Sáng và chưa đối chiếu trận thật; % là kết quả của mô hình. Xem [phạm vi và cách chạy](simulation/README.md).

- `data/packs/set19/`: active game catalog, Vietnamese localization, search index, meta statistics and season-specific knowledge. `set18/` is the preserved historical pack.
- `knowledge/general_strategy.md`: hand-written, cross-season strategy layer.
- `data/packs/set19/resident_pack.md` and `general_strategy.md`: S19 coaching knowledge. Global `knowledge/` files remain the S18 fallback.
- `data/packs/set19/meta_comps.md`: current composition-group summary.
- `data/packs/set19/meta_raw.json`: tactics.tools unit/item/composition statistics plus MetaTFT expert augment tiers. Sources retain separate filters and timestamps; composition-group and representative-board statistics are distinguished.
- On-demand knowledge: the backend injects relevant entity details based on the current board; the model queries `lookup_meta`, `lookup_details` and `verify_comp`. Vietnamese names resolve to canonical entities. Missing meta records are explicit.

**After a game patch**, use the complete updater and restart the backend:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/update_data.py --dry-run
.\.venv\Scripts\python.exe -X utf8 scripts/update_data.py
```

For S19 the updater fetches tactics.tools’ public catalog and Chinese/Vietnamese locales, comps/units/items, and MetaTFT feeds. It parses catalog data without executing JavaScript and validates season, patch, queue, rank, freshness, metrics, mappings and planner codes. MetaTFT expert tiers identify the season without an exact patch or rank. The current MetaTFT item feed returns S18 or PBE for S19 requests, so it is excluded. Unknown expert augment IDs are omitted and listed in the report. Use `--set 19` to explicitly build and activate S19; dry runs leave runtime files unchanged, while real updates publish config.yaml last.

Runtime files are published after validation, with rollback on failed writes; the bundle marker follows its artifacts and the active-season configuration is last. Checksums detect incomplete or modified snapshots at startup. Download and schema failures leave runtime files unchanged. Source URLs, hashes, timestamps and filters are in `version.json`; exclusions and limitations are in `update_report.json`. S19 does not inherit S18 recipes, item-pool overrides, summons or recognition models. Old browser state is backed up before a fresh season session starts.

The older `fetch_data.py` / `build_pack.py` / `fetch_meta.py` and `skills/tft-update/` describe the original CN/tftable workflow. Use `update_data.py` for this global statistics snapshot so generated files and checksums stay consistent. Updates are manual; chatting reads the local snapshot and does not fetch either statistics site.

**Tiếng Việt:** Cập nhật bằng `scripts/update_data.py --dry-run`, rồi `scripts/update_data.py` trong `.venv`, sau đó khởi động lại `run.py`. Thống kê chính dùng Ranked, Kim Cương+ toàn cầu; bảng lõi MetaTFT là đánh giá chuyên gia. Xem `data/packs/set19/update_report.json` để biết dữ liệu đã loại. K/DA tính mốc theo tổng số sao; công cụ nhận số sao tướng và người cầm ấn, báo chưa xác minh nếu thiếu. Tộc/hệ thay đổi theo trận như Collab cần người chơi cung cấp danh sách hiện tại; Collab không được tự suy đoán từ catalog.

---

## Configuration (`config.yaml`)

- `set` / `region` / `locale`: season / server / language for the data source.
- `persist_sessions`: `false` keeps sessions in memory only (not written to `data/sessions/`); saves disk, loses chat history on restart (the board state in the browser is unaffected either way).
- `llm.provider` / `allow_user_key` / `providers`: default provider, provider/model selection and optional user keys (Codex via local ChatGPT sign-in, DeepSeek via an OpenAI-compatible API, Claude via the official Anthropic SDK).

---

## Repository layout

```
backend/        main backend (FastAPI + agent + knowledge)
frontend/       static frontend (HTML/JS/CSS)
vision/         vision recognition service (local CV/OCR + onnx models) + hud/ submodule
scripts/        validated updater (update_data); extraction, localization and legacy CN scripts
data/packs/     season data pack     data/vision_dataset/  vision runtime protocol/region files
knowledge/      strategy / resident / meta knowledge layers
skills/tft-update/   season data-update flow (usable standalone, or as a Claude Code skill)
examples/       three 1920x1080 test screenshots (see "Try it" above)
known_issues.md known recognition mistakes
config.yaml     global config        .env.example  copy to .env and fill in your key
requirements.txt   install into your own environment    run.py   starts both services
LICENSE.md      PolyForm Noncommercial 1.0.0
```
