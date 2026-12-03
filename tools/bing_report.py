#!/usr/bin/env python3
"""Bing Webmaster Tools report for www.herwin.my.id: sitemaps, crawl stats,
crawl issues, index status of every URL in sitemap.xml, traffic, top queries
and pages, and inbound links.

The API key comes from Bing Webmaster Tools > Settings > API access. Keep it
out of the repo: put it in ~/.config/bing-webmaster/api_key (chmod 600) or in
the BING_WEBMASTER_API_KEY environment variable.

  python3 tools/bing_report.py              # full report
  python3 tools/bing_report.py --no-urls    # skip per-URL index check
  python3 tools/bing_report.py --submit-sitemap
"""
import argparse
import datetime
import os
import re
import sys

import requests
import requests.adapters

SITE = "https://www.herwin.my.id/"
API = "https://ssl.bing.com/webmaster/api.svc/json/"
KEY_FILE = os.path.expanduser("~/.config/bing-webmaster/api_key")


def api_key():
    key = os.environ.get("BING_WEBMASTER_API_KEY", "").strip()
    if not key and os.path.exists(KEY_FILE):
        key = open(KEY_FILE).read().strip()
    if not key:
        sys.exit(f"No API key: set BING_WEBMASTER_API_KEY or write it to {KEY_FILE}")
    return key


class Bing:
    def __init__(self, key):
        self.key = key
        self.s = requests.Session()
        retry = requests.adapters.Retry(total=4, backoff_factor=1, allowed_methods=None,
                                        status_forcelist=(429, 500, 502, 503, 504))
        self.s.mount("https://", requests.adapters.HTTPAdapter(max_retries=retry))

    def get(self, method, **params):
        r = self.s.get(API + method, params={"siteUrl": SITE, **params, "apikey": self.key}, timeout=30)
        if r.status_code != 200:
            return {"_error": f"HTTP {r.status_code}: {r.text[:200]}"}
        return r.json().get("d")

    def post(self, method, body):
        r = self.s.post(API + method, params={"apikey": self.key}, json=body, timeout=30)
        return r.status_code, r.text[:300]


def date(v):
    """Bing dates look like /Date(1733184000000-0800)/."""
    m = re.search(r"/Date\((-?\d+)", str(v or ""))
    if not m or int(m.group(1)) <= 0:
        return "-"
    return datetime.datetime.fromtimestamp(int(m.group(1)) / 1000, datetime.timezone.utc).strftime("%Y-%m-%d")


def section(title):
    print(f"\n=== {title} ===")


def error(d):
    if isinstance(d, dict) and "_error" in d:
        print("  error:", d["_error"])
        return True
    return False


CRAWL_ISSUES = {1: "Code301", 2: "Code302", 4: "Code4xx", 8: "Code5xx", 16: "BlockedByRobotsTxt",
                32: "ContainsMalware", 64: "ImportantUrlBlockedByRobotsTxt", 128: "DnsErrors",
                256: "TimeOutErrors"}


def issue_names(mask):
    return ",".join(n for b, n in CRAWL_ISSUES.items() if mask & b) or str(mask)


def sitemap_urls():
    xml = requests.get(SITE + "sitemap.xml", timeout=30).text
    return re.findall(r"<loc>([^<]+)</loc>", xml)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-urls", action="store_true", help="skip per-URL GetUrlInfo")
    ap.add_argument("--submit-sitemap", action="store_true", help="(re)submit sitemap.xml")
    a = ap.parse_args()
    b = Bing(api_key())

    section("Site")
    sites = b.get("GetUserSites")
    if error(sites):
        return
    for s in sites or []:
        mark = "*" if s.get("Url", "").rstrip("/") == SITE.rstrip("/") else " "
        print(f" {mark} {s.get('Url')}  verified={s.get('IsVerified')}")

    if a.submit_sitemap:
        section("Submit sitemap")
        print(" ", b.post("SubmitFeed", {"siteUrl": SITE, "feedUrl": SITE + "sitemap.xml"}))

    section("Sitemaps")
    feeds = b.get("GetFeeds")
    if not error(feeds):
        for f in feeds or []:
            print(f"  {f.get('Url')}  status={f.get('Status')}  urls={f.get('UrlCount')}"
                  f"  submitted={date(f.get('Submitted'))}  crawled={date(f.get('LastCrawled'))}")
        if not feeds:
            print("  (none; run with --submit-sitemap)")

    section("Crawl stats (last 7 entries)")
    cs = b.get("GetCrawlStats")
    if not error(cs):
        for c in (cs or [])[-7:]:
            print(f"  {date(c.get('Date'))}  crawled={c.get('CrawledPages')}  indexed={c.get('InIndex')}"
                  f"  errors={c.get('CrawlErrors')}  2xx={c.get('Code2xx')}  3xx={c.get('Code301', 0) + c.get('Code302', 0)}"
                  f"  4xx={c.get('Code4xx')}  5xx={c.get('Code5xx')}  blocked={c.get('BlockedByRobotsTxt')}")

    section("Crawl issues")
    ci = b.get("GetCrawlIssues")
    if not error(ci):
        for i in ci or []:
            print(f"  {i.get('HttpCode')}  {issue_names(i.get('Issues', 0))}  {i.get('Url')}")
        if not ci:
            print("  none")

    if not a.no_urls:
        section("Index status per sitemap URL")
        for u in sitemap_urls():
            info = b.get("GetUrlInfo", url=u)
            if isinstance(info, dict) and "_error" not in info:
                print(f"  http={info.get('HttpStatus')}  crawled={date(info.get('LastCrawledDate'))}"
                      f"  discovered={date(info.get('DiscoveryDate'))}  links_in={info.get('TotalChildUrlCount')}  {u}")
            else:
                print(f"  not known to Bing  {u}")

    section("Traffic (impressions / clicks per day, last 14)")
    rt = b.get("GetRankAndTrafficStats")
    if not error(rt):
        for r in (rt or [])[-14:]:
            print(f"  {date(r.get('Date'))}  impressions={r.get('Impressions')}  clicks={r.get('Clicks')}")
        if not rt:
            print("  no data yet")

    for method, label in (("GetQueryStats", "Top queries"), ("GetPageStats", "Top pages")):
        section(label)
        rows = b.get(method)
        if error(rows):
            continue
        agg = {}
        for r in rows or []:
            k = r.get("Query")
            v = agg.setdefault(k, [0, 0, []])
            v[0] += r.get("Impressions", 0)
            v[1] += r.get("Clicks", 0)
            v[2].append(r.get("AvgImpressionPosition", 0))
        for k, (imp, clk, pos) in sorted(agg.items(), key=lambda x: -x[1][0])[:20]:
            p = [x for x in pos if x and x > 0]
            print(f"  imp={imp:<5} clk={clk:<4} pos={(sum(p) / len(p)) if p else 0:5.1f}  {k}")
        if not agg:
            print("  no data yet")

    section("Inbound links")
    lc = b.get("GetLinkCounts", page=0)
    if not error(lc):
        links = (lc or {}).get("Links") or []
        for l in links[:20]:
            print(f"  {l.get('Count'):>4}  {l.get('Url')}")
        if not links:
            print("  none recorded")

    section("URL submission quota")
    q = b.get("GetUrlSubmissionQuota")
    if not error(q):
        print(f"  daily={q.get('DailyQuota')}  monthly={q.get('MonthlyQuota')}")


if __name__ == "__main__":
    main()
