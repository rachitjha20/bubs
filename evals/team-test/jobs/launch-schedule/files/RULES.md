# Launch planning rules

We have 7 working weeks, numbered 1 to 7. The people are in people.csv and the work in tasks.csv.

1. **One person, one week.** Each task is done by one person, inside one week. A person can do several tasks in
   the same week if their hours add up to no more than their `hours_per_week`.
2. **Skills.** The person must have the task's skill.
3. **Leave.** Nobody works in a week listed in their `on_leave_weeks`.
4. **Order.** A task can only start in a week after every task it depends on has finished, so each dependency
   must be in an earlier week, not the same one. A task whose dependency isn't scheduled can't be scheduled.
5. **Four eyes.** The QA pass (T7) must not be done by the person who built the landing page (T6).
6. **Launch.** T18 Launch must be in week 7 or earlier, and after (in a later week than) every other task we
   schedule, optional ones included.
7. **Budget.** All scheduled tasks together may cost at most INR 3,60,000.
8. **Must-haves.** Every task with `required` = yes must be scheduled.
9. **Value.** Of the plans that keep every rule, we want the one whose optional tasks add up to the most `value`.
