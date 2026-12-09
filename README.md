# Blush Board: a personal job board

Entry-level marketing, brand, social, events, product marketing and APM roles that are **remote (US)** or in **Portland / Oregon**.
A crawler refreshes `site/jobs.json` every 12 hours, and `site/index.html` shows it in a baby-pink job table.

```
crawler/crawl.py      the crawler (Python standard library only, no installs)
crawler/config.json   job titles, filters and company career boards to scan; edit this to tune results
site/index.html       the job board page
site/jobs.json        the latest crawl (written by the crawler)
.github/workflows/    runs the crawler every 12 hours and publishes the site to GitHub Pages
```

## Sources

| Source | How | Key needed |
|---|---|---|
| Y Combinator jobs (marketing + product, incl. remote) | public job pages | no |
| Company career boards: Greenhouse, Lever, Ashby (consumer brands, YC and a16z/speedrun portfolio companies) | public ATS APIs | no |
| Nike, Intel (Workday) | public career-site API | no |
| Remotive, Remote OK, Himalayas, Jobicy, Working Nomads, We Work Remotely, Arbeitnow | public APIs / RSS | no |
| **LinkedIn, Indeed, ZipRecruiter, Glassdoor** | Google for Jobs via [JSearch](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch) | `JSEARCH_API_KEY` |
| Adzuna (big US aggregator, strong for Portland) | [developer.adzuna.com](https://developer.adzuna.com/) | `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` |

LinkedIn, Indeed and ZipRecruiter block direct scraping and forbid it in their terms, so the crawler reaches their
listings through JSearch (Google for Jobs). Add the keys and they show up automatically. Portland/Oregon roles come mostly from JSearch and Adzuna,
so add at least the free Adzuna key.

## Publish it free on GitHub Pages (refreshes every 12 hours)

1. Create a free account at github.com, then a **new public repository** (e.g. `job-board`).
2. On the repo page choose **Add file → Upload files** and drag in everything inside this folder
   (including the `.github` folder; if your browser hides it, install GitHub Desktop and publish the folder from there).
3. Repo **Settings → Pages → Build and deployment → Source: GitHub Actions**.
4. Optional keys: **Settings → Secrets and variables → Actions → New repository secret**:
   `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `JSEARCH_API_KEY`.
5. **Actions → Crawl jobs and publish site → Run workflow** for the first run.
   The site appears at `https://<your-username>.github.io/job-board/` and refreshes itself every 12 hours.

## Run locally

```powershell
python crawler/crawl.py
python -m http.server 8765 --directory site
```
Then open http://localhost:8765.
