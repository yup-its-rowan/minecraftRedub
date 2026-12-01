import json
from pathlib import Path


def bundle_file_paths(base_path: Path) -> list[Path]:
	return sorted(base_path.glob("bundle.*.selection.json"))


def bundle_name_from_file(bundle_path: Path) -> str:
	name = bundle_path.name.removeprefix("bundle.").removesuffix(".selection.json")
	return name.replace("_", " ").strip().title()


def load_bundle_definition(bundle_path: Path) -> dict[str, object]:
	try:
		data = json.loads(bundle_path.read_text(encoding="utf-8"))
	except (OSError, ValueError):
		return {}
	return data if isinstance(data, dict) else {}
