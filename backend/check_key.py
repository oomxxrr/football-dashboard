"""
check_key.py - Step 1 test script.

Checks that your football-data.org API key works, and which kinds of
data your free plan is allowed to see.

Run it from inside the backend folder:
    python check_key.py
"""

import os

import requests
from dotenv import load_dotenv

# Read the secret key from the .env file (which never goes on GitHub)
load_dotenv()
API_KEY = os.getenv("FOOTBALL_API_KEY")

BASE_URL = "https://api.football-data.org/v4"

# Each test: a friendly name and the API path to call
TESTS = [
    ("League table (Premier League)", "/competitions/PL/standings"),
    ("Upcoming matches (Premier League)", "/competitions/PL/matches?status=SCHEDULED"),
    ("Top scorers (Premier League)", "/competitions/PL/scorers?limit=5"),
    ("Team and squad (Arsenal)", "/teams/57"),
]


def summarise(path, data):
    """Turn the big JSON reply into one short line we can read."""
    if "standings" in path:
        top = data["standings"][0]["table"][0]
        return f"1st place: {top['team']['name']} on {top['points']} points"
    if "matches" in path:
        matches = data.get("matches", [])
        if not matches:
            return "0 upcoming matches found"
        first = matches[0]
        return (f"{len(matches)} upcoming matches, next: "
                f"{first['homeTeam']['name']} vs {first['awayTeam']['name']}")
    if "scorers" in path:
        scorers = data.get("scorers", [])
        if not scorers:
            return "no scorers yet"
        best = scorers[0]
        return (f"top scorer: {best['player']['name']} - "
                f"{best.get('goals')} goals, {best.get('assists')} assists")
    if "teams" in path:
        squad = data.get("squad", [])
        return f"{data['name']}, squad size: {len(squad)} players"
    return "OK"


def main():
    if not API_KEY or API_KEY == "paste_your_key_here":
        print("No API key found. Open backend/.env and paste your key in.")
        return

    # football-data.org wants the key in this header on every request
    headers = {"X-Auth-Token": API_KEY}
    left = "?"  # updated after each successful request

    for name, path in TESTS:
        try:
            response = requests.get(BASE_URL + path, headers=headers, timeout=10)
        except requests.RequestException as error:
            print(f"[FAIL] {name}: could not connect ({error})")
            continue

        # How many more requests we can make this minute (free plan = 10)
        left = response.headers.get("X-Requests-Available-Minute", "?")

        if response.status_code == 200:
            print(f"[ OK ] {name}: {summarise(path, response.json())}")
        else:
            try:
                message = response.json().get("message", "")
            except ValueError:
                message = response.text[:100]
            print(f"[FAIL] {name}: error {response.status_code} - {message}")

    print(f"\nRequests left this minute: {left}")


if __name__ == "__main__":
    main()
