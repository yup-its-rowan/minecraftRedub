# Contributing

Feel free to contribute as you like, I'm so open to added features, as long as they don't eclipse the central point of the project (ex. more UI themes would be great, but a browser for user-created UI themes is out of scope). I will keep an eye on PRs, so feel free to go ham.

## Development setup

```bash
git clone [your repository URL]
cd minecraftRedub
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
```

Then follow the **Setup** section in [README.md](README.md) to add `29.json` and the `objects/` folder.

## Code style

- The code is indented with tabs. `.editorconfig` sets this up for most editors.
- Run `ruff check .` before submitting. `ruff format .` will format the code, but run it in its own commit so the style changes don't get mixed into real ones.
- I don't particularly care as long as changes are readable

## Submitting changes

To submit a change, create a branch and make a PR in as small a scale as possible and list what purpose it serves.

## Reporting bugs

If there are bugs, just let me know what OS you are using and the situation around creating the bug as best you remember it. I'll try to see if I can reproduce it and will follow up.
