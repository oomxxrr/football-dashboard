"""
app.py - our Flask backend.

The website calls these URLs (routes). Each route asks football_api.py
for data, and sends it back as JSON. The API key stays here on the
server and is never sent to the browser.

Run it from the backend folder:
    python app.py
"""

from flask import Flask, jsonify, request
from flask_cors import CORS

import football_api as api

app = Flask(__name__)

# Let our website (on a different address) call this backend
CORS(app)


def check_code(code):
    """Make sure the competition code is one we support, e.g. PL."""
    code = code.upper()
    if code not in api.COMPETITIONS:
        raise api.ApiError(f"Unknown competition '{code}'", 404)
    return code


@app.route("/")
def home():
    return jsonify({"status": "ok", "message": "Football Stats API is running"})


@app.route("/api/competitions")
def competitions():
    return jsonify(
        [{"code": code, "name": name} for code, name in api.COMPETITIONS.items()]
    )


@app.route("/api/standings/<code>")
def standings(code):
    return jsonify(api.get_standings(check_code(code)))


@app.route("/api/matches/<code>")
def matches(code):
    # Optional filter, e.g. /api/matches/PL?team=57
    team_id = request.args.get("team", type=int)
    return jsonify(api.get_matches(check_code(code), team_id))


@app.route("/api/scorers/<code>")
def scorers(code):
    return jsonify(api.get_scorers(check_code(code)))


@app.route("/api/team/<int:team_id>")
def team(team_id):
    return jsonify(api.get_team(team_id))


@app.route("/api/team/<int:team_id>/matches")
def team_matches(team_id):
    return jsonify(api.get_team_matches(team_id))


@app.errorhandler(api.ApiError)
def handle_api_error(error):
    """Send errors back as JSON so the website can show a nice message."""
    return jsonify({"error": error.message}), error.status


if __name__ == "__main__":
    app.run(debug=True, port=5000)
