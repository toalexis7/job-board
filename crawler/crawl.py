"""Job board crawler: pulls marketing / brand / product roles from many boards,
keeps remote (US) and Portland/Oregon jobs, and writes site/jobs.json.

Run:  python crawler/crawl.py
Optional API keys (environment variables) unlock LinkedIn / Indeed / ZipRecruiter /
Glassdoor listings through Google for Jobs (JSearch) and Adzuna:
  JSEARCH_API_KEY   (rapidapi.com -> JSearch, free tier)
  ADZUNA_APP_ID, ADZUNA_APP_KEY  (developer.adzuna.com, free)
Standard library only, so it runs anywhere Python 3.9+ is installed.
"""
import concurrent.futures as cf
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "crawler" / "config.json").read_text(encoding="utf-8-sig"))
OUT = ROOT / "site" / "jobs.json"
NOW = datetime.now(timezone.utc)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


# ---------------------------------------------------------------- http helpers
def fetch(url, data=None, headers=None, tries=3):
    h = {"User-Agent": UA, "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
         "Accept-Language": "en-US,en;q=0.9"}
    h.update(headers or {})
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        h["Content-Type"] = "application/json"
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=body, headers=h)
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and i < tries - 1:
                time.sleep(3 * (i + 1))
                continue
            raise
        except Exception:
            if i < tries - 1:
                time.sleep(2)
                continue
            raise


def fjson(url, data=None, headers=None):
    return json.loads(fetch(url, data, headers))


def iso(v):
    """Best-effort conversion of many date shapes to ISO-8601 (UTC)."""
    if v in (None, ""):
        return None
    try:
        if isinstance(v, (int, float)) or (isinstance(v, str) and v.isdigit()):
            n = float(v)
            if n > 1e12:
                n /= 1000
            return datetime.fromtimestamp(n, timezone.utc).isoformat()
        s = str(v).strip()
        m = re.match(r"posted (today|yesterday|(\d+)\+? days? ago)", s, re.I)
        if m:
            d = 0 if m.group(1).lower() == "today" else 1 if m.group(1).lower() == "yesterday" else int(m.group(2))
            return (NOW - timedelta(days=d)).isoformat()
        s = s.replace("Z", "+00:00")
        try:
            d = datetime.fromisoformat(s)
        except ValueError:
            d = datetime.fromisoformat(s[:19] if "T" in s else s[:10])
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc).isoformat()
    except Exception:
        try:
            from email.utils import parsedate_to_datetime
            return parsedate_to_datetime(str(v)).astimezone(timezone.utc).isoformat()
        except Exception:
            return None


def strip_tags(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def job(title, company, location, url, source, posted=None, salary=None, remote=None, desc=""):
    return {"title": strip_tags(title), "company": strip_tags(company) or "Unknown",
            "location": strip_tags(location) or ("Remote" if remote else ""),
            "url": url, "source": source, "posted": iso(posted), "salary": salary or "",
            "remote_hint": bool(remote), "desc": strip_tags(desc)[:600]}


# --------------------------------------------------------------------- sources
def src_remotive():
    out = []
    for cat in ("marketing", "product", "all-others"):
        d = fjson(f"https://remotive.com/api/remote-jobs?category={cat}")
        for j in d.get("jobs", []):
            out.append(job(j["title"], j["company_name"], "Remote · " + (j.get("candidate_required_location") or ""),
                           j["url"], "Remotive", j.get("publication_date"), j.get("salary"), True, j.get("description")))
    return out


def src_remoteok():
    out = []
    for tag in ("marketing", "social-media", "product"):
        d = fjson(f"https://remoteok.com/api?tag={tag}")
        for j in d[1:] if isinstance(d, list) else []:
            if not j.get("position"):
                continue
            sal = f"${j['salary_min']:,}–${j['salary_max']:,}" if j.get("salary_min") and j.get("salary_max") else ""
            out.append(job(j["position"], j.get("company"), "Remote · " + (j.get("location") or "Worldwide"),
                           j.get("url"), "Remote OK", j.get("date"), sal, True, j.get("description")))
    return out


def _himalayas_rows(d, out):
    for j in d.get("jobs", []):
        locs = ", ".join(j.get("locationRestrictions") or []) or "Worldwide"
        sal = ""
        if j.get("minSalary") and j.get("maxSalary"):
            sal = f"${int(j['minSalary']):,}–${int(j['maxSalary']):,}"
        out.append(job(j["title"], j.get("companyName"), "Remote · " + locs, j.get("applicationLink") or j.get("guid"),
                       "Himalayas", j.get("pubDate"), sal, True, j.get("excerpt")))


def src_himalayas():
    out = []
    _himalayas_rows(fjson("https://himalayas.app/jobs/api?limit=100"), out)
    for q in CFG["search_queries"]:
        for page in (1, 2):
            try:
                _himalayas_rows(fjson("https://himalayas.app/jobs/api/search?" + urllib.parse.urlencode(
                    {"q": q, "country": "US", "page": page})), out)
            except Exception as e:
                print(f"  himalayas '{q}': {e}", file=sys.stderr)
                break
            time.sleep(0.5)
    return out


def src_jobicy():
    out = []
    for tag in ("marketing", "brand", "social media", "content", "product manager", "events"):
        d = fjson("https://jobicy.com/api/v2/remote-jobs?" + urllib.parse.urlencode({"count": 100, "geo": "usa", "tag": tag}))
        for j in d.get("jobs", []):
            out.append(job(j["jobTitle"], j.get("companyName"), "Remote · " + (j.get("jobGeo") or "USA"), j["url"],
                           "Jobicy", j.get("pubDate"), "", True, j.get("jobExcerpt")))
    return out


def src_workingnomads():
    d = fjson("https://www.workingnomads.com/api/exposed_jobs/")
    return [job(j["title"], j.get("company_name"), "Remote · " + (j.get("location") or ""), j["url"], "Working Nomads",
                j.get("pub_date"), "", True, j.get("description")) for j in d]


def src_weworkremotely():
    out = []
    for cat in ("remote-sales-and-marketing-jobs", "remote-product-jobs"):
        x = fetch(f"https://weworkremotely.com/categories/{cat}.rss", headers={"Accept": "application/rss+xml"})
        for it in re.findall(r"<item>(.*?)</item>", x, re.S):
            g = lambda tag: (re.search(rf"<{tag}>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</{tag}>", it, re.S) or [None, ""])[1]
            title = html.unescape(g("title"))
            company, _, role = title.partition(": ")
            out.append(job(role or title, company if role else "", "Remote · " + (html.unescape(g("region")) or "Anywhere"),
                           g("link").strip(), "We Work Remotely", g("pubDate"), "", True, g("description")))
    return out


def src_arbeitnow():
    out = []
    for page in (1, 2, 3):
        d = fjson(f"https://www.arbeitnow.com/api/job-board-api?page={page}")
        for j in d.get("data", []):
            out.append(job(j["title"], j.get("company_name"), j.get("location") + (" · Remote" if j.get("remote") else ""),
                           j["url"], "Arbeitnow", j.get("created_at"), "", j.get("remote"), j.get("description")))
    return out


def src_yc():
    out = []
    for role in CFG["yc_roles"]:
        for suffix in ("", "/remote"):
            t = fetch(f"https://www.ycombinator.com/jobs/role/{role}{suffix}", headers={"Accept": "text/html"})
            m = re.search(r'data-page="([^"]+)"', t)
            if not m:
                continue
            d = json.loads(html.unescape(m.group(1)))
            for j in d["props"].get("jobPostings", []):
                loc = j.get("location") or ""
                out.append(job(j["title"], j.get("companyName"), loc, "https://www.ycombinator.com" + j["url"],
                               "Y Combinator", j.get("lastActive") or j.get("createdAt"), j.get("salaryRange"),
                               "remote" in loc.lower(), f"{j.get('minExperience', '')} {j.get('companyOneLiner', '')}"))
    return out


def src_workday():
    out = []
    for co in CFG["workday"]:
        for q in CFG["workday_searches"]:
            try:
                d = fjson(co["url"], {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": q})
            except Exception as e:
                print(f"  workday {co['company']} '{q}': {e}", file=sys.stderr)
                continue
            for j in d.get("jobPostings", []):
                out.append(job(j["title"], co["company"], j.get("locationsText", ""), co["site"] + j["externalPath"],
                               "Company site", j.get("postedOn"), "", "remote" in j.get("locationsText", "").lower()))
            time.sleep(1)
    return out


def _split(entry):
    """Config entries are "slug" or "slug|Display Name"."""
    slug, _, name = entry.partition("|")
    return slug, name or None


def _one_greenhouse(entry):
    slug, label = _split(entry)
    d = fjson(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
    name = d.get("meta", {}).get("name") if isinstance(d.get("meta"), dict) else None
    return [job(j["title"], label or name or slug.title(), (j.get("location") or {}).get("name", ""), j["absolute_url"],
                "Greenhouse", j.get("first_published") or j.get("updated_at")) for j in d.get("jobs", [])]


def _one_lever(entry):
    slug, label = _split(entry)
    d = fjson(f"https://api.lever.co/v0/postings/{slug}?mode=json")
    return [job(j["text"], label or slug.split(".")[0].title(), (j.get("categories") or {}).get("location", ""), j["hostedUrl"], "Lever",
                j.get("createdAt"), "", (j.get("workplaceType") == "remote")) for j in d]


def _one_ashby(entry):
    slug, label = _split(entry)
    d = fjson(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true")
    out = []
    for j in d.get("jobs", []):
        sal = (j.get("compensation") or {}).get("compensationTierSummary") or ""
        out.append(job(j["title"], label or d.get("organizationName") or slug.title(), j.get("location", ""), j["jobUrl"],
                       "Ashby", j.get("publishedAt"), sal,
                       j.get("isRemote") and (j.get("workplaceType") or "Remote") == "Remote"))
    return out


def src_ats():
    """Company career boards (Greenhouse, Lever, Ashby): consumer brands, YC and a16z/speedrun portfolio."""
    tasks = ([(_one_greenhouse, s) for s in CFG["greenhouse"]] + [(_one_lever, s) for s in CFG["lever"]]
             + [(_one_ashby, s) for s in CFG["ashby"]])
    out = []
    with cf.ThreadPoolExecutor(8) as ex:
        futs = {ex.submit(f, s): (f.__name__, s) for f, s in tasks}
        for fu in cf.as_completed(futs):
            try:
                out += fu.result()
            except Exception as e:
                print(f"  {futs[fu][0][5:]} '{futs[fu][1]}': {e}", file=sys.stderr)
    return out


def src_jsearch():
    """Google for Jobs via JSearch: covers LinkedIn, Indeed, ZipRecruiter, Glassdoor and more.

    The free plan has a small monthly quota, so each run spends only its share
    (jsearch_calls_per_month / 60 runs) and rotates through the query x location
    combos, covering all of them every few days."""
    key = os.environ.get("JSEARCH_API_KEY")
    if not key:
        return None
    combos = [(q, loc) for q in CFG["jsearch_queries"] for loc in CFG["jsearch_locations"]]
    per_run = max(1, CFG.get("jsearch_calls_per_month", 180) // 60)
    run_no = int(NOW.timestamp() // (12 * 3600))
    picks = [combos[(run_no * per_run + i) % len(combos)] for i in range(min(per_run, len(combos)))]
    out = []
    for q, loc in picks:
        print(f"  jsearch: '{q}' in {loc}", file=sys.stderr)
        params = urllib.parse.urlencode(
            {"query": f"{q} in {loc}", "page": 1, "num_pages": 1, "date_posted": "week", "country": "us"})
        d, last_err = None, None
        for path in ("search-v2", "search"):  # RapidAPI has served JSearch under both paths
            try:
                d = fjson(f"https://jsearch.p.rapidapi.com/{path}?{params}",
                          headers={"X-RapidAPI-Key": key, "X-RapidAPI-Host": "jsearch.p.rapidapi.com"})
                break
            except urllib.error.HTTPError as e:
                body = e.read()[:200].decode("utf-8", "replace")
                last_err = f"{path}: HTTP {e.code} {body}"
                print(f"  jsearch {last_err}", file=sys.stderr)
                if e.code != 404:
                    break
        if d is None:
            raise RuntimeError(last_err)
        data = d.get("data", [])
        if isinstance(data, dict):  # v2 nests results
            data = data.get("jobs") or data.get("data") or []
        if data:
            print(f"  jsearch fields: {sorted(data[0].keys())[:40]}", file=sys.stderr)
        for j in data:
            g = lambda *ks: next((j.get(k) for k in ks if j.get(k) not in (None, "")), "")
            title = g("job_title", "title")
            if not title:
                continue
            loc_s = ", ".join(x for x in (g("job_city", "city"), g("job_state", "state")) if x) or g("job_location", "location", "job_country") or ""
            remote = bool(g("job_is_remote", "is_remote"))
            sal = ""
            lo, hi = g("job_min_salary", "min_salary"), g("job_max_salary", "max_salary")
            if lo and hi:
                sal = f"${int(lo):,}–${int(hi):,}"
            out.append(job(title, g("employer_name", "company_name", "company"), str(loc_s) + (" · Remote" if remote else ""),
                           g("job_apply_link", "apply_link", "job_google_link", "url"), g("job_publisher", "publisher") or "Google Jobs",
                           g("job_posted_at_datetime_utc", "posted_at_datetime_utc", "job_posted_at_timestamp"), sal, remote,
                           g("job_description", "description")))
    return out


def src_adzuna():
    aid, akey = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
    if not (aid and akey):
        return None
    out = []
    for q in CFG["adzuna_queries"]:
        for where in ("Portland, Oregon", None):
            p = {"app_id": aid, "app_key": akey, "results_per_page": 50, "what": q, "max_days_old": 14,
                 "content-type": "application/json"}
            if where:
                p["where"] = where
            else:
                p["what_and"] = "remote"
            d = fjson("https://api.adzuna.com/v1/api/jobs/us/search/1?" + urllib.parse.urlencode(p))
            for j in d.get("results", []):
                sal = f"${int(j['salary_min']):,}–${int(j['salary_max']):,}" if j.get("salary_min") and j.get("salary_max") else ""
                out.append(job(j["title"], (j.get("company") or {}).get("display_name"),
                               (j.get("location") or {}).get("display_name", ""), j["redirect_url"], "Adzuna",
                               j.get("created"), sal, "remote" in j.get("title", "").lower(), j.get("description")))
    return out


SOURCES = {"Y Combinator": src_yc, "Company boards (Greenhouse/Lever/Ashby)": src_ats, "Workday (Nike, Columbia, Portland employers)": src_workday,
           "Remotive": src_remotive, "Remote OK": src_remoteok, "Himalayas": src_himalayas, "Jobicy": src_jobicy,
           "Working Nomads": src_workingnomads, "We Work Remotely": src_weworkremotely,
           "Arbeitnow": src_arbeitnow, "JSearch (LinkedIn/Indeed/ZipRecruiter/Glassdoor)": src_jsearch, "Adzuna": src_adzuna}


# ------------------------------------------------------------------- filtering
def words_re(ws):
    return re.compile(r"(?<![a-z])(" + "|".join(re.escape(w.strip()) for w in ws) + r")(?![a-z])", re.I)


TARGET = words_re(CFG["target_titles"])
MKT = words_re(CFG["marketing_words"])
SENIOR = words_re(CFG["senior_words"])
OREGON = re.compile("|".join(re.escape(w) for w in CFG["oregon_words"]), re.I)
NON_US = words_re(CFG["non_us_words"])
NOT_MKT = re.compile(r"engineer|developer|scientist|designer|data |analytics engineer|counsel|attorney|recruit|"
                     r"account executive|sales development|\bsdr\b|\bbdr\b|nurse|driver|technician|accountant", re.I)
ENTRY = re.compile(r"\b(entry[- ]level|new grad|graduate|junior|jr\.?|associate|coordinator|assistant|0-2 years|1-2 years|0-1 years|i)\b", re.I)
MANAGER_OK = re.compile(r"\b(associate|assistant|junior|jr\.?)\b[^,]*\bmanager\b|social media manager|community manager|manager,? i\b|product manager i\b|apm\b", re.I)

CATS = [("Brand", r"brand"), ("Product marketing", r"product marketing|go-to-market|gtm"),
        ("Product management", r"product manager|\bapm\b|product associate"),
        ("Social & content", r"social|content|influencer|community|creator|copy"),
        ("Events & experiential", r"event|experiential|field marketing|activation"),
        ("Accounts & client services", r"account|client"),
        ("Communications & PR", r"communications|\bpr\b|public relations|press"),
        ("Marketing", r".")]


def classify(title):
    for name, pat in CATS:
        if re.search(pat, title, re.I):
            return name
    return "Marketing"


def keep(j):
    t = j["title"]
    if not t or not j.get("url") or NOT_MKT.search(t):
        return None
    target = bool(TARGET.search(t))
    if not target:
        if not MKT.search(t) or SENIOR.search(t):
            return None
        if re.search(r"\bmanager\b", t, re.I) and not MANAGER_OK.search(t):
            return None
        if not ENTRY.search(t):
            # generic marketing title with no level signal: keep only "specialist"/"coordinator"-style ICs
            if not re.search(r"specialist|strategist|coordinator|associate|assistant|analyst|creator|writer|generalist", t, re.I):
                return None
    elif SENIOR.search(t) and not re.search(r"associate|coordinator|assistant", t, re.I):
        return None
    loc = j["location"] or ""
    oregon = bool(OREGON.search(loc))
    remote = j["remote_hint"] or bool(re.search(r"remote|anywhere|work from home|wfh|distributed", loc, re.I))
    if remote and not oregon:
        # US-friendly remote only: drop listings restricted to other countries
        us_ok = re.search(r"\b(us|usa|u\.s\.|united states|americas|north america|worldwide|anywhere)\b", loc, re.I)
        if NON_US.search(loc) and not us_ok:
            return None
        cc = re.findall(r"remote \(([A-Z]{2})\)", loc, re.I)  # YC style "Remote (IN)"
        if cc and "US" not in [c.upper() for c in cc]:
            return None
    if not (oregon or remote):
        return None
    j["oregon"], j["remote"] = oregon, remote
    if remote and not re.search(r"remote", loc, re.I):
        j["location"] = (loc + " · Remote").strip(" ·")
    j["category"] = classify(t)
    j["entry"] = bool(ENTRY.search(t) or re.search(r"new grad|entry|0-2|1-2 years|any \(new grads ok\)", j["desc"], re.I))
    j["match"] = "Target title" if target else "Marketing"
    return j


def norm_key(j):
    k = re.sub(r"[^a-z0-9]+", " ", (j["title"] + "|" + j["company"]).lower()).strip()
    return hashlib.sha1(k.encode()).hexdigest()[:12]


# ------------------------------------------------------------------------ main
def main():
    prev = {}
    if OUT.exists():
        try:
            prev = {j["id"]: j for j in json.loads(OUT.read_text(encoding="utf-8")).get("jobs", [])}
        except Exception:
            pass
    raw, report = [], []
    with cf.ThreadPoolExecutor(6) as ex:
        futs = {ex.submit(fn): name for name, fn in SOURCES.items()}
        for fu in cf.as_completed(futs):
            name = futs[fu]
            try:
                res = fu.result()
                if res is None:
                    report.append({"source": name, "status": "needs API key", "fetched": 0})
                    continue
                raw += res
                report.append({"source": name, "status": "ok", "fetched": len(res)})
            except Exception as e:
                report.append({"source": name, "status": f"error: {e}"[:120], "fetched": 0})
            print(f"{name}: {report[-1]}")

    jobs = {}
    for j in raw:
        k = keep(j)
        if not k:
            continue
        k["id"] = norm_key(k)
        if k["id"] in jobs:  # duplicate across boards: keep the earliest posted date, remember extra sources
            ex_ = jobs[k["id"]]
            if k["source"] not in ex_["sources"]:
                ex_["sources"].append(k["source"])
            continue
        k["sources"] = [k["source"]]
        jobs[k["id"]] = k

    now_s = NOW.isoformat()
    for k in jobs.values():
        p = prev.get(k["id"])
        k["first_seen"] = p["first_seen"] if p else now_s
        k["posted"] = k["posted"] or k["first_seen"]
        k["last_seen"] = now_s
        k.pop("remote_hint", None)
    # keep jobs seen in the last 3 days even if their source hiccupped this run
    cutoff = NOW - timedelta(days=3)
    for pid, p in prev.items():
        if pid not in jobs and datetime.fromisoformat(p.get("last_seen", p["first_seen"])) > cutoff:
            p = keep(dict(p, remote_hint=p.get("remote", False)))  # re-check against today's filters
            if p:
                p.pop("remote_hint", None)
                jobs[pid] = p

    old = NOW - timedelta(days=CFG["keep_days"])
    final = [j for j in jobs.values() if datetime.fromisoformat(j["posted"]) > old]
    final.sort(key=lambda j: j["posted"], reverse=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"updated": now_s, "sources": sorted(report, key=lambda r: r["source"]),
                               "count": len(final), "jobs": final}, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"\nKept {len(final)} of {len(raw)} raw listings -> {OUT}")


if __name__ == "__main__":
    main()
