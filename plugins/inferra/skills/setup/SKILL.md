---
name: setup
description: Set up the Inferra plugin. Checks that uv is installed, that Inferra's root folder is named by the INFERRA_DIR key, and that the `inferra` command is installed, and fixes each on the person's yes. Use when the person says "set up the Inferra plugin", or when the open or export skill finds that INFERRA_DIR is missing or the `inferra` command is not found.
---

# Set up the Inferra plugin

Inferra keeps its projects in `<root>/data` and its models in `<root>/models`. The key `INFERRA_DIR` in the
settings file `~/.env_claude` names that root folder; without it the plugin uses `~/.inferra`, the folder Inferra
uses when it is started with no options. The plugin also needs the `inferra` command.

Run the plugin's helper as

```
uv run --no-project "${CLAUDE_PLUGIN_ROOT}/scripts/inferra_plugin.py" <command>
```

Each run prints one line of JSON. Only the helper opens the settings file, which also holds other programs' secrets:
never read it, show it or quote it yourself.

## Steps

1. **uv.** Run `uv --version`. When it fails, tell the person that the plugin needs uv, give its installation page,
   https://docs.astral.sh/uv/getting-started/installation/, and stop.
2. **What is set.** Run the helper's `check`. Its answer has `inferra_dir` (the root folder), `inferra_dir_from`
   (`environment`, `settings file` or `default`), `older_key` (the value of an older `INFERRA_DATA_DIR` line, or
   null), `exporter_skill` and `inferra_command` (the command's path, or null).
3. **The root folder,** only when `inferra_dir_from` is `default`:
   - With an `older_key`, tell the person that the settings file names Inferra's folder `<older_key>` under the
     older name `INFERRA_DATA_DIR`, and ask whether to rename that line to `INFERRA_DIR`. Say that the value stays as
     it is, and that a copy of the file is kept as `~/.env_claude.inferra-backup`. The copy holds everything the
     settings file holds, other programs' secrets included, so offer the rename without a copy as well. On yes, run
     `rename-key`; on yes without a copy, run `rename-key --no-backup`.
   - Without one, ask where Inferra's root folder should be, suggesting `~/.inferra`. On yes, run
     `set-root "<folder>"` with the full path; it makes the folder and adds the line.
   - Report the key and the folder from the answer. When its `backup` is not null, give that full path as the place
     where the copy lies. An answer with `ok` false gives its `reason`; pass it on and change nothing else.
   - When the person declines, write nothing and go on with the default folder.
4. **The `inferra` command,** only when `inferra_command` is null. Offer to install it with uv, and run the command
   only on the person's yes:
   - from the person's clone of the Inferra repository: `uv tool install --editable "<clone>[models,onnx]"`. Such a
     command runs whichever branch the clone has checked out, so before the install run
     `git -C "<clone>" branch --show-current`. When the answer is not `main`, tell the person which branch the
     `inferra` command would run (no answer means the clone is on no branch) and install only on their yes to that.
     Never switch the clone's branch yourself;
   - without a clone: `uv tool install "inferra[models,onnx] @ git+https://github.com/ekmungi/inferra"`.

   Say that the first install downloads PyTorch, which takes some minutes and a few gigabytes. Then run `check`
   again and say where the command is.
5. Tell the person in one or two sentences what is now set, and go back to the skill that asked for the setup.
