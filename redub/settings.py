import json
from pathlib import Path


def load_settings(path: Path) -> dict:
	try:
		data = json.loads(path.read_text(encoding="utf-8"))
	except (OSError, ValueError):
		return {}
	return data if isinstance(data, dict) else {}


def save_settings(path: Path, settings: dict) -> None:
	try:
		path.write_text(json.dumps(settings, indent=2), encoding="utf-8")
	except OSError:
		pass  # try again later
