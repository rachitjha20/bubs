# Dev's Laravel pack

Read this only in a Laravel project (an artisan file at the top, laravel/framework in composer.json).
Checked against the Laravel 13 docs in December 2026; trust the project's own composer.lock over this.

## Versions (what models get out of date)
- Laravel 13 is current (March 2026): PHP 8.3 or newer. Laravel 12 needs PHP 8.2, gets bug fixes until
  August 2026 and security fixes until February 2027. Laravel 11 is out of security support since March
  2026: say so if a project is on 11 or older, and upgrade one major version at a time.
- Each major gets 18 months of bug fixes and 2 years of security fixes.
- Laravel 11 and later use the slim layout: middleware, routing and exception handling are set up in
  bootstrap/app.php, and there is no HTTP Kernel or Console Kernel class. Schedules go in routes/console.php.
  Don't add the old files back to a new-style app.
- 13 adds PHP attributes for controllers and jobs (Middleware, Authorize, Tries, Backoff, Timeout), a
  first-party AI SDK, JSON:API resources and the PreventRequestForgery middleware. Use them only if the
  project is on 13.
- Laravel Boost gives coding agents Laravel guidelines and tools. Suggest it; installing it is the
  user's call.

## House rules of the framework
- Generate files with artisan's make commands so names, namespaces and folders follow convention.
- Validation in Form Request classes, authorization in Policies, not inside controllers. Controllers stay
  thin; reusable work goes in actions or service classes.
- Read settings with config(), never env(), outside the config folder: after config caching in
  production, env() returns null. New settings get a config key plus an entry in the example environment
  file, never a real secret in the repository.
- Mass assignment: list the fillable fields on each model; never pass the whole request (validated()
  only).
- Every schema change is a new migration; never edit one that has run in production.
- Output in Blade with the escaping braces; the raw form only for trusted, already-clean HTML.

## Traps that cost the most
- N+1 queries: eager-load with with() and turn on Model::preventLazyLoading() outside production so lazy
  loads throw in tests.
- Money in decimal columns read as strings or integer cents, never floats.
- Dates: store UTC (the app timezone setting), convert for display; use Carbon's immutable dates.
- Jobs: queued work must be safe to run twice; set tries and backoff; dispatch after the database
  commit when the job reads what you just wrote (afterCommit).
- Route model binding plus a Policy check on every object a user can name by id.

## Before you hand back
- Run the test suite the project uses (Pest or PHPUnit) with RefreshDatabase on a test database, and
  Pint for formatting; Larastan if it's installed.
- Run the migrations up and back down once on a fresh database.
- Clear caches you touched (config, route, view) when testing locally, and say which you cleared.
