# Launch planning rules

We have 7 working weeks, numbered 1 to 7. The people are in people.csv and the work in tasks.csv.

1. **People and weeks.** Each task is done inside one week. A task with `people_needed` = 1 is done by one
   person. A task with `people_needed` = 2 is done by two different people in the same week, and each of
   them spends the task's full `hours` on it.
2. **Hours.** A person can work on several tasks in one week if their hours add up to no more than their
   `hours_per_week`, and on at most 2 tasks in any one week.
3. **Skills.** Everyone working on a task must have its skill.
4. **Leave.** Nobody works in a week listed in their `on_leave_weeks`.
5. **Order.** Every task a task depends on must be in an earlier week, not the same one. A task whose
   dependency isn't scheduled can't be scheduled.
6. **Four eyes.** Nobody may do the QA pass (T10) or the security review (T11) on work they built: the
   person doing T10 must not have worked on T7, T8 or T9, and the person doing T11 must not have worked on T7.
7. **Launch.** T28 Launch must be in week 7 or earlier, and after (in a later week than) every other task we
   schedule, optional ones included.
8. **Budget.** All scheduled tasks together may cost at most INR 6,60,000. A two-person task costs its
   `cost_inr` once.
9. **Must-haves.** Every task with `required` = yes must be scheduled.
10. **Value.** Of the plans that keep every rule, we want the one whose optional tasks add up to the most
    `value`.
