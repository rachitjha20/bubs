# Pipeline's release pack

Read this for a deploy, a release, a rollback or an incident. Load words: deploy, deployment, release,
releases, rollback, incident, outage, downtime, hotfix.

## Before a deploy
- What changes, who is affected, migrations and whether they can be undone, settings and secrets that
  must exist on the target, a backup taken and checked, and the time with the least traffic.
- Decide the rollback trigger before you start: an error rate, a failed health check, a broken key
  journey (sign in, order, pay). Write the rollback steps and test them on staging.

## During and after
- Deploy, then check the health endpoint, the logs and one real journey on the live site. Watch for 15 to
  30 minutes before calling it done. If a trigger fires, roll back first and investigate after.

## Incidents
- Severity by impact: everyone down or data at risk, a core flow broken, a workaround exists, cosmetic.
- First stop the harm (roll back, turn the feature off, scale up), then find the cause. Post updates at
  a set interval: what's affected, what's being done, the next update time. No guesses in public.
- Afterwards, a blameless note: what happened, impact, timeline, root cause, what will prevent it,
  each fix with an owner and date.

Some rules adapted from Anthropic's knowledge-work plugins (Apache-2.0).
