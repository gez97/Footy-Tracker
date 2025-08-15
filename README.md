# Footy Tracker — Backend (API-Football)

## What this does
- Uses API-Football to provide fixtures, live matches, events, lineups, standings and team info.
- Polls API-Football live fixtures and emits derived events through WebSocket. Also sends Expo push notifications to registered tokens.

## Run locally
1) Install deps
```bash
cd server
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload --port 8000
```

2) Edit `.env` if needed. The API key is prefilled in `.env` for local testing.

## Endpoints
- GET /fixtures/today
- GET /fixtures/live
- GET /fixtures/{fixture_id}/events
- GET /fixtures/{fixture_id}/lineups
- GET /standings/{league_id}
- POST /register-expo-token { "token": "<expo_push_token>" }
- WS /ws/fixture/{fixture_id} (receive live events)
