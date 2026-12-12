---
name: export
description: Export a research project to Inferra. Hands over to the exporter, the skill that writes the project's Inferra hand-over folder, then makes or updates the Inferra project from that folder. Use when the person says "export this project to Inferra", or gives the path of an Inferra hand-over folder to bring into Inferra.
---

# Export a research project to Inferra

The exporter is another plugin's skill: it writes a research project's pictures, ground truth and models into a
hand-over folder, `<artifacts>/exports/inferra/` (or `<artifacts>/exports/<target>/inferra/` for a project with
several targets), as Inferra's export contract describes. This skill never does the exporter's work. Run the helper
as

```
uv run --no-project "${CLAUDE_PLUGIN_ROOT}/scripts/inferra_plugin.py" <command>
```

## Steps

1. **Ready?** Run `uv --version`, then the helper's `check`. When uv fails, or the answer has `needs_setup` true,
   run this plugin's setup skill first.
2. **Find the exporter.** It is the skill that `exporter_skill` in the answer names, from the key
   `INFERRA_EXPORTER_SKILL`. Without the key, it is the one skill of this session whose description says that it
   writes an Inferra hand-over folder for a research project. When there is none, or more than one, say so, say that
   the line `INFERRA_EXPORTER_SKILL=<plugin>:<skill>` in the settings file names the exporter, and offer to take the
   path of a hand-over folder instead.
3. **Hand over.** Start that skill by its name, and give it the research project (its folder, or the name the person
   used) and the target when the project has several. Never run the exporter's commands or read its code.
4. **The exporter's answer** is the hand-over folder's full path, its revision and whether it rebuilt the folder, or
   a refusal. Pass a refusal's reason on in plain words and stop.
5. **Update the Inferra project.** Run `update "<hand-over folder>"`. Report whether the project was `created`,
   `updated` or `unchanged`, the number of `pictures`, the `models` and every warning. An answer with `ok` false gives
   its `reason`; pass it on word for word. Stop here, and say that "open it in Inferra" shows the project.

A path of a hand-over folder given by the person skips steps 2 to 4.

The plugin runs no program other than `inferra` and uv, and never writes in a research project's folders, its
artifacts or a hand-over folder.
