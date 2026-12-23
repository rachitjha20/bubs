# Your own roles

Bubs ships 31 roles. You can add your own: a pastry chef for a bakery, a compliance reviewer for your
sector, a writer who knows your brand. A custom role is one Markdown card in the `roles` folder of your
Bubs folder (`~/.bubs/roles/`, or `BUBS_HOME/roles/`). The Captain can then plan with it like any other
role, and its tasks run with your card as the role's instructions.

## Making one

```
python3 -m bubs_core roles new pastry-chef --emoji 🥐
```

writes `~/.bubs/roles/pastry-chef.md` (never over an existing file). Fill in the `<...>` parts:

```markdown
# 🥐 Pastry Chef

- **Does:** Plans the pastry menu and quantities from sales and season
- **When to invoke:** the goal is about pastries, the menu, seasonal specials or waste
- **Output:** a menu table with quantities and prices, and 3 lines of reasons
- **Model size:** small

You are 🥐 **Pastry Chef**. Read the sales and notes in your brief ...
```

- The file name is the role id: 2-40 lowercase letters, digits or `-`, starting with a letter.
- `Does` is required: the Captain chooses roles from it. `When to invoke` helps it choose well, and the
  offline planner matches the goal's words against both.
- `Model size` is `small`, `medium` (the default) or `large`; with `model_tiers` set, the role runs on that
  size's model (see TOKEN_OPTIMIZATION.md).
- Under the fields, write the instructions: what to do, what good work looks like, what to return. At
  most 8,000 characters, because the card is sent with every task the role does.

Then run `roles` (or press **Reload roles** on the web app's Team page). Your roles are marked "yours".

## What's refused

A card is skipped, with the reason shown by `roles`, `doctor` and the Team page, when its name isn't a
valid id, it uses a built-in role's id (custom roles can't replace a built-in one), it has no `Does` line
or no instructions, it's still the unfilled starter, it's over 8,000 characters, its model size isn't one
of the three, or it holds something that looks like a key or token. At most 30 custom roles are read.
A skipped card never stops Bubs from starting.

## Limits

- Team presets list built-in roles only. With a preset, the Captain plans with that preset's roles;
  without one, it plans with every role, yours included.
- Your card is your own instruction to the model, so it is sent as part of the prompt, like the built-in
  cards. Everything a task reads (files, tool output, other roles' work) is still sent as untrusted data.
- Custom roles live in your Bubs folder only: they are in `backup` only if you copy the folder yourself,
  and they aren't part of the skill package for ChatGPT or Claude.ai.
