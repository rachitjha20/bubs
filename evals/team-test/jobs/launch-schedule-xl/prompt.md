We're launching our app and I need the launch plan. The rules we agreed are in RULES.md; the team is in
people.csv and the work in tasks.csv (all attached). Choose which optional tasks to do and schedule
everything: who does each task and in which week. The plan must keep every rule, and it should get us as
much value from the optional tasks as the rules allow. Show your reasoning briefly, then check the plan
against each rule before you give it to me.

End your answer with one JSON block in this exact shape (a two-person task lists both owners):

```json
{"schedule": [{"task": "T1", "week": 1, "owners": ["Asha"]}], "total_cost": 0, "optional_value": 0}
```
