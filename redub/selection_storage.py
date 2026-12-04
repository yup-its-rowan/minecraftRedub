import json
import shutil
from collections.abc import Iterable
from pathlib import Path


def selection_file_path(project_dir: Path, index_path: Path) -> Path:
	return project_dir / f"{index_path.stem}.selection.json"


def seed_selection_file(selection_path: Path) -> None:
	if selection_path.exists():
		return
	others = [
		path
		for path in selection_path.parent.glob("*.selection.json")
		if path != selection_path and not path.name.startswith("bundle.")
	]
	if others:
		try:
			shutil.copyfile(max(others, key=lambda path: path.stat().st_mtime), selection_path)
		except OSError:
			pass


def load_selection_state(selection_path: Path, known_paths: set[str]) -> tuple[set[str], bool]:
	try:
		data = json.loads(selection_path.read_text(encoding="utf-8"))
	except (OSError, ValueError):
		return set(known_paths), False

	if not isinstance(data, dict):
		return set(known_paths), False

	selected_raw = data.get("selected_paths")
	if isinstance(selected_raw, list):
		selected = {path for path in selected_raw if isinstance(path, str)} & known_paths
	else:
		selected = set(known_paths)
	return selected, bool(data.get("hide_repeat_sounds", False))


def save_selection_state(selection_path: Path, selected_paths: Iterable[str], hide_repeat_sounds: bool) -> None:
	try:
		selection_path.write_text(
			json.dumps(
				{
					"selected_paths": sorted(selected_paths),
					"hide_repeat_sounds": bool(hide_repeat_sounds),
				},
				indent=2, #idk what this is about but it looks alr so whatev
			),
			encoding="utf-8",
		)
	except OSError:
		pass
