# Blush Board: my job board

## 👉 Open the site: **https://toalexis7.github.io/job-board/**

Bookmark that link. It works on your phone too. It's also pinned at the top right of this GitHub page under **About**.

Blush Board lists entry-level marketing, brand, social media, events, product marketing and associate product manager jobs that are **remote (US)** or in **Portland / Oregon**.

---

## Do I need to run anything?

**No.** GitHub runs the crawler **every 12 hours** (about 4–5 AM and 4–5 PM Pacific), saves the new job list and republishes the site. This happens even when your computer is off. Just open the link.

The time under "Updated" in the site's top-right corner shows when the last crawl ran.

---

## Using the site

- **Search** by job title or company.
- **Role chips** (Marketing, Brand, Social & content…) narrow the list to one kind of role.
- **Location** shows Remote + Oregon, Remote only, or Portland / Oregon only.
- **Posted within** shows jobs from the last 24 hours, 3 days, week or 2 weeks.
- **♥** saves a job. Tick **Saved** to see only saved jobs.
- **✓** marks a job as applied. Tick **Hide applied** to hide those jobs.
- **Apply** opens the job on the employer's site or the original job board.

Saved and applied marks live in the browser you use. They don't carry over between your phone and your computer.

---

## Refresh the jobs right now (optional)

**On the GitHub website:**
1. Go to **https://github.com/toalexis7/job-board/actions**
2. Click **Crawl jobs and publish site** on the left.
3. Click **Run workflow → Run workflow**.
4. Wait about 5–10 minutes, then reload the site.

**Or from a terminal:**
```bash
gh workflow run crawl.yml -R toalexis7/job-board
```

Each manual refresh uses 3 of the roughly 180 JSearch (LinkedIn/Indeed) searches you get per month, so don't run it constantly.

---

## Preview it on your own computer (optional)

This uses **VS Code with Git Bash**:

1. In VS Code, choose **File → Open Folder → `A:\CODING\job-board`**.
2. Choose **Terminal → New Terminal**, then pick **Git Bash** from the dropdown next to the **+**.
3. Run these one at a time:
   ```bash
   git pull                                        # get the latest version from GitHub
   python crawler/crawl.py                         # crawl jobs (takes 2–5 minutes)
   python -m http.server 8765 --directory site     # start a local preview
   ```
4. Open **http://localhost:8765** in your browser.
5. Press **Ctrl+C** in the terminal to stop it.

The local crawl skips LinkedIn/Indeed (JSearch), because that key is stored only on GitHub. Everything else is included.

---

## Change what jobs it looks for

Everything is set in **`crawler/config.json`**. Open it in VS Code.

| Setting | What it does |
|---|---|
| `target_titles` | Job titles that always count as a match, such as "marketing coordinator" |
| `marketing_words` | Words that make a title marketing-related |
| `senior_words` | Words that exclude a job, such as "senior" or "director" |
| `oregon_words` | Words that mark a job as Oregon, such as "portland" or "beaverton" |
| `jsearch_queries` / `jsearch_locations` | What to search on LinkedIn/Indeed/ZipRecruiter (via JSearch) |
| `jsearch_calls_per_month` | Your JSearch budget. Keep it at or below your RapidAPI plan's monthly limit |
| `greenhouse`, `lever`, `ashby`, `workday` | Company career pages to check. Write `slug` or `slug\|Company Name` |
| `keep_days` | Drop jobs older than this many days |

Then publish the change from Git Bash:
```bash
git add -A
git commit -m "Update job titles"
git push
```
Pushing makes GitHub re-crawl and republish the live site automatically within about 10 minutes.

If you edited files on github.com in the meantime, run `git pull` before you start editing in VS Code.

---

## Where the jobs come from

| Source | Notes |
|---|---|
| Y Combinator jobs | Marketing and product roles, including remote |
| Company career pages (Greenhouse, Lever, Ashby) | Consumer brands, YC and a16z/speedrun portfolio companies |
| Portland-area employers | Nike, Columbia Sportswear, Portland General Electric, State of Oregon, Oregon State University, CareOregon, Stoel Rives, Arc'teryx, Wieden+Kennedy, New Relic, LAIKA, Parametrix, onX and more |
| Remote job boards | Remotive, Remote OK, Himalayas, Jobicy, Working Nomads, We Work Remotely, Arbeitnow |
| **LinkedIn, Indeed, ZipRecruiter, Glassdoor** | Through **JSearch** (Google for Jobs). Needs the `JSEARCH_API_KEY` secret, which is already set up |

The site's footer lists every source and whether it worked on the last crawl.

---

## Secrets (API keys)

The JSearch key is stored as a **GitHub secret**, not in any file, so nobody can see it even though this repository is public.
To change it, go to **Settings → Secrets and variables → Actions → `JSEARCH_API_KEY` → Update**.

The crawler also supports Adzuna (`ADZUNA_APP_ID`, `ADZUNA_APP_KEY`), but Adzuna's free tier is only 25 test calls, so it's not set up.

---

## Files

```
crawler/crawl.py              the crawler (Python, no installs needed)
crawler/config.json           job titles, filters and companies, which is what you edit
site/index.html               the website
site/jobs.json                the latest job list (written by the crawler)
.github/workflows/crawl.yml   the 12-hour schedule that crawls and publishes the site
```

## If something breaks

- **The site shows old jobs:** open the **Actions** tab. A red ❌ next to a run means it failed. Click it to see the error, or start a new run with **Run workflow**.
- **LinkedIn/Indeed jobs stop appearing:** the JSearch monthly limit was probably reached. They come back next month, or you can lower `jsearch_calls_per_month`.
- **GitHub turns off the schedule:** GitHub pauses scheduled runs after 60 days with no activity in the repository. If that happens, the Actions tab shows a banner. Click **Enable workflow**, or push any small change.
