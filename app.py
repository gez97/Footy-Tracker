\
import os, asyncio, datetime as dt, httpx, json
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query, Request, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
import feedparser

load_dotenv()

APIBASE = os.getenv("APIFOOTBALL_BASE", "https://v3.football.api-sports.io")
APIKEY = os.getenv("APIFOOTBALL_KEY", "")
HEADERS = {"x-apisports-key": APIKEY}
LIVE_POLL_INTERVAL = int(os.getenv("LIVE_POLL_INTERVAL", "10"))
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:19006").split(",")
EXPO_PUSH_ENDPOINT = os.getenv("EXPO_PUSH_ENDPOINT", "https://exp.host/--/api/v2/push/send")

app = FastAPI(title="Footy Tracker — API-Football")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Models
class Team(BaseModel):
    id: int
    name: str
    logo: Optional[str] = None

class Score(BaseModel):
    home: int
    away: int

class Fixture(BaseModel):
    id: int
    league: str
    league_id: Optional[int] = None
    home: Team
    away: Team
    kickoff_utc: str
    status: str
    minute: Optional[int] = None
    score: Score

# in-memory storage (for demo)
connections: Dict[str, List[WebSocket]] = {}
last_fixture_state: Dict[str, Dict[str, Any]] = {}
expo_tokens: List[str] = []  # store received Expo push tokens

# Helper requests
async def apifootball_get(path: str, params: dict = None):
    url = f"{APIBASE}{path}"
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get(url, headers=HEADERS, params=params)
        r.raise_for_status()
        return r.json()

# Map api-football fixture to our model
def map_fixture(raw: dict) -> Fixture:
    fixture = raw.get("fixture", {})
    teams = raw.get("teams", {})
    league = raw.get("league", {})
    score = raw.get("score", {}).get("fulltime", {}) or {}
    status_short = raw.get("fixture", {}).get("status", {}).get("short") or ""
    minute = raw.get("fixture", {}).get("status", {}).get("elapsed")
    return Fixture(
        id=int(fixture.get("id")),
        league=league.get("name"),
        league_id=league.get("id"),
        home=Team(id=int(teams.get("home",{}).get("id") or 0), name=teams.get("home",{}).get("name",""), logo=teams.get("home",{}).get("logo")),
        away=Team(id=int(teams.get("away",{}).get("id") or 0), name=teams.get("away",{}).get("name",""), logo=teams.get("away",{}).get("logo")),
        kickoff_utc=fixture.get("date"),
        status=status_short or fixture.get("status",{}).get("long","SCHEDULED"),
        minute=minute,
        score=Score(home=int(score.get("home") or 0), away=int(score.get("away") or 0))
    )

# Endpoints
@app.get("/health")
def health():
    return {"ok": True, "provider": "api-football"}

@app.get("/fixtures/today", response_model=List[Fixture])
async def fixtures_today(timezone: str = "Europe/London"):
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    params = {"date": today, "timezone": timezone}
    data = await apifootball_get("/v3/fixtures", params=params)
    out = [map_fixture(r) for r in data.get("response", [])]
    return out

@app.get("/fixtures/live", response_model=List[Fixture])
async def fixtures_live():
    data = await apifootball_get("/v3/fixtures", params={"live": "all"})
    out = [map_fixture(r) for r in data.get("response", [])]
    return out

@app.get("/fixtures/{fixture_id}/events")
async def fixture_events(fixture_id: int):
    data = await apifootball_get("/v3/fixtures/events", params={"fixture": fixture_id})
    return data.get("response", [])

@app.get("/fixtures/{fixture_id}/lineups")
async def fixture_lineups(fixture_id: int):
    data = await apifootball_get("/v3/fixtures/players", params={"fixture": fixture_id})
    return data.get("response", [])

@app.get("/standings/{league_id}")
async def standings(league_id: int, season: Optional[int] = None):
    params = {"league": league_id}
    if season: params["season"] = season
    data = await apifootball_get("/v3/standings", params=params)
    return data.get("response", [])

@app.get("/teams/{team_id}")
async def team_info(team_id: int):
    data = await apifootball_get("/v3/teams", params={"id": team_id})
    return data.get("response", [])

@app.post("/register-expo-token")
async def register_token(payload: dict):
    token = payload.get("token")
    if token and token not in expo_tokens:
        expo_tokens.append(token)
    return {"ok": True, "registered": token}

# WebSocket
@app.websocket("/ws/fixture/{fixture_id}")
async def ws_fixture(websocket: WebSocket, fixture_id: int):
    await websocket.accept()
    key = str(fixture_id)
    connections.setdefault(key, []).append(websocket)
    try:
        await websocket.send_json({"type":"hello","fixture_id":fixture_id})
        while True:
            # keepalive - client shouldn't need to send anything
            await websocket.receive_text()
    except WebSocketDisconnect:
        connections[key].remove(websocket)

# Polling & event derivation
async def broadcast_event(fixture_id: int, event: dict):
    key = str(fixture_id)
    sockets = connections.get(key, [])
    for ws in list(sockets):
        try:
            await ws.send_json(event)
        except Exception:
            pass

async def send_expo_push(title: str, body: str, data: dict = None):
    if not expo_tokens:
        return
    messages = []
    for t in expo_tokens:
        messages.append({"to": t, "title": title, "body": body, "data": data or {}})
    async with httpx.AsyncClient(timeout=20) as client:
        await client.post(EXPO_PUSH_ENDPOINT, json=messages)

async def poll_live():
    # Keep track of last events and scores per fixture to derive changes
    while True:
        try:
            data = await apifootball_get("/v3/fixtures", params={"live": "all"})
            for r in data.get("response", []):
                fid = int(r.get("fixture", {}).get("id"))
                new_score = r.get("goals", {}) or {}
                prev = last_fixture_state.get(fid, {})
                # compare scores
                prev_score = prev.get("score", {"home": None, "away": None})
                nh = new_score.get("home")
                na = new_score.get("away")
                # emit status update
                status = r.get("fixture", {}).get("status", {}).get("short")
                minute = r.get("fixture", {}).get("status", {}).get("elapsed")
                # if score changed -> goal
                if prev_score.get("home") is not None and (nh != prev_score.get("home") or na != prev_score.get("away")):
                    # determine who scored
                    scorer = None
                    if nh != prev_score.get("home"):
                        scorer = r.get("teams", {}).get("home", {}).get("name")
                    elif na != prev_score.get("away"):
                        scorer = r.get("teams", {}).get("away", {}).get("name")
                    event = {"type":"goal", "fixture": fid, "by": scorer, "score": {"home": nh, "away": na}, "minute": minute, "timestamp": r.get("fixture",{}).get("date")}
                    await broadcast_event(fid, event)
                    # send push
                    await send_expo_push(f"Goal — {event['by']}", f"{event['by']} scored ({nh}-{na})", data=event)
                # detect red/yellow cards or subs by retrieving events endpoint and diffing
                events = await apifootball_get("/v3/fixtures/events", params={"fixture": fid})
                # simple diff: compare event counts & types
                prev_events = prev.get("events", [])
                new_events = events.get("response", [])
                if len(new_events) > len(prev_events):
                    # find newly added events
                    added = new_events[len(prev_events):]
                    for ev in added:
                        etype = ev.get("type")
                        payload = {"type": etype.lower(), "fixture": fid, "event": ev}
                        await broadcast_event(fid, payload)
                        if etype.lower() in ["goal"]:
                            await send_expo_push("Goal", ev.get("detail",""), data=payload)
                # update stored state
                last_fixture_state[fid] = {"score": {"home": nh, "away": na}, "events": new_events, "status": status, "minute": minute}
        except Exception as e:
            # don't crash on provider errors; continue polling
            # print("poll error", e)
            pass
        await asyncio.sleep(LIVE_POLL_INTERVAL)

@app.on_event("startup")
async def startup_event():
    asyncio.create_task(poll_live())
