---
name: open
description: Open a project in Inferra, the local viewer for what image models find in pictures, starting Inferra when it is not running. Use when the person says "open this project in Inferra", "open it in Inferra", "open <name> in Inferra" or "show <name> in Inferra", or when another skill hands over the path of an Inferra hand-over folder to show.
---

# Open a project in Inferra

The helper runs Inferra's own `inferra open` command, which finds the project, brings a hand-over folder's project
up to date, starts Inferra in a window of its own when it is not running, and opens the project's page in a new
browser tab. Run the helper as

```
uv run --no-project "${CLAUDE_PLUGIN_ROOT}/scripts/inferra_plugin.py" <command>
```

## Steps

1. **Ready?** Run `uv --version`, then the helper's `check`. When uv fails, or the answer has `needs_setup` true,
   run this plugin's setup skill first.
2. **What to open.**
   - A path or a name the person gave, or a path another skill handed over: use it as given.
   - "This project" in the folder of a research project: first make its export current as the export skill does
     (its steps 2 to 4) and open the hand-over folder the exporter returned. When no exporter is available, open
     the session's folder.
3. **Open.** Run `open "<path or name>"`, adding `--port <port>` only when the person names another port.
4. **Tell the person,** in plain words, from the answer's `outcome`:

| Outcome | What to say or do |
|---|---|
| `opened` | Which project is shown (`name`); whether Inferra was started (`started` true) or already running; whether the project was `created`, `updated` or `unchanged` (`update`; null when it was opened by name or folder); every warning. |
| `needs_choice` | List the `choices` and ask which one; then run `open` again with the chosen folder or project id. |
| `needs_restart` | Name both folders: the running Inferra uses `running_data`, the project belongs to `data`. Say that closing the running Inferra's window stops any run in progress, and run `open` again once the person says it is closed. |
| `refused` | Give the `reason` word for word. |
| `export_not_ready` | The export in `folder` is not complete; export the project again. |
| `not_found` | Nothing matched; give the `names` Inferra lists, and both folders when `running_data` is there. |
| `old_inferra` | An older Inferra runs on the port; ask the person to close its window, then try again. |
| `port_busy`, `port_taken`, `busy` | Give the `reason`, which says what holds the port or what to wait for. |
| `not_running` | Inferra cannot be started by the command on this system; give the `command` that starts it. |
| `not_installed` | Run the setup skill, then try again. |
| `failed` | Give the `reason`. |

The plugin runs no program other than `inferra` and uv, and never writes in a research project's folders, its
artifacts or a hand-over folder.
