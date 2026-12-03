#!/usr/bin/env python3
"""Fill the Wikidata item for Herwindra Berlian (Q142365807) through the API.

Credentials come from ~/.config/wikidata-bot.json (never from the repo):
  {"username": "Herwindra@portfolio", "password": "<bot password>"}
Create them at https://www.wikidata.org/wiki/Special:BotPasswords with the
grants "Edit existing pages" and "Create, edit, and move pages".

  python3 tools/wikidata_sync.py           # dry run: show what would be added
  python3 tools/wikidata_sync.py --apply   # write to Wikidata

Wikidata asks every account that is not yet autoconfirmed (4 days and 50
edits) to solve an hCaptcha on each edit, so the API only works after that.

Statements that already exist (same property and value) are skipped, so the
script is safe to run again after the data on the site changes.
"""
import datetime
import json
import os
import sys

import requests

API = "https://www.wikidata.org/w/api.php"
QID = "Q142365807"
UA = "herwin.my.id wikidata_sync/1.0 (https://www.herwin.my.id/)"
CV = "https://www.herwin.my.id/cv/"

LABELS = {"en": "Herwindra Berlian", "id": "Herwindra Berlian"}
DESCRIPTIONS = {
    "en": "Indonesian DevOps and cloud engineer",
    "id": "insinyur DevOps dan cloud asal Indonesia",
}


def item(q):
    return {"entity-type": "item", "numeric-id": int(q[1:]), "id": q}


def year(y):
    return {"time": f"+{y}-00-00T00:00:00Z", "timezone": 0, "before": 0,
            "after": 0, "precision": 9,
            "calendarmodel": "http://www.wikidata.org/entity/Q1985727"}


# (property, kind, value, qualifiers {prop: (kind, value)}, needs_reference)
STATEMENTS = [
    ("P31", "item", "Q5", {}, False),
    ("P27", "item", "Q252", {}, True),
    ("P106", "item", "Q142116702", {}, True),   # cloud engineer
    ("P106", "item", "Q24963057", {}, True),    # site reliability engineer
    ("P106", "item", "Q1709010", {}, True),     # software engineer
    ("P106", "item", "Q1650915", {}, True),     # researcher
    ("P101", "item", "Q3025536", {}, True),     # DevOps
    ("P101", "item", "Q483639", {}, True),      # cloud computing
    ("P101", "item", "Q22661306", {}, True),    # Kubernetes
    ("P69", "item", "Q1145992",                 # Gadjah Mada University
     {"P512": ("item", "Q1907867"), "P580": ("year", 2024), "P582": ("year", 2026)}, True),
    ("P69", "item", "Q4200627", {"P582": ("year", 2026)}, True),   # Diponegoro University
    ("P69", "item", "Q5358247",                 # PENS
     {"P580": ("year", 2012), "P582": ("year", 2016)}, True),
    ("P463", "item", "Q12505142", {"P580": ("year", 2025)}, True),  # Persatuan Insinyur Indonesia
    ("P551", "item", "Q7568", {}, True),        # Yogyakarta
    ("P1412", "item", "Q9240", {}, False),      # Indonesian
    ("P1412", "item", "Q1860", {}, False),      # English
    ("P1412", "item", "Q33549", {}, False),     # Javanese
    ("P496", "external-id", "0009-0002-8403-5456", {}, False),  # ORCID
    ("P6634", "external-id", "herwindra", {}, False),           # LinkedIn
    ("P2037", "external-id", "herwinz", {}, False),             # GitHub
    ("P2002", "external-id", "herwindrabe", {}, False),         # X
    ("P2003", "external-id", "herwindrab", {}, False),          # Instagram
    ("P856", "url", "https://www.herwin.my.id/", {}, False),    # official website
]


def datavalue(kind, value):
    if kind == "item":
        return {"type": "wikibase-entityid", "value": item(value)}
    if kind == "year":
        return {"type": "time", "value": year(value)}
    return {"type": "string", "value": value}


def snak(prop, kind, value):
    return {"snaktype": "value", "property": prop, "datavalue": datavalue(kind, value)}


def reference():
    today = datetime.date.today().isoformat()
    return {"snaks": {
        "P854": [snak("P854", "url", CV)],
        "P813": [{"snaktype": "value", "property": "P813", "datavalue": {"type": "time", "value": {
            "time": f"+{today}T00:00:00Z", "timezone": 0, "before": 0, "after": 0,
            "precision": 11, "calendarmodel": "http://www.wikidata.org/entity/Q1985727"}}}],
    }}


def claim(prop, kind, value, quals, ref):
    c = {"type": "statement", "rank": "normal", "mainsnak": snak(prop, kind, value)}
    if quals:
        c["qualifiers"] = {p: [snak(p, k, v)] for p, (k, v) in quals.items()}
    if ref:
        c["references"] = [reference()]
    return c


def existing_values(entity):
    have = set()
    for prop, claims in entity.get("claims", {}).items():
        for c in claims:
            dv = c["mainsnak"].get("datavalue", {}).get("value")
            have.add((prop, dv["id"] if isinstance(dv, dict) and "id" in dv else dv))
    return have


def main():
    apply = "--apply" in sys.argv
    s = requests.Session()
    s.headers["User-Agent"] = UA
    entity = s.get(API, params={"action": "wbgetentities", "ids": QID, "format": "json"}).json()["entities"][QID]
    have = existing_values(entity)

    todo = [st for st in STATEMENTS if (st[0], st[2]) not in have]
    labels = {l: {"language": l, "value": v} for l, v in LABELS.items()
              if entity.get("labels", {}).get(l, {}).get("value") != v}
    descs = {l: {"language": l, "value": v} for l, v in DESCRIPTIONS.items()
             if entity.get("descriptions", {}).get(l, {}).get("value") != v}

    print(f"{QID}: {len(have)} statements now, {len(todo)} to add; "
          f"labels to set: {list(labels)}; descriptions to set: {list(descs)}")
    for p, _, v, q, r in todo:
        print(f"  + {p} = {v}" + (f"  qualifiers {list(q)}" if q else "") + ("  [ref: CV]" if r else ""))
    if not apply or not (todo or labels or descs):
        if not apply:
            print("Dry run. Add --apply to write.")
        return

    cfg = json.load(open(os.path.expanduser("~/.config/wikidata-bot.json")))
    tok = s.get(API, params={"action": "query", "meta": "tokens", "type": "login", "format": "json"}).json()
    r = s.post(API, data={"action": "login", "lgname": cfg["username"], "lgpassword": cfg["password"],
                          "lgtoken": tok["query"]["tokens"]["logintoken"], "format": "json"}).json()
    if r.get("login", {}).get("result") != "Success":
        sys.exit(f"Login failed: {r}")
    csrf = s.get(API, params={"action": "query", "meta": "tokens", "format": "json"}).json()["query"]["tokens"]["csrftoken"]

    def edit(data, summary):
        r = s.post(API, data={"action": "wbeditentity", "id": QID, "data": json.dumps(data),
                              "summary": summary, "token": csrf, "bot": 0, "format": "json"}).json()
        if "captcha" in json.dumps(r.get("error", {})):
            sys.exit("Wikidata wants a CAPTCHA: the account is not autoconfirmed yet "
                     "(4 days and 50 edits). Add the statements in the web UI, or retry later.")
        if "error" in r:
            print(f"  ! {summary}: {r['error'].get('code')} {r['error'].get('info')}")
            return False
        print(f"  ✓ {summary}")
        return True

    # Pass 1: labels, descriptions and statements without any URL.
    # Pass 2: anything carrying a URL (official website, CV references); new
    # accounts may get a CAPTCHA for new external links, so keep it separate.
    plain = [st for st in todo if st[1] != "url" and not st[4]]
    linked = [st for st in todo if st[1] == "url" or st[4]]
    if labels or descs or plain:
        edit({"labels": labels, "descriptions": descs,
              "claims": [claim(p, k, v, q, False) for p, k, v, q, _ in plain]},
             "Add labels, descriptions and statements")
    if linked and not edit({"claims": [claim(p, k, v, q, ref) for p, k, v, q, ref in linked]},
                           "Add statements with official website and CV references"):
        print("  Retrying those statements without references")
        edit({"claims": [claim(p, k, v, q, False) for p, k, v, q, _ in linked if k != "url"]},
             "Add statements")


if __name__ == "__main__":
    main()
