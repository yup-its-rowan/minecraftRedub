import itertools
from collections.abc import Iterable
from pathlib import Path
from tkinter import filedialog

from redub.audio_items import AudioItem, load_audio_items
from redub.bundles import create_missing_default_bundles
from redub.config import DEFAULT_BUNDLES_DIR
from redub.repeat_sounds import group_repeat_siblings, is_repeat_sound_path, repeat_group_key
from redub.selection_storage import load_selection_state, save_selection_state


class SoundQueueMixin:
	def _load_index(self, index_path: Path) -> None:
		self.index_path = index_path
		self.items_all = load_audio_items(index_path)
		self.all_paths = [item.relative_path for item in self.items_all]
		self.repeat_groups = group_repeat_siblings(self.all_paths)
		try:
			create_missing_default_bundles(DEFAULT_BUNDLES_DIR, self.all_paths)
		except OSError:
			pass  # the Bundles page just won't show the defaults that couldn't be written
		selected, hide_repeat = load_selection_state(index_path, set(self.all_paths))
		self._set_selection(selected, hide_repeat)

	def _set_selection(self, selected_paths: Iterable[str], hide_repeat_sounds: bool) -> None:
		self.selected_paths = set(selected_paths)
		self.hide_repeat_sounds = hide_repeat_sounds
		self.items = [
			item
			for item in self.items_all
			if item.relative_path in self.selected_paths
			and not (hide_repeat_sounds and is_repeat_sound_path(item.relative_path))
		]
		self.current_index = 0
		self.current_item = None
		if self.items:
			self.record_button.configure(state="normal")
		else:
			self.item_var.set("No selected sounds. Open Bundles and load a bundle, or make one with New Custom Bundle, to choose which sounds to record.")
			self.status_var.set("No selected sounds are configured.")
			self.record_button.configure(state="disabled")

	def _apply_selection(self, selected_paths: Iterable[str], hide_repeat_sounds: bool) -> None:
		selected = set(selected_paths)
		save_selection_state(self.index_path, selected, hide_repeat_sounds)
		self._set_selection(selected, hide_repeat_sounds)
		self._load_next_item()

	def choose_index_file(self) -> None:
		selected = filedialog.askopenfilename(title="Choose index file", initialdir=str(self.index_path.parent), filetypes=[("JSON files", "*.json"), ("All files", "*")])
		if not selected:
			return
		self._load_index(Path(selected))
		self._load_next_item()

	def _set_progress(self) -> None:
		total = len(self.items)
		created = sum(1 for item in self.items if item.target_path(self.assets_root).exists())
		self.progress_var.set(f"Progress: {created}/{total} created, {total - created} remaining")

	def _collect_save_targets(self, item: AudioItem) -> list[Path]:
		if self.hide_repeat_sounds:
			group_paths = self.repeat_groups.get(repeat_group_key(item.relative_path), [item.relative_path])
		else:
			group_paths = [item.relative_path]
		return [self.assets_root / path for path in group_paths]

	def _find_next_unrecorded_index(self, start: int) -> int | None:
		# look forward from start first, then wrap around so skipped sounds aren't forgotten
		start = min(max(0, start), len(self.items))
		order = itertools.chain(range(start, len(self.items)), range(0, start))
		return next((i for i in order if not self.items[i].target_path(self.assets_root).exists()), None)
