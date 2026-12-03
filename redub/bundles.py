import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path


MUSIC_FOLDERS = ("minecraft/sounds/music/", "minecraft/sounds/records/")  # lame/hard to replace music stuff


@dataclass
class Bundle:
	name: str
	description: str = ""
	selected_paths: set[str] = field(default_factory=set)
	hide_repeat_sounds: bool = False
	path: Path | None = None  # Nada til a new bundle is saved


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


def load_bundle(bundle_path: Path) -> Bundle | None:
	data = load_bundle_definition(bundle_path)
	selected_raw = data.get("selected_paths")
	if not isinstance(selected_raw, list):
		return None
	return Bundle(
		name=str(data.get("bundle_name") or bundle_name_from_file(bundle_path)),
		description=str(data.get("description") or ""),
		selected_paths={path for path in selected_raw if isinstance(path, str)},
		hide_repeat_sounds=bool(data.get("hide_repeat_sounds", False)),
		path=bundle_path,
	)


def new_bundle_path(directory: Path, name: str) -> Path:
	realBundleName = re.sub(r"\W+", "_", name.lower()).strip("_") or "bundle"
	# we wanna make sure not to double up on existing bundles lol
	candidate = directory / f"bundle.{realBundleName}.selection.json"
	counter = 2
	while candidate.exists():
		candidate = directory / f"bundle.{realBundleName}_{counter}.selection.json"
		counter += 1
	return candidate


def save_bundle(bundle: Bundle) -> None:
	if bundle.path is None:
		raise ValueError("Bundle has no file path to save to.")
	bundle.path.parent.mkdir(parents=True, exist_ok=True)
	bundle.path.write_text(
		json.dumps(
			{
				"bundle_name": bundle.name,
				"description": bundle.description,
				"selected_paths": sorted(bundle.selected_paths),
				"hide_repeat_sounds": bool(bundle.hide_repeat_sounds),
			},
			indent=2,
		),
		encoding="utf-8",
	)

#now to build some default bundles instead of putting it in the repo
def all_sounds_bundle(directory: Path, all_paths: Iterable[str]) -> Bundle:
	return Bundle(
		name="All Sounds",
		description="Every sound in the index.",
		selected_paths=set(all_paths),
		path=directory / "bundle.all_sounds.selection.json",
	)


def all_sounds_no_repeats_bundle(directory: Path, all_paths: Iterable[str]) -> Bundle:
	return Bundle(
		name="All Sounds (No Repeats)",
		description="Every sound, but numbered variations (like cave1, cave2, ...) are recorded once and that take is reused for the rest.",
		selected_paths=set(all_paths),
		hide_repeat_sounds=True,
		path=directory / "bundle.all_sounds_no_repeats.selection.json",
	)


def all_sounds_no_repeats_no_music_bundle(directory: Path, all_paths: Iterable[str]) -> Bundle:
	return Bundle(
		name="All Sounds (No Repeats, No Music)",
		description="Every sound except background music and music discs, with numbered variations recorded once.",
		selected_paths={path for path in all_paths if not path.startswith(MUSIC_FOLDERS)},
		hide_repeat_sounds=True,
		path=directory / "bundle.all_sounds_no_repeats_no_music.selection.json",
	)


DEFAULT_BUNDLE_BUILDERS = (all_sounds_bundle, all_sounds_no_repeats_bundle, all_sounds_no_repeats_no_music_bundle)

#generate instead of store in repo
def create_missing_default_bundles(directory: Path, all_paths: Iterable[str]) -> None:
	all_paths = list(all_paths)
	for build_bundle in DEFAULT_BUNDLE_BUILDERS:
		bundle = build_bundle(directory, all_paths)
		if bundle.path is not None and not bundle.path.exists():
			save_bundle(bundle)
