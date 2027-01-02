# Scheduled jobs

A job is a request in your own words that Bubs starts by itself at the times you pick: "every weekday at 08:00,
read yesterday's orders and write a short sales report". Make them on the Jobs page of Bubs Desktop or the web
app (or with the API, see [API.md](API.md)). The code is `bubs_core/jobs.py`.

## Where and when they run

- On your computer, with your own AI key and settings, only while the Bubs app is open (Bubs Desktop's engine,
  `bubs-app serve`, or the service). Nothing is hosted.
- Clock times are your computer's local time. "Every few hours" counts from when the job was made.
- One run at a time, as always. A job that comes due while another run is going waits up to 30 minutes, then
  that time is skipped.
- A job's run is a normal run: it uses the job's project (folder, permissions, knowledge) if it has one, and
  anything that asks for your yes still waits for you (and is refused after ten minutes if nobody answers).

## Money

- Every job has its own limit per run, in dollars at Bubs' prices (up to $50). While a job's run goes, the lower
  of that and your setting "cost limit per run" applies. A job may also have a limit per calendar month: a time
  is skipped when this month's spending plus one more run's limit would go over it.
- A limit needs a price for every AI the run may call; without one, the job doesn't start and says so.
- When every AI Bubs would call runs on your computer (the offline demo model, Ollama, LM Studio), nothing is
  billed, and the limit is kept for when you switch to a paid AI.

## What happens when something goes wrong

- **Bubs was closed at the time:** that time is *missed*, and the page says so. Opening Bubs never starts a job
  because of time that went by. If you tick "run it once when Bubs opens", it runs once (however many times
  were missed), two minutes after Bubs opens, and the page shows when.
- **Bubs closed during a job's run:** the run is marked interrupted at the next start, like any run, and is
  never rerun by itself. Retry it from the run if you want.
- **Three failures in a row** (it couldn't start, or its run failed): Bubs turns the job off and says why.
  Turn it back on once it's fixed.
- **Pause all jobs** stops every job at once; times that pass while paused are skipped.
