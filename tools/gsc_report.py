#!/usr/bin/env python3
"""Google Search Console report for www.herwin.my.id: sitemap status, index
status of every URL in sitemap.xml (URL Inspection API) and search performance.

Uses Application Default Credentials from a separate gcloud config so work
credentials are untouched. One-time setup (pick the personal Google account):
  CLOUDSDK_CONFIG=~/.config/gcloud-personal gcloud auth application-default login \
    --scopes=https://www.googleapis.com/auth/webmasters,https://www.googleapis.com/auth/cloud-platform
  CLOUDSDK_CONFIG=~/.config/gcloud-personal gcloud auth application-default set-quota-project herwin-portfolio-seo

  python3 tools/gsc_report.py            # sitemap + index status + last 28 days
  python3 tools/gsc_report.py --days 90
"""
import datetime
import os
import re
import subprocess
import sys
import urllib.parse

import requests
import requests.adapters

SITE = "https://www.herwin.my.id/"
QUOTA_PROJECT = "herwin-portfolio-seo"
CONFIG = os.path.expanduser("~/.config/gcloud-personal")
API = "https://www.googleapis.com/webmasters/v3/sites/" + urllib.parse.quote(SITE, safe="")
INSPECT = "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect"


def session():
    token = subprocess.run(["gcloud", "auth", "application-default", "print-access-token"],
                           env={**os.environ, "CLOUDSDK_CONFIG": CONFIG},
                           capture_output=True, text=True, check=True).stdout.strip()
    s = requests.Session()
    retry = requests.adapters.Retry(total=4, backoff_factor=1, allowed_methods=None,
                                    status_forcelist=(429, 500, 502, 503, 504))
    s.mount("https://", requests.adapters.HTTPAdapter(max_retries=retry))
    s.headers.update({"Authorization": f"Bearer {token}", "x-goog-user-project": QUOTA_PROJECT})
    return s


def main():
    days = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 28
    s = session()

    print("== Sitemaps")
    for sm in s.get(API + "/sitemaps").json().get("sitemap", []):
        print(f"  {sm['path']}: submitted {sm.get('lastSubmitted', '-')[:10]}, "
              f"last read {sm.get('lastDownloaded', '-')[:10]}, pending={sm.get('isPending')}, "
              f"errors={sm.get('errors')}, warnings={sm.get('warnings')}")

    print("\n== Index status (URL Inspection)")
    xml = requests.get(SITE + "sitemap.xml").text
    urls = [u for u in re.findall(r"<loc>([^<]+)</loc>", xml) if not u.endswith(".pdf")]
    for url in urls:
        r = s.post(INSPECT, json={"inspectionUrl": url, "siteUrl": SITE}).json()
        res = r.get("inspectionResult", {}).get("indexStatusResult", {})
        if "error" in r:
            print(f"  {url}: ERROR {r['error'].get('message')}")
            continue
        print(f"  {res.get('verdict', '?'):8} {url}\n"
              f"           {res.get('coverageState', '-')}; last crawl {res.get('lastCrawlTime', '-')[:10]}; "
              f"canonical {res.get('googleCanonical', '-')}")

    end = datetime.date.today()
    start = end - datetime.timedelta(days=days)
    body = {"startDate": start.isoformat(), "endDate": end.isoformat(), "rowLimit": 25}
    for dim in ("query", "page"):
        rows = s.post(API + "/searchAnalytics/query", json={**body, "dimensions": [dim]}).json().get("rows", [])
        print(f"\n== Top {dim} ({start} to {end})")
        if not rows:
            print("  (no data yet)")
        for row in rows:
            print(f"  {row['clicks']:>4.0f} clicks {row['impressions']:>6.0f} impr  "
                  f"pos {row['position']:>5.1f}  {row['keys'][0]}")


if __name__ == "__main__":
    main()
