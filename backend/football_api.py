"""
football_api.py - talks to football-data.org for us.

Two jobs:
1. CACHING: save each answer for a few minutes, so 100 visitors
   still only use 1 request from our free limit (10 per minute).
2. CLEANING: the API sends huge replies. We keep only the parts
   the website needs, so pages load faster.
"""

import os
import time

import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.getenv("FOOTBALL_API_KEY")
BASE_URL = "https://api.football-data.org/v4"

# The competitions our site shows: code -> name
COMPETITIONS = {
    "PL": "Premier League",
    "PD": "La Liga",
    "SA": "Serie A",
    "BL1": "Bundesliga",
    "FL1": "Ligue 1",
    "CL": "Champions League",
}

# How long to keep each kind of data (in seconds)
CACHE_TIMES = {
    "standings": 10 * 60,     # 10 minutes
    "matches": 5 * 60,        # 5 minutes
    "scorers": 30 * 60,       # 30 minutes
    "team": 24 * 60 * 60,     # 1 day (squads rarely change)
    "team_matches": 10 * 60,  # 10 minutes
}

# The cache: { "/api/path": (time_it_expires, data) }
_cache = {}

# If we are close to the rate limit, don't call the API again before this time
_wait_until = 0


class ApiError(Exception):
    """An error we can show to the website as a clear message."""

    def __init__(self, message, status=502):
        super().__init__(message)
        self.message = message
        self.status = status


def _fetch(path, cache_seconds):
    """Get data from the cache if it's fresh, otherwise from the API."""
    global _wait_until
    now = time.time()
    cached = _cache.get(path)

    # 1. Fresh copy in the cache? Use it - no request needed.
    if cached and cached[0] > now:
        return cached[1]

    # 2. Too close to the rate limit? Use an old copy, or ask to wait.
    if now < _wait_until:
        if cached:
            return cached[1]
        raise ApiError("Too many requests right now. Try again in a few seconds.", 429)

    # 3. Ask football-data.org
    try:
        response = requests.get(
            BASE_URL + path, headers={"X-Auth-Token": API_KEY}, timeout=10
        )
    except requests.RequestException:
        if cached:
            return cached[1]
        raise ApiError("Could not reach football-data.org.", 502)

    # 4. Read the rate-limit headers (the API's own advice)
    left = response.headers.get("X-Requests-Available-Minute")
    reset = response.headers.get("X-RequestCounter-Reset")  # seconds until reset
    if left is not None and left.isdigit() and int(left) <= 1:
        wait = int(reset) if reset and reset.isdigit() else 60
        _wait_until = now + wait

    if response.status_code == 429:
        wait = int(reset) if reset and reset.isdigit() else 60
        _wait_until = now + wait
        if cached:
            return cached[1]
        raise ApiError("Rate limit reached. Try again in a minute.", 429)

    if response.status_code != 200:
        try:
            message = response.json().get("message", "API error")
        except ValueError:
            message = "API error"
        raise ApiError(message, response.status_code)

    # 5. Save the answer in the cache and return it
    data = response.json()
    _cache[path] = (now + cache_seconds, data)
    return data


# ---------- Helpers that clean up the API's data ----------

def _team(team):
    """Keep only the team fields we need."""
    return {
        "id": team.get("id"),
        "name": team.get("name"),
        "shortName": team.get("shortName") or team.get("name"),
        "crest": team.get("crest"),
    }


def _match(match):
    """Keep only the match fields we need."""
    full_time = (match.get("score") or {}).get("fullTime") or {}
    return {
        "id": match.get("id"),
        "date": match.get("utcDate"),
        "status": match.get("status"),
        "matchday": match.get("matchday"),
        "stage": match.get("stage"),
        "competition": (match.get("competition") or {}).get("name"),
        "homeTeam": _team(match.get("homeTeam") or {}),
        "awayTeam": _team(match.get("awayTeam") or {}),
        "homeScore": full_time.get("home"),
        "awayScore": full_time.get("away"),
        "winner": (match.get("score") or {}).get("winner"),
    }


UPCOMING = ("SCHEDULED", "TIMED")


# ---------- The functions app.py uses ----------

def get_standings(code):
    """League table(s) for one competition."""
    data = _fetch(f"/competitions/{code}/standings", CACHE_TIMES["standings"])
    tables = []
    for standing in data.get("standings", []):
        if standing.get("type") != "TOTAL":
            continue  # skip the separate HOME and AWAY tables
        rows = []
        for row in standing.get("table", []):
            rows.append({
                "position": row.get("position"),
                "team": _team(row.get("team") or {}),
                "played": row.get("playedGames"),
                "won": row.get("won"),
                "draw": row.get("draw"),
                "lost": row.get("lost"),
                "goalsFor": row.get("goalsFor"),
                "goalsAgainst": row.get("goalsAgainst"),
                "goalDifference": row.get("goalDifference"),
                "points": row.get("points"),
            })
        name = standing.get("group") or standing.get("stage") or "Table"
        tables.append({"name": name.replace("_", " ").title(), "rows": rows})
    return {"competition": COMPETITIONS[code], "code": code, "tables": tables}


def get_matches(code, team_id=None):
    """Recent results and upcoming fixtures, optionally for one team."""
    data = _fetch(f"/competitions/{code}/matches", CACHE_TIMES["matches"])
    all_matches = [_match(m) for m in data.get("matches", [])]

    # Every team in this competition, for the website's team filter
    teams = {}
    for m in all_matches:
        for side in ("homeTeam", "awayTeam"):
            if m[side]["id"]:
                teams[m[side]["id"]] = m[side]
    team_list = sorted(teams.values(), key=lambda t: t["name"] or "")

    # If a team was chosen, keep only its matches
    if team_id:
        matches = [
            m for m in all_matches
            if team_id in (m["homeTeam"]["id"], m["awayTeam"]["id"])
        ]
    else:
        matches = all_matches

    results = [m for m in matches if m["status"] == "FINISHED"]
    fixtures = [m for m in matches if m["status"] in UPCOMING]

    results.sort(key=lambda m: m["date"], reverse=True)  # newest first
    fixtures.sort(key=lambda m: m["date"])               # soonest first

    return {
        "competition": COMPETITIONS[code],
        "code": code,
        "results": results[:20],
        "fixtures": fixtures[:20],
        "teams": team_list,
    }


def get_scorers(code):
    """Top 20 scorers, with assists, for one competition."""
    data = _fetch(f"/competitions/{code}/scorers?limit=20", CACHE_TIMES["scorers"])
    scorers = []
    for s in data.get("scorers", []):
        player = s.get("player") or {}
        scorers.append({
            "name": player.get("name"),
            "nationality": player.get("nationality"),
            "team": _team(s.get("team") or {}),
            "played": s.get("playedMatches"),
            "goals": s.get("goals") or 0,
            "assists": s.get("assists"),  # can be None (empty)
            "penalties": s.get("penalties"),
        })
    return {"competition": COMPETITIONS[code], "code": code, "scorers": scorers}


def get_team(team_id):
    """Team details and squad list."""
    data = _fetch(f"/teams/{team_id}", CACHE_TIMES["team"])
    squad = []
    for p in data.get("squad", []):
        squad.append({
            "id": p.get("id"),
            "name": p.get("name"),
            "position": p.get("position") or "Unknown",
            "nationality": p.get("nationality"),
            "dateOfBirth": p.get("dateOfBirth"),
        })
    coach = data.get("coach") or {}
    return {
        **_team(data),
        "venue": data.get("venue"),
        "founded": data.get("founded"),
        "colours": data.get("clubColors"),
        "website": data.get("website"),
        "coach": coach.get("name"),
        "competitions": [c.get("name") for c in data.get("runningCompetitions", [])],
        "squad": squad,
    }


def get_team_matches(team_id):
    """A team's last 5 results (as W/D/L form) and its next match."""
    data = _fetch(f"/teams/{team_id}/matches", CACHE_TIMES["team_matches"])
    matches = [_match(m) for m in data.get("matches", [])]

    finished = sorted(
        (m for m in matches if m["status"] == "FINISHED"),
        key=lambda m: m["date"], reverse=True,
    )[:5]
    upcoming = sorted(
        (m for m in matches if m["status"] in UPCOMING),
        key=lambda m: m["date"],
    )

    form = []
    for m in finished:
        is_home = m["homeTeam"]["id"] == team_id
        if m["winner"] == "DRAW":
            result = "D"
        elif (m["winner"] == "HOME_TEAM") == is_home:
            result = "W"
        else:
            result = "L"
        form.append({"result": result, "match": m})

    return {
        "form": form,
        "nextMatch": upcoming[0] if upcoming else None,
    }
