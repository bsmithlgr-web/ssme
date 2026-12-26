# Contributing

## Say what happened

The most useful help is a real task that failed. Open an issue with the words you gave SSME, what you expected, what it did, and `./ssme version`. Remove names, messages and file contents first: the folder `~/.ssme/evidence` holds what SSME saw.

## Change the code

```bash
./install.sh
./ssme run "Make expenses.xlsx on the Desktop: rent 900, food 320, transport 75, with a total"
```

- Python lives in `core/computer_use` (the loop and its rules), `runtime` (browser, files, server) and `agents` (models). The Mac application is Swift, in `app/slime_avatar`.
- No comments or docstrings in the code: names and small functions carry the meaning.
- No recipe for one application or one site. A change must help SSME reason about any window.
- Show one real run: the words you gave, what SSME did, and the result you opened yourself.
- Never weaken a rule of [SECURITY.md](SECURITY.md) to win a task.
