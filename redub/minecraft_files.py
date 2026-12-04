"""Finding a Minecraft install and reading its sound index + objects in place. Nothing in here writes to Minecraft's folders."""

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class IndexChoice:
	index_id: str
	versions: tuple[str, ...]  # installed game versions that use this index, newest first
	downloaded: bool  # the index file only exists once one of those versions has been launched


def launcher_data_dirs() -> list[tuple[str, Path]]:
	#pray its here somewhere
	home = Path.home()
	if sys.platform == "darwin":
		support = home / "Library" / "Application Support"
		return [
			("Minecraft Launcher", support / "minecraft"),
			("Prism Launcher", support / "PrismLauncher"),
			("Modrinth App", support / "ModrinthApp"),
			("Modrinth App", support / "com.modrinth.theseus"),
			("CurseForge", home / "Documents" / "curseforge" / "minecraft" / "Install"),
		]
	if sys.platform.startswith("win"):
		appdata = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
		local_appdata = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
		return [
			("Minecraft Launcher", appdata / ".minecraft"),
			# microsoft store version of the launcher hides it in here
			("Minecraft Launcher", local_appdata / "Packages" / "Microsoft.4297127D64EC6_8wekyb3d8bbwe" / "LocalCache" / "Roaming" / ".minecraft"),
			("Prism Launcher", appdata / "PrismLauncher"),
			("Modrinth App", appdata / "ModrinthApp"),
			("Modrinth App", appdata / "com.modrinth.theseus"),
			("CurseForge", home / "curseforge" / "minecraft" / "Install"),
		]
	data_home = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
	return [
		("Minecraft Launcher", home / ".minecraft"),
		("Minecraft Launcher", home / ".var" / "app" / "com.mojang.Minecraft" / ".minecraft"),
		("Prism Launcher", data_home / "PrismLauncher"),
		("Prism Launcher", home / ".var" / "app" / "org.prismlauncher.PrismLauncher" / "data" / "PrismLauncher"),
		("Modrinth App", data_home / "ModrinthApp"),
		("Modrinth App", data_home / "com.modrinth.theseus"),
	]


def assets_dir_from(chosen: Path) -> Path | None:
	for candidate in (chosen / "assets", chosen / "meta" / "assets", chosen):
		if (candidate / "indexes").is_dir():
			return candidate
	return None


def find_minecraft_assets() -> tuple[str, Path] | None:
	found = [(name, assets) for name, folder in launcher_data_dirs() if (assets := assets_dir_from(folder)) is not None]
	for name, assets in found:
		if available_indexes(assets):
			return name, assets
	return found[0] if found else None


def launcher_name_for(assets_dir: Path) -> str:
	for name, folder in launcher_data_dirs():
		found = assets_dir_from(folder)
		if found is not None and found.resolve() == assets_dir.resolve():
			return name
	return "Custom folder"


def index_file(assets_dir: Path, index_id: str) -> Path:
	return assets_dir / "indexes" / f"{index_id}.json"


def _index_sort_key(path: Path) -> tuple[int, float]:
	# trying to account for two diff index ids
	return (int(path.stem), 0.0) if path.stem.isdigit() else (-1, path.stat().st_mtime)


def available_indexes(assets_dir: Path) -> list[str]:
	indexes_dir = assets_dir / "indexes"
	if not indexes_dir.is_dir():
		return []
	files = [path for path in indexes_dir.glob("*.json") if path.is_file()]
	return [path.stem for path in sorted(files, key=_index_sort_key, reverse=True)]


def newest_index_id(assets_dir: Path) -> str | None:
	indexes = available_indexes(assets_dir)
	return indexes[0] if indexes else None


def _read_json(path: Path) -> dict:
	try:
		data = json.loads(path.read_text(encoding="utf-8"))
	except (OSError, ValueError):
		return {}
	return data if isinstance(data, dict) else {}


def installed_versions(assets_dir: Path) -> dict[str, list[str]]:
	launcher_root = assets_dir.parent
	version_files = [
		*launcher_root.glob("versions/*/*.json"),  # official launcher
		*launcher_root.glob("meta/net.minecraft/*.json"),  # Prism launcer
	]
	versions: dict[str, dict] = {}
	for path in version_files:
		data = _read_json(path)
		name = str(data.get("id") or data.get("version") or path.stem)
		if data and name not in versions:
			versions[name] = data

	def asset_index_of(name: str, depth: int = 0) -> str | None:
		data = versions.get(name, {})
		asset_index = data.get("assetIndex")
		if isinstance(asset_index, dict) and asset_index.get("id"):
			return str(asset_index["id"])
		if data.get("assets"):
			return str(data["assets"])
		parent = data.get("inheritsFrom")
		return asset_index_of(str(parent), depth + 1) if parent and depth < 5 else None

	by_index: dict[str, list[tuple[str, str]]] = {}
	for name, data in versions.items():
		index_id = asset_index_of(name)
		if index_id:
			by_index.setdefault(index_id, []).append((str(data.get("releaseTime", "")), name))
	return {index_id: [name for _, name in sorted(entries, reverse=True)] for index_id, entries in by_index.items()}


def index_choices(assets_dir: Path) -> list[IndexChoice]:
	"""Every index you could redub: downloaded ones plus ones installed versions point to. Newest first."""
	downloaded = available_indexes(assets_dir)
	versions = installed_versions(assets_dir)
	ids = set(downloaded) | set(versions)

	def sort_key(index_id: str) -> tuple[int, int]:
		if index_id.isdigit():
			return (1, int(index_id))
		return (0, -downloaded.index(index_id) if index_id in downloaded else -len(downloaded))

	return [
		IndexChoice(index_id, tuple(versions.get(index_id, [])), index_id in downloaded)
		for index_id in sorted(ids, key=sort_key, reverse=True)
	]


def objects_folder_linked(objects_root: Path) -> bool:
	return objects_root.is_dir() and any(objects_root.iterdir())


def describe_path(path: Path) -> str:
	try:
		return "~/" + path.relative_to(Path.home()).as_posix()
	except ValueError:
		return str(path)
