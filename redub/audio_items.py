import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AudioItem:
	relative_path: str
	object_hash: str

	def source_path(self, objects_root: Path) -> Path:
		return objects_root / self.object_hash[:2] / self.object_hash

	def target_path(self, assets_root: Path) -> Path:
		return assets_root / self.relative_path


def load_audio_items(index_path: Path) -> list[AudioItem]:
	with index_path.open("r", encoding="utf-8") as handle:
		index_data = json.load(handle)

	items: list[AudioItem] = []
	for path_text, metadata in index_data.get("objects", {}).items():
		if not path_text.lower().endswith(".ogg") or not isinstance(metadata, dict):
			continue
		object_hash = str(metadata.get("hash", "")) #grab from file metadata
		if len(object_hash) < 2:
			continue
		items.append(AudioItem(relative_path=path_text.replace("\\", "/"), object_hash=object_hash))
	return items
