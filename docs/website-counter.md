# Website visit and download counts

The website (bubs.getarq.in) counts two things. The Bubs plugin, app and Desktop count nothing and send
nothing. What visitors are told is on the website privacy page, `site/privacy/index.html`: keep the two in step.

## Visits

Cloudflare Web Analytics, set up by hand for the site bubs.getarq.in (automatic setup off), and the
Pages project's own Web Analytics switch left off, so the beacon isn't added twice. Every page carries the
snippet just before `</body>` (a test checks there is exactly one). The site sends no
Content-Security-Policy header, so the script can load and report. If one is added later, it must allow
`static.cloudflareinsights.com` (script) and `cloudflareinsights.com` (connect).

See the numbers in the dashboard: Analytics & Logs, Web Analytics, then the site.

## Download clicks

- `site/count.js` listens for clicks on links to `/releases/download/`, works out the system, the kind of
  file and the version from the file name, and sends them with `navigator.sendBeacon` to `/api/dl`. It never
  delays or cancels the click. It does nothing when the browser sends Global Privacy Control or Do Not Track.
  Every page with a release download link must load it (a test checks).
- `functions/api/dl.js` (a Cloudflare Pages Function) checks the Origin, the values and the size, then adds 1
  to that day's row in D1. It reads no IP address, cookie, browser string or referrer. A day's total for one
  combination stops at 2,000. It always answers 204, even when the database is missing or down.
- Only `/api/*` runs the function. Every other request is a free static request.

### One-time setup in Cloudflare

1. Create a D1 database named `bubs-downloads`.
2. Create the table:

   ```sql
   CREATE TABLE downloads (
     day TEXT NOT NULL, system TEXT NOT NULL, kind TEXT NOT NULL, version TEXT NOT NULL,
     n INTEGER NOT NULL DEFAULT 0,
     PRIMARY KEY (day, system, kind, version)
   );
   ```
3. In the `bubs` Pages project, Settings, Bindings: add a D1 binding named `DL` to `bubs-downloads`
   (production). Until the binding exists the counter answers 204 and stores nothing.

### Seeing the numbers

Dashboard: Storage & Databases, D1, `bubs-downloads`, Console. For example:

```sql
-- downloads per system over the last 30 days
SELECT system, kind, SUM(n) AS clicks FROM downloads
WHERE day >= date('now', '-30 days') GROUP BY system, kind ORDER BY clicks DESC;

-- per day
SELECT day, SUM(n) AS clicks FROM downloads GROUP BY day ORDER BY day DESC LIMIT 30;
```

Clicks are not finished downloads. GitHub's own count per release file is in the API:
`gh api repos/rachitjha20/bubs/releases --jq '.[] | .tag_name as $t | .assets[] | [$t, .name, .download_count] | @tsv'`.

### Keeping it

The privacy page promises rows are deleted after two years:

```sql
DELETE FROM downloads WHERE day < date('now', '-2 years');
```

### Cost

On the Workers Free plan, Pages Function requests share the account's 100,000 a day, and D1 allows 100,000
rows written a day. Past those the counter stops counting until midnight UTC; the site and the downloads keep
working (the project fails open) and nothing is charged. On Workers Paid the counter's use is inside the
included amounts unless the site gets millions of clicks a month.
