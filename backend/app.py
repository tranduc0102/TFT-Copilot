"""TFT Copilot 后端: FastAPI + SSE 流式对话。

启动: uvicorn backend.app:app --host 0.0.0.0 --port 8000
(手机访问用电脑局域网 IP:8000)
"""
import json
import ipaddress
import os
import re
import time
import uuid
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from threading import BoundedSemaphore

from backend.knowledge import Knowledge, render_state, diff_state
from backend.llm import make_client
from backend.codex_client import codex_status

ROOT = Path(__file__).resolve().parent.parent


def load_dotenv():
    """加载 .env 到环境变量 (已有的环境变量优先, 不覆盖)"""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_dotenv()
CFG = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
ALLOW_USER_KEY = bool(CFG["llm"].get("allow_user_key", False))
PERSIST_SESSIONS = bool(CFG.get("persist_sessions", True))
SESS_DIR = ROOT / "data" / "sessions"
if PERSIST_SESSIONS:
    SESS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="TFT Copilot")
# 允许任意前端跨源调用(全 API 化)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
KN = Knowledge(CFG.get("set", 18))
_vi_file = ROOT / "data" / "packs" / f"set{CFG.get('set', 18)}" / "localization.vi.json"
VI_LOCALIZATION = json.loads(_vi_file.read_text(encoding="utf-8")) if _vi_file.exists() else {}
_clients: dict = {}


def default_provider() -> str:
    return os.environ.get("LLM_PROVIDER") or CFG["llm"]["provider"]


def _loopback(host: str | None) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host or "").is_loopback
    except ValueError:
        return False


def local_codex_request(request: Request) -> bool:
    origin = request.headers.get("origin")
    try:
        return (bool(request.client) and _loopback(request.client.host)
                and _loopback(request.url.hostname)
                and (not origin or _loopback(urlparse(origin).hostname)))
    except ValueError:
        return False


def require_local_codex(request: Request):
    if not local_codex_request(request):
        raise HTTPException(403, "Codex uses this computer's ChatGPT login. Open TFT Copilot at http://localhost:8000 on this computer.")


def provider_info(request: Request) -> dict:
    """给前端: 各供应商的可选模型、默认模型、服务端是否有 key"""
    out = {}
    for name, pcfg in CFG["llm"]["providers"].items():
        out[name] = {
            "models": pcfg.get("models") or [pcfg["model"]],
            "default_model": os.environ.get(f"{name.upper()}_MODEL") or pcfg["model"],
            "server_key_set": bool(os.environ.get(pcfg.get("api_key_env", ""), "")),
            "requires_api_key": pcfg.get("kind") != "codex",
        }
        if pcfg.get("kind") == "codex":
            out[name]["models"] = list(dict.fromkeys([out[name]["default_model"], *out[name]["models"]]))
            out[name]["authentication"] = codex_status() if local_codex_request(request) else {
                "installed": False, "authenticated": False, "state": "local_only"}
    return out


def llm(provider: str | None = None, model: str | None = None, user_key: str | None = None):
    """按 (供应商, 模型, key) 缓存客户端。用户自填 key 需开关允许。"""
    if not ALLOW_USER_KEY:
        provider, model, user_key = None, None, None
    cache_key = (provider or "_", model or "_", user_key or "_server")
    if cache_key not in _clients:
        _clients[cache_key] = make_client(CFG, provider=provider, api_key=user_key, model=model)
    return _clients[cache_key]


# ---------------- 会话 ----------------

SESSIONS: dict[str, dict] = {}


def new_session() -> dict:
    sid = time.strftime("%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
    s = {"id": sid,
         "messages": [{"role": "system", "content": KN.system_prompt() + BOARD_PROTOCOL}],
         "injected": set(), "last_state": None}
    SESSIONS[sid] = s
    return s


def save_session(s: dict):
    if not PERSIST_SESSIONS:
        return  # 只存内存 (SESSIONS 字典), 不落盘
    dump = {k: (sorted(v) if isinstance(v, set) else v) for k, v in s.items()}
    (SESS_DIR / f"{s['id']}.json").write_text(json.dumps(dump, ensure_ascii=False, indent=1), encoding="utf-8")


def load_session(sid: str) -> dict | None:
    if sid in SESSIONS:
        return SESSIONS[sid]
    f = SESS_DIR / f"{sid}.json"
    if PERSIST_SESSIONS and f.exists():
        s = json.loads(f.read_text(encoding="utf-8"))
        s["injected"] = set(s.get("injected", []))
        SESSIONS[sid] = s
        return s
    return None


# ---------------- 指令模板 ----------------

# 常驻棋盘协议: 每轮回答, 目标阵容/站位相比你上一次给出的有变化时, 在最后附加```json块
# (前端渲染成常驻目标阵容板); 没变化就不输出, 避免重复浪费 token。
BOARD_PROTOCOL = (
    "\n\n【棋盘协议】你上一次给出的目标阵容会常驻显示在玩家界面上。本轮回答后, 若目标阵容、"
    "装备分配或站位相比你上次给出的json有任何变化(包括首次给出), 在回答最后附加```json代码块:"
    '{"target_comp":[{"unit":"棋子名","star":星级,"items":["装备名"]}],'
    '"positioning":[{"unit":"棋子名","row":0到3,"col":0到6}]}'
    " (row0最前排; positioning 没有站位变化时省略该字段)。若完全没变化, 不要输出json块。"
    "正文不要复述json内容。"
)

ACTIONS = {
    "recommend": "推荐当前最优方向和本回合操作(买/卖/D/升人口/装备合成)。",
    "augment": "待选海克斯三选一, 先给结论再一句理由。",
    "roll": "本回合D牌还是存钱/拉人口? 给具体金币预算。",
    "position": "给出当前阵容的最优站位。",
    "counter": "根据对手信息给针对性站位和克制思路。",
    "transition": "要不要转型? 转就给目标和步骤, 不转就说怎么补强。",
}


RESPONSE_LANGUAGES = {"zh": "Simplified Chinese", "en": "English", "vi": "Vietnamese (Tiếng Việt)"}


def apply_response_language(s: dict, language: str):
    # Update one system message so a language change also works in existing sessions.
    # Keep canonical entity names intact for tools, trait checks and team codes.
    s["messages"][0]["content"] = (
        KN.system_prompt() + BOARD_PROTOCOL
        + f"\n\nResponse language: {RESPONSE_LANGUAGES[language]}. "
        "Write all coaching explanations in this language. Keep unit, item, trait and augment "
        "names exactly as supplied in the season data, including tool arguments and JSON values. "
        "Keep the JSON protocol keys unchanged."
    )


class ChatReq(BaseModel):
    session_id: str | None = None
    state: dict | None = None
    action: str | None = None
    message: str | None = None
    deep: bool = False
    api_key: str | None = None
    provider: str | None = None
    model: str | None = None
    language: Literal["zh", "en", "vi"] = "zh"


# ---------------- 接口 ----------------

_simulation_slot = BoundedSemaphore(1)


class SimulationReq(BaseModel):
    own: list[dict] = Field(min_length=1, max_length=28)
    enemy: list[dict] = Field(min_length=1, max_length=28)
    own_augments: list[str] = Field(default_factory=list, max_length=3)
    enemy_augments: list[str] = Field(default_factory=list, max_length=3)
    trials: int = Field(default=100, ge=1, le=200, strict=True)
    seed: int = Field(default=1901, ge=0, le=4294967295, strict=True)
    mode: Literal['basic', 'skills'] = 'skills'


@app.get('/api/simulation/catalog')
def simulation_catalog():
    from simulation.season19 import Season19
    from simulation.portraits import portrait_url
    try:
        engine = Season19()
        champions = []
        passives_total = 0
        passives_impl = 0
        trait_rules = engine.rules.get('traits', {})
        cn_to_trait_api = {meta['name']: tapi for tapi, meta in trait_rules.items()}
        for u in engine.champions:
            api = u['apiName']
            desc = engine.descriptions.get(api, u.get('ability_desc', ''))
            has_passive = ('Nội Tại' in desc or 'Nội tại' in desc or '被动' in u.get('ability_desc', ''))
            skill_rule = engine.rules['skills'].get(api)
            if has_passive:
                passives_total += 1
                if skill_rule is not None:
                    passives_impl += 1
            start_mana, max_mana = map(float, u['stats']['mana'].split('/'))
            raw_hp = u['stats']['hp'] if u['stats']['hp'] > 0 else float(skill_rule.get('base_hp_override', 0.0)) if skill_rule else 0.0
            champions.append({
                'name': u['name'],
                'display': engine.names.get(u['name'], u['name']),
                'apiName': api,
                'cost': u['cost'],
                'icon': portrait_url(api),
                'traits': [cn_to_trait_api[t] for t in u.get('traits', []) if t in cn_to_trait_api],
                'skill': skill_rule is not None,
                'has_passive': has_passive,
                'passive_implemented': bool(skill_rule is not None and has_passive),
                'passive_hp_pct': float(skill_rule.get('passive_hp_pct', 0.0)) if skill_rule else 0.0,
                'skill_note': skill_rule.get('notes', '') if skill_rule else '',
                'ability_desc': desc,
                'stats': {
                    'hp': raw_hp,
                    'ad': u['stats']['ad'],
                    'as': u['stats']['as'],
                    'armor': u['stats']['armor'],
                    'mr': u['stats']['mr'],
                    'range': u['stats']['range'],
                    'start_mana': start_mana,
                    'max_mana': max_mana,
                },
            })
        from simulation import items19, traits19
        items = []
        for api, rule in engine.rules['items'].items():
            u = engine.items[api]
            items.append({
                'name': u['name'],
                'display': engine.names.get(u['name'], u['name']),
                'apiName': api,
                'category': rule.get('category', 'craftable'),
                'icon': portrait_url(api, 'items'),
                'stats': rule['stats'],
                'hp_pct': items19.ITEM_HP_PCT.get(api, 0.0),
                'start_mana': items19.ITEM_START_MANA.get(api, 0.0),
                'emblem_trait': rule.get('emblem_trait'),
                'desc': engine.descriptions.get(api, u.get('desc', '')),
            })
        traits = [{
            'apiName': tapi,
            'name': meta['name'],
            'display': meta['display'],
            'thresholds': meta['thresholds'],
            'unique': meta['unique'],
            'count_mode': meta.get('count_mode', 'units'),
            'tier_effects': {str(k): v for k, v in traits19.TRAIT_TIER_SUMMARIES.get(tapi, {}).items()},
            'desc': engine.descriptions.get(tapi, ''),
        } for tapi, meta in trait_rules.items()]
        aug_rules = engine.rules.get('augments', {})
        augments = []
        combat_aug_count = 0
        for a in engine.augment_list:
            api = a['apiName']
            am = aug_rules.get(api, {})
            kind = am.get('kind', 'economy')
            if kind == 'combat':
                combat_aug_count += 1
            augments.append({
                'apiName': api,
                'name': a['name'],
                'display': am.get('display', engine.names.get(a['name'], a['name'])),
                'tier': am.get('tier', 'gold'),
                'kind': kind,
                'summary_vi': am.get('summary_vi', ''),
                'desc': engine.descriptions.get(api, a.get('desc', '')),
            })
        return {
            'set': 19,
            'patch': engine.rules['patch'],
            'model_version': engine.rules['model_version'],
            'champions': champions,
            'items': items,
            'traits': traits,
            'augments': augments,
            'assumptions': engine.a,
            'counts': {
                'champions': len(champions),
                'skills': len(engine.rules['skills']),
                'passives_total': passives_total,
                'passives_implemented': passives_impl,
                'traits': len(traits),
                'items': len(items),
                'augments': len(augments),
                'combat_augments': combat_aug_count,
            },
            'limitations': engine.limitations('skills'),
        }
    except ValueError as exc:
        raise HTTPException(409, str(exc))


@app.post('/api/simulation')
def simulate_battle(req: SimulationReq):
    from simulation.season19 import Cancelled, Season19
    if not _simulation_slot.acquire(blocking=False):
        raise HTTPException(429, 'Đang chạy một bài mô phỏng. Hãy chờ bài hiện tại xong.')
    try:
        deadline = time.monotonic() + 15
        return Season19().simulate(
            req.own, req.enemy,
            own_augments=req.own_augments, enemy_augments=req.enemy_augments,
            trials=req.trials, seed=req.seed, mode=req.mode,
            cancelled=lambda: time.monotonic() > deadline,
        )
    except Cancelled:
        raise HTTPException(408, 'Bài mô phỏng quá 15 giây. Hãy giảm số lượt hoặc số tướng.')
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    finally:
        _simulation_slot.release()


@app.get('/battle')
def battle_page():
    if os.environ.get('TFT_WEB_GUI', '1') == '0':
        raise HTTPException(404, 'Giao diện web đã tắt trong cấu hình.')
    return FileResponse(ROOT / 'frontend' / 'battle.html')

@app.post("/api/session")
def api_new_session():
    s = new_session()
    save_session(s)
    return {"session_id": s["id"]}


@app.post("/api/chat")
def api_chat(req: ChatReq, request: Request):
    selected = req.provider if ALLOW_USER_KEY and req.provider else default_provider()
    if CFG["llm"]["providers"].get(selected, {}).get("kind") == "codex":
        require_local_codex(request)
    s = load_session(req.session_id) if req.session_id else None
    if s is None:
        s = new_session()
    apply_response_language(s, req.language)

    # 组装本轮 user 消息: 状态变化 + 全量状态 + 按需知识 + 指令/问题
    parts = []
    if req.state:
        unknown = sorted({n for n in KN.entities_in_state(req.state) if n not in KN.index and n not in KN.alias})
        if unknown:
            parts.append("These saved entities are not in the current data pack. Ask the player to check them; do not invent current effects: " + ", ".join(unknown))
        d = diff_state(s["last_state"], req.state)
        if d:
            parts.append(d)
        parts.append("【当前状态】\n" + render_state(req.state))
        detail = KN.details_block(req.state, s["injected"])
        if detail:
            parts.append(detail)
        s["last_state"] = req.state
    if req.action and req.action in ACTIONS:
        parts.append(ACTIONS[req.action])
    if req.message:
        parts.append(req.message)
    if not parts:
        parts.append("基于当前局面给出建议。")

    s["messages"].append({"role": "user", "content": "\n\n".join(parts)})

    def gen():
        sid_evt = json.dumps({"type": "session", "session_id": s["id"]}, ensure_ascii=False)
        yield f"data: {sid_evt}\n\n"
        try:
            for kind, payload in llm(req.provider, req.model, req.api_key).stream_chat(s["messages"], TOOL_HANDLERS, deep=req.deep):
                if kind == "delta":
                    yield "data: " + json.dumps({"type": "delta", "text": payload}, ensure_ascii=False) + "\n\n"
                elif kind == "tool":
                    yield "data: " + json.dumps({"type": "tool", "text": payload}, ensure_ascii=False) + "\n\n"
                elif kind == "done":
                    s["messages"].append({"role": "assistant", "content": payload})
                    save_session(s)
                    structured = parse_structured(payload)
                    attach_trait_check(structured)
                    yield "data: " + json.dumps({"type": "done", "structured": structured}, ensure_ascii=False) + "\n\n"
        except Exception as e:
            yield "data: " + json.dumps({"type": "error", "text": str(e)}, ensure_ascii=False) + "\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.get("/api/codex/status")
def api_codex_status(request: Request):
    require_local_codex(request)
    return codex_status(refresh=True)


TOOL_HANDLERS = {
    "lookup_meta": lambda args: KN.lookup_meta(args.get("names") or []),
    "lookup_details": lambda args: KN.lookup(args.get("names") or []),
    "verify_comp": lambda args: KN.analyze_comp(args.get("units") or [], args.get("emblems") or [], args.get('stars'), args.get('emblem_stars')),
}


def attach_trait_check(structured: dict | None):
    """服务端兜底: 对模型给出的目标阵容做确定性羁绊核验, 结果随 structured 返回给前端显示。
    棋子携带的纹章类装备计入羁绊。"""
    if not structured or not structured.get("target_comp"):
        return
    units, emblems, stars, emblem_stars = [], [], [], []
    for u in structured["target_comp"]:
        if u.get("unit"):
            units.append(u["unit"])
            stars.append(str(u.get('star', 1)))
        for it in u.get("items") or []:
            if isinstance(it, str) and it.endswith("纹章"):
                unit_entry = KN.index.get(u.get('unit'), ('', {}))[1]
                item_entry = KN.index.get(it, ('', {}))[1]
                kda = next((t['name'] for t in KN.traits if t['apiName'] == 'DA_KDA19'), None)
                if 'DA_KDA19' in item_entry.get('traits', []) and kda in unit_entry.get('traits', []):
                    continue
                emblems.append(it)
                emblem_stars.append(str(u.get('star', 1)))
    if units:
        structured["trait_check"] = KN.analyze_comp(units, emblems, stars, emblem_stars).splitlines()
        code = KN.team_code(units)
        if code:
            structured["team_code"] = code


def parse_structured(text: str) -> dict | None:
    m = re.findall(r"```json\s*(\{.*?\})\s*```", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m[-1])
    except json.JSONDecodeError:
        return None


# ---------------- GUI 静态数据 ----------------

def icon_url(path: str) -> str:
    if not path:
        return ""
    if path.startswith('https://ap.tft.tools/'):
        return path
    p = path.lower().replace(".tex", ".png").replace(".dds", ".png")
    return f"https://raw.communitydragon.org/latest/game/{p}"


@app.get("/api/data")
def api_data(request: Request):
    champs = [{"name": c["name"], "apiName": c["apiName"], "cost": c["cost"], "traits": c["traits"], "icon": icon_url(c["icon"]),
               "unlock": c.get('unlock', []), "unlock_level": c.get('unlock_level'), "unlock_locale": c.get('unlock_locale'),
               **({"forms": c["forms"], "all_traits": c["all_traits"]} if c.get("forms") else {}),
               **({"form_of": c["form_of"]} if c.get("form_of") else {})}
              for c in KN.champions]
    items = {cat: [{"name": i["name"], "apiName": i["apiName"], "icon": icon_url(i["icon"]),
                    "composition": i.get("composition", []), "desc": i["desc"][:80]}
                   for i in arr]
             for cat, arr in KN.items.items()}
    augs = [{"name": a["name"], "apiName": a["apiName"], "icon": icon_url(a["icon"]), "desc": a["desc"][:80],
             "tier": a.get("tier"), "traits": a.get("traits") or []} for a in KN.augments]
    emblems = [i["name"] for i in KN.items.get("emblem", [])]
    search_file = ROOT / "data" / "packs" / f"set{CFG.get('set', 18)}" / "search_index.json"
    search = json.loads(search_file.read_text(encoding="utf-8")) if search_file.exists() else {}
    return {"version": KN.version, "champions": champs, "items": items,
            "vision": {"supported": KN.set_number == 18, "model_set": 18, "active_set": KN.set_number},
            "localization": {"vi": VI_LOCALIZATION},
            "meta_info": {"patch": KN.meta_stats.get("patch"), "updated_at": KN.meta_stats.get("updated_at"),
                          "sources": KN.meta_stats.get("sources", []),
                          "counts": {key: len(KN.meta_stats.get(key, [])) for key in ["comps", "units", "items", "augment_tiers"]}},
            "augments": augs, "emblems": emblems, "search": search,
            "actions": {k: v.split("\n")[0][:20] for k, v in ACTIONS.items()},
            "config": {"allow_user_key": ALLOW_USER_KEY,
                       "default_provider": default_provider(),
                       "providers": provider_info(request)}}


# ---------------- 前端 ----------------

app.mount("/static", StaticFiles(directory=ROOT / "frontend"), name="static")


@app.get("/")
def index():
    # web_gui 开关(合并服务经 TFT_WEB_GUI 传入): 关掉后不托管网页GUI, 但 /api/* 照常
    if os.environ.get("TFT_WEB_GUI", "1") == "0":
        return HTMLResponse(
            "<meta charset=utf-8><body style='font:16px system-ui;padding:40px'>"
            "网页界面已关闭, 请使用桌面客户端。<br>"
            "如需重新开启: 把 service_config.json 的 web_gui 设为 true 再重启。</body>",
            status_code=404)
    # 给 app.js/style.css 附上按文件修改时间的版本号, 改了前端刷新就能拿到最新(免手动清缓存)
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    for f in ("app.js", "i18n.js", "game-data.js", "style.css"):
        mt = int((ROOT / "frontend" / f).stat().st_mtime)
        html = html.replace(f'/static/{f}"', f'/static/{f}?v={mt}"')
    return HTMLResponse(html)
