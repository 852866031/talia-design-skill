"""Studio Board server. Run: .venv/bin/python app/server.py   (env: PORT, HOST, DISPATCHER=off, CLAUDE_BIN)"""
import asyncio, json, os, re, secrets, shutil, socket, subprocess, sys, threading, time, uuid
from datetime import datetime
from pathlib import Path

import uvicorn
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse

APP = Path(__file__).resolve().parent
WS = Path(os.environ.get("BOARD_WORKSPACE", APP.parent / "workspace")).resolve()
NAMES = {"designer": os.environ.get("BOARD_DESIGNER", "设计者"), "helper": os.environ.get("BOARD_HELPER", "助手")}
PY = sys.executable
FACTS = WS / "project/facts.json"
QUEUE = WS / "state/queue.json"
MAX_UPLOAD = 50 * 1024 * 1024
UPLOAD_TYPES = {".dxf", ".png", ".jpg", ".jpeg", ".pdf"}
AGENT_TYPES = {"message", "request", "form_answer", "item_response", "pin_comment"}
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
lock = threading.RLock()

tok_file = WS / "state/token.txt"
if not tok_file.exists():
    tok_file.write_text(secrets.token_urlsafe(12))
TOKEN = tok_file.read_text().strip()


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def rj(p, default=None):
    try:
        return json.loads(Path(p).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def wj(p, data):
    tmp = Path(p).with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    tmp.replace(p)


def manifests():
    out = []
    for d in sorted((WS / "cards").iterdir()):
        m = rj(d / "manifest.json")  # a card exists once its manifest is written
        if m:
            # the agent sometimes guesses the clock; a missing or future time falls back to when the file was written
            if not m.get("time") or m["time"] > now():
                m["time"] = datetime.fromtimestamp((d / "manifest.json").stat().st_mtime).astimezone().isoformat(timespec="seconds")
            out.append(m)
    return out


def save_manifest(m):
    wj(WS / "cards" / m["id"] / "manifest.json", m)


def plan_versions():
    vs = []
    for d in sorted((WS / "project/plans").iterdir()):
        if (d / "zones.json").exists():
            vs.append({"version": d.name, "zones": rj(d / "zones.json", []), "floors": rj(d / "floors.json", [["1", "一层"], ["2", "二层"]]), "time": (d / "meta.json").exists() and rj(d / "meta.json")["time"]})
    return vs


def inbox_events():
    return [e | {"_file": f"inbox/{p.name}"} for p in sorted((WS / "inbox").glob("*.json")) if (e := rj(p))]


# ---------- side effects that need no agent ----------

def mark_stale(pred, reason):
    for m in manifests():
        if m.get("status") == "current" and pred(m):
            m["status"], m["stale_reason"] = "stale", reason
            save_manifest(m)


def set_fact(fid, value, note):
    facts = rj(FACTS, [])
    f = next((f for f in facts if f["id"] == fid), None)
    if not f:
        raise HTTPException(400, f"no fact {fid}")
    f.update(value=value, source="designer", source_note=note, updated=now())
    wj(FACTS, facts)
    mark_stale(lambda m: fid in m.get("facts_used", []), f"事实「{f['label']}」改成了 {value}")


def add_fact(group, label, value, note):
    facts = rj(FACTS, [])
    nums = [int(f["id"][1:]) for f in facts if re.fullmatch(r"f\d+", f["id"])]
    fid = f"f{max(nums, default=0) + 1:03d}"
    facts.append({"id": fid, "group": group, "label": label, "value": value, "source": "designer",
                  "source_note": note, "url": None, "updated": now()})
    wj(FACTS, facts)
    return fid


def find_item(ref):
    cid, iid = ref.split(".")
    m = rj(WS / "cards" / cid / "manifest.json")
    return m, next((i for i in (m or {}).get("items", []) if i["id"] == iid), None)


def apply(ev):
    t, p = ev["type"], ev.get("payload") or {}
    note = f"{ev['time'][:16]} {ev['author']} 在网页上改"
    if t == "fact_edit":
        if p.get("undismiss"):
            facts = rj(FACTS, [])
            wj(FACTS, [f for f in facts if f["id"] != p["fact"]])
        else:
            set_fact(p["fact"], p["value"], note)
    elif t == "item_response":
        m, item = find_item(p["item"])
        if not item:
            raise HTTPException(400, f"no item {p['item']}")
        if p["response"] == "dismiss":
            add_fact("dismissed", item["text"], "不用再提", f"{note}（来自 {p['item']}）")
        elif p["response"] == "change":
            if item.get("fact"):
                set_fact(item["fact"], p["note"], note)
            else:
                add_fact("constraints", item["text"][:60], p["note"], f"{note}（来自 {p['item']}）")
    elif t == "param_change":
        m = rj(WS / "cards" / ev["context"]["card"] / "manifest.json")
        prm = next(x for x in m["params"] if x["key"] == p["param"])
        prm["value"] = p["value"]
        if prm.get("recompute") == "agent":
            m["status"], m["stale_reason"] = "stale", f"参数「{prm['label']}」改成了 {p['value']}，待重做"
        save_manifest(m)
        if prm.get("fact"):
            old = next(f for f in rj(FACTS) if f["id"] == prm["fact"])["value"]
            set_fact(prm["fact"], re.sub(r"-?\d+(\.\d+)?", str(p["value"]), old, count=1) if re.search(r"\d", old) else str(p["value"]), note)
    elif t == "form_answer":
        m = rj(WS / "cards" / ev["context"]["card"] / "manifest.json")
        for q in m.get("form", {}).get("questions", []):
            a = p.get("answers", {}).get(q["id"])
            if q.get("fact") and a not in (None, "", []):
                set_fact(q["fact"], a if isinstance(a, str) else "；".join(a), note)
        m = rj(WS / "cards" / m["id"] / "manifest.json")  # re-read: set_fact may have marked it stale
        m["answered"] = p.get("answers")
        save_manifest(m)
    elif t == "plan_upload":
        new_plan_version(p["file"], ev["time"])


def new_plan_version(upload, t):
    vs = sorted(d.name for d in (WS / "project/plans").iterdir() if d.is_dir())
    v = f"v{int(vs[-1][1:]) + 1:03d}" if vs else "v001"
    vdir = WS / "project/plans" / v
    vdir.mkdir()
    shutil.copy(WS / upload, vdir / "plan.dxf")
    wj(vdir / "meta.json", {"time": t, "source": upload})
    r = subprocess.run([PY, str(APP / "plan.py"), str(vdir)] + ([str(WS / "project/plans" / vs[-1])] if vs else []), capture_output=True, text=True)
    if r.returncode:
        shutil.rmtree(vdir)
        raise HTTPException(400, "DXF 读取失败：" + r.stderr[-400:])
    mark_stale(lambda m: m.get("plan_version"), f"平面图更新到 {v}")


# ---------- queue + dispatcher ----------

def enqueue(files, label):
    with lock:
        q = rj(QUEUE, {"jobs": []})
        q["jobs"].append({"id": f"j{len(q['jobs']) + 1:04d}", "events": files, "label": label, "status": "queued", "created": now()})
        wj(QUEUE, q)


def update_job(jid, **kw):
    with lock:
        q = rj(QUEUE)
        next(j for j in q["jobs"] if j["id"] == jid).update(kw)
        wj(QUEUE, q)


def claude_cmd(prompt, session):
    allow = ["Read(./**)", "Glob", "Grep", "WebFetch", "WebSearch", "Write(./cards/**)", "Edit(./cards/**)",
             "Edit(./project/facts.json)", "Write(./scripts/**)", "Bash(python3 scripts/*)", "Bash(python3 cards/*)",
             f"Read(/{APP.parent}/**)", f"Edit(/{APP}/static/**)"]  # the agent may change the page's layout and elements
    settings = {"permissions": {"allow": allow, "deny": ["Read(./state/token.txt)"]},
                "sandbox": {"enabled": True}}  # Bash writes confined to workspace/
    cmd = [os.environ.get("CLAUDE_BIN", "claude"), "-p", prompt, "--output-format", "json",
           "--permission-mode", "dontAsk", "--setting-sources", "project", "--settings", json.dumps(settings)]
    return cmd + (["--resume", session] if session else [])


def run_job(job):
    update_job(job["id"], status="running", started=now(), error=None)
    st = rj(WS / "state/session.json", {})
    bak = WS / "state/ui_backups"; bak.mkdir(exist_ok=True)  # restore a broken page with: cp state/ui_backups/<job>.html <board>/static/index.html
    shutil.copy(APP / "static/index.html", bak / f"{job['id']}.html")
    prompt = ("处理以下 inbox 事件，按 CLAUDE.md 的规则把输出写成 cards/ 下的卡片：\n" +
              "\n".join(job["events"]) + f"\n（队列任务 {job['id']}；网页代码在 {APP}；数据格式见 {APP.parent / 'docs/FORMAT.md'}）")
    # python3 = the venv with ezdxf/matplotlib; drop parent-session markers so a server started inside Claude Code still spawns a normal CLI
    env = {k: v for k, v in os.environ.items() if not (k == "CLAUDECODE" or k.startswith("CLAUDE_CODE_"))}
    env["PATH"] = f"{Path(PY).parent}:{os.environ['PATH']}"
    try:
        r = subprocess.run(claude_cmd(prompt, st.get("session")), cwd=WS, env=env, capture_output=True, text=True, timeout=1800)
        out = rj_str(r.stdout)
        if r.returncode or out.get("is_error"):
            if st.get("session"):  # a broken resume shouldn't wedge every later job
                wj(WS / "state/session.json", {})
            raise RuntimeError((out.get("result") or r.stderr or r.stdout)[-600:])
        if os.environ.get("RESUME", "on") != "off":
            wj(WS / "state/session.json", {"session": out.get("session_id")})
        update_job(job["id"], status="done", finished=now(), result=(out.get("result") or "")[-300:])
    except Exception as e:
        update_job(job["id"], status="error", finished=now(), error=str(e)[-600:])


def rj_str(s):
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        return {}


def dispatcher():
    with lock:  # a crash mid-job leaves it "running"; requeue on start
        q = rj(QUEUE, {"jobs": []})
        for j in q["jobs"]:
            if j["status"] == "running":
                j["status"] = "queued"
        wj(QUEUE, q)
    while True:
        job = next((j for j in rj(QUEUE, {"jobs": []})["jobs"] if j["status"] == "queued"), None)
        if job:
            run_job(job)
        else:
            time.sleep(1)


# ---------- HTTP ----------

app = FastAPI()


@app.middleware("http")
async def auth(request: Request, call_next):
    if request.url.path != "/" and request.query_params.get("token") != TOKEN and request.headers.get("x-token") != TOKEN:
        return HTMLResponse("forbidden", 403)
    return await call_next(request)


@app.get("/")
def index():
    return FileResponse(APP / "static/index.html", headers={"Cache-Control": "no-store"})


@app.get("/api/state")
def state():
    with lock:
        return {"cards": manifests(), "facts": rj(FACTS, []), "queue": rj(QUEUE, {"jobs": []}), "events": inbox_events(),
                "plans": plan_versions(), "dispatcher": os.environ.get("DISPATCHER", "on") != "off", "names": NAMES}


def signature():
    sig = []
    for d in ["cards", "inbox", "state", "project", "project/plans"]:
        for p in (WS / d).iterdir():
            sig.append((p.name, p.stat().st_mtime_ns))
            if d == "cards" and (p / "manifest.json").exists():
                sig.append((p.name, (p / "manifest.json").stat().st_mtime_ns))
    return hash(tuple(sorted(sig)))


@app.get("/api/stream")
async def stream(request: Request):
    async def gen():
        last = None
        while not await request.is_disconnected():
            s = signature()
            yield f"data: {s}\n\n" if s != last else ": ping\n\n"
            last = s
            await asyncio.sleep(1)
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


@app.get("/files/{path:path}")
def files(path: str):
    p = (WS / path).resolve()
    if not p.is_relative_to(WS) or not p.is_file() or p.name == "token.txt":
        raise HTTPException(404)
    return FileResponse(p, headers={"Cache-Control": "no-store"})


@app.post("/api/event")
async def post_event(request: Request):
    body = await request.json()
    evs = body if isinstance(body, list) else [body]
    files = []
    with lock:
        for e in evs:
            if e.get("type") not in {"message", "request", "item_response", "param_change", "pin_comment", "form_answer", "fact_edit", "plan_upload"}:
                raise HTTPException(400, "bad type")
            if e.get("author") not in {"designer", "helper"}:
                raise HTTPException(400, "bad author")
            e = {"id": "e" + uuid.uuid4().hex[:8], "time": now(), "text": "", "attachments": [], "context": {}, "payload": {}} | {
                k: e[k] for k in ["author", "type", "text", "attachments", "context", "payload"] if k in e}
            apply(e)
            name = f"{e['time'][:19].replace(':', '-')}_{e['id']}_{e['type']}.json"
            wj(WS / "inbox" / name, e)
            if e["type"] in AGENT_TYPES and not e["payload"].get("no_agent"):
                files.append(f"inbox/{name}")
        if files:
            enqueue(files, evs[0].get("text", "")[:40] or evs[0]["type"])
    return {"ok": True, "queued": bool(files)}


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in UPLOAD_TYPES:
        raise HTTPException(400, "只能上传 DXF、PNG、JPG、PDF")
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(400, "文件超过 50 MB")
    safe = re.sub(r"[^\w.\-]", "_", Path(file.filename).name)
    rel = f"uploads/{datetime.now():%Y-%m-%dT%H-%M-%S}_{safe}"
    (WS / rel).write_bytes(data)
    return {"path": rel}


@app.post("/api/retry/{jid}")
def retry(jid: str):
    update_job(jid, status="queued", error=None)
    return {"ok": True}


@app.get("/api/export/{cid}.{fmt}")
def export(cid: str, fmt: str, request: Request):
    if not re.fullmatch(r"c\d+", cid) or fmt not in {"png", "pdf"}:
        raise HTTPException(404)
    out = WS / "cards" / cid / f"export.{fmt}"
    url = f"http://{request.url.netloc}/?token={TOKEN}&export={cid}"
    args = [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--virtual-time-budget=8000", "--no-pdf-header-footer"]
    args += [f"--print-to-pdf={out}"] if fmt == "pdf" else [f"--screenshot={out}", "--window-size=1100,6000"]
    subprocess.run(args + [url], capture_output=True, timeout=120)
    if not out.exists():
        raise HTTPException(500, "导出失败")
    if fmt == "png":  # trim the empty space below the card
        from PIL import Image, ImageChops
        im = Image.open(out).convert("RGB")
        box = ImageChops.difference(im, Image.new("RGB", im.size, "white")).getbbox()
        if box:
            im.crop((0, 0, im.width, min(im.height, box[3] + 24))).save(out)
    return FileResponse(out, filename=f"{cid}.{fmt}")


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is sent; just picks the LAN interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    host, port = os.environ.get("HOST") or lan_ip(), int(os.environ.get("PORT", 8765))
    if os.environ.get("DISPATCHER", "on") != "off":
        threading.Thread(target=dispatcher, daemon=True).start()
    print(f"\n  Studio Board:  http://{host}:{port}/?token={TOKEN}\n  {NAMES["helper"]}:  http://{host}:{port}/?token={TOKEN}&who=helper\n", flush=True)
    uvicorn.run(app, host=host, port=port, log_level="warning")
