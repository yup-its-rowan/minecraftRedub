import random
from pathlib import Path

from redub.config import ALTERNATE_APP_TITLES, APP_TITLE


def pick_app_title(base_path: Path) -> str:
	savestate_path = base_path / "savestate.txt"
	if not savestate_path.exists():
		try:
			savestate_path.write_text("1", encoding="utf-8")
		except OSError:
			pass
		return APP_TITLE

	try:
		count = int(savestate_path.read_text(encoding="utf-8").strip())
	except (OSError, ValueError):
		# silently fail if not a number cause idk
		return APP_TITLE

	try:
		savestate_path.write_text(str(count + 1), encoding="utf-8")
	except OSError:
		pass
	if random.randint(0, 100) > 40:
		return APP_TITLE
	return random.choice(ALTERNATE_APP_TITLES)
