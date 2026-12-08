"""Forward validation: publish only commitments until events are historical.

A commitment is SHA-256 of a canonical model record. It is an integrity
check, not an encryption or secrecy guarantee. No upcoming selections
or individual probabilities are written to the dashboard or archive.
"""
import collections
import datetime as dt
import hashlib
import json
import subprocess
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo
from refresh import ROOT, LEAGUES, UTC, atomic, cutoff

VERSION = "Forward-Elo-1.0"
ET = ZoneInfo("America/New_York")
BATCH_FILE = ROOT / "archive" / "forward_batches.json"
ARCHIVE_FILE = ROOT / "archive" / "games.json"
SITE_FILE = ROOT / "site" / "forward.json"

def ratings(games):
    r = collections.defaultdict(lambda: 1500.)
    n = collections.Counter()
    grouped = collections.defaultdict(list)
    for g in sorted(games, key=lambda x: (x["date"], x["id"])):
        grouped[g["date"]].append(g)
    for batch in grouped.values():
        delta = collections.defaultdict(float)
        count = collections.Counter()
        for g in batch:
            h, a = (g["league"], g["home_id"]), (g["league"], g["away_id"])
            adv = 0 if g["neutral"] else 45
            p = 1 / (1 + 10 ** ((r[a] - r[h] - adv) / 400))
            change = 20 * (g["actual"] - p)
            delta[h] += change
            delta[a] -= change
            count[h] += 1
            count[a] += 1
        for k, v in delta.items():
            r[k] += v
        n.update(count)
    return r, n

def forecast(g, r, n, day):
    h, a = (g["league"], g["home_id"]), (g["league"], g["away_id"])
    if min(n[h], n[a]) < 5:
        return None
    adv = 0 if g["neutral"] else 45
    p = round(1 / (1 + 10 ** ((r[a] - r[h] - adv) / 400)), 6)
    return {"version": VERSION, "id": g["id"], "date": day, "league": g["league"],
            "home_id": g["home_id"], "away_id": g["away_id"], "neutral": g["neutral"],
            "p_home": p, "rating_home": round(r[h], 1), "rating_away": round(r[a], 1),
            "prior_home": n[h], "prior_away": n[a], "home_advantage": adv}

def digest(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

def select(games, limit=10):
    groups = collections.defaultdict(list)
    for g in sorted(games, key=lambda x: x["id"]):
        groups[g["league"]].append(g)
    result = []
    for i in range(limit):
        for k in sorted(groups):
            if i < len(groups[k]):
                result.append(groups[k][i])
                if len(result) == limit:
                    return result
    return result

def candidates(league, day, now):
    params = {"dates": day.strftime("%Y%m%d"), "limit": 500}
    if league in ("NCAAB", "NCAAF"):
        params["groups"] = 50 if league == "NCAAB" else 80
    url = "https://site.api.espn.com/apis/site/v2/sports/" + LEAGUES[league] + "/scoreboard?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "ForecastLabHistoricalResearch/3.2"})
    with urllib.request.urlopen(req, timeout=15) as response:
        payload = json.load(response)
    if not isinstance(payload.get("events"), list):
        raise ValueError("Unexpected scoreboard schema")
    out = []
    for event in payload["events"]:
        try:
            if event["status"]["type"]["state"] != "pre" or event["status"]["type"].get("completed"):
                continue
            c = event["competitions"][0]
            start = dt.datetime.fromisoformat(c.get("date", event["date"]).replace("Z", "+00:00"))
            if start.astimezone(ET).date() != day or start <= now + dt.timedelta(hours=2):
                continue
            teams = {x["homeAway"]: x for x in c["competitors"]}
            out.append({"id": league + ":" + str(event["id"]), "league": league,
                        "home_id": str(teams["home"]["team"]["id"]), "away_id": str(teams["away"]["team"]["id"]),
                        "neutral": bool(c.get("neutralSite", False)), "start": start})
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return out

def new_batch(games, day, now):
    r, n = ratings(games)
    eligible = {}
    errors = []
    for league in LEAGUES:
        try:
            for g in candidates(league, day, now):
                if forecast(g, r, n, day.isoformat()) is not None:
                    eligible[g["id"]] = g
        except Exception as e:
            errors.append({"league": league, "message": str(e)[:180]})
    recorded = dt.datetime.now(UTC)
    selected = select([g for g in eligible.values() if g["start"] > recorded + dt.timedelta(hours=2)])
    commitments = [digest(forecast(g, r, n, day.isoformat())) for g in selected]
    blob = subprocess.check_output(["git", "hash-object", "-w", str(ARCHIVE_FILE)], cwd=ROOT, text=True).strip()
    return {"date": day.isoformat(), "recorded_at": recorded.isoformat(), "version": VERSION,
            "archive_blob": blob, "historical_data_through": cutoff().isoformat(),
            "commitments": commitments, "eligible_count": len(eligible), "errors": errors,
            "revealed": [], "unmatched": len(commitments)}

def reveal(batch, games):
    if batch["date"] > cutoff().isoformat():
        return
    # Never change an already matched estimate or result.
    matched = {g["commitment"]: g for g in batch["revealed"]}
    missing = set(batch["commitments"]) - set(matched)
    if not missing:
        return
    archived = json.loads(subprocess.check_output(
        ["git", "cat-file", "blob", batch["archive_blob"]], cwd=ROOT, text=True))
    r, n = ratings(archived)
    target = dt.date.fromisoformat(batch["date"])
    for g in games:
        if abs((dt.date.fromisoformat(g["date"]) - target).days) > 2:
            continue
        f = forecast(g, r, n, batch["date"])
        if f is None:
            continue
        key = digest(f)
        if key not in missing:
            continue
        actual, p = g["actual"], f["p_home"]
        matched[key] = {**f, "home": g["home"], "away": g["away"], "actual": actual,
                        "home_score": g["home_score"], "away_score": g["away_score"],
                        "source": g["source"], "commitment": key,
                        "confidence": round(max(p, 1-p), 6),
                        "predicted": g["home"] if p >= .5 else g["away"],
                        "correct": None if actual == .5 else int((p >= .5) == (actual == 1))}
        missing.remove(key)
    batch["revealed"] = [matched[key] for key in batch["commitments"] if key in matched]
    batch["unmatched"] = len(missing)

def main():
    now = dt.datetime.now(UTC)
    day = now.astimezone(ET).date()
    games = [g for g in json.loads(ARCHIVE_FILE.read_text()) if g["date"] <= cutoff().isoformat()]
    batches = json.loads(BATCH_FILE.read_text())
    errors = []
    for b in batches:
        try:
            reveal(b, games)
        except Exception as e:
            errors.append({"date": b["date"], "message": str(e)[:180]})
    if not any(b["date"] == day.isoformat() for b in batches):
        batches.append(new_batch(games, day, now))
    atomic(BATCH_FILE, batches)
    # The public view deliberately omits pending fixture identities and probabilities.
    public = [{"date": b["date"], "recorded_at": b["recorded_at"], "version": b["version"],
               "count": len(b["commitments"]), "commitments": b["commitments"],
               "revealed": b["revealed"], "unmatched": b["unmatched"],
               "historical_data_through": b["historical_data_through"],
               "errors": b["errors"]} for b in batches]
    atomic(SITE_FILE, {"generated_at": now.isoformat(), "batches": public, "errors": errors})
    print("Forward validation batches:", len(batches))

if __name__ == "__main__":
    main()
