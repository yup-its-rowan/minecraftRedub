import json
from collections.abc import Iterable
from pathlib import Path


def selection_file_path(index_path: Path) -> Path:
	return index_path.with_name(index_path.stem + ".selection.json") #in future we should probably make a different ending than selection.json, maybe a validator in the file? idk


def load_selection_state(index_path: Path, known_paths: set[str]) -> tuple[set[str], bool]:
	try:
		data = json.loads(selection_file_path(index_path).read_text(encoding="utf-8"))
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


def save_selection_state(index_path: Path, selected_paths: Iterable[str], hide_repeat_sounds: bool) -> None:
	try:
		selection_file_path(index_path).write_text(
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
