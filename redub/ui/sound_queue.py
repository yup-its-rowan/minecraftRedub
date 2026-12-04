import itertools
from collections.abc import Iterable
from pathlib import Path

from redub.audio_items import AudioItem, load_audio_items
from redub.bundles import create_missing_default_bundles
from redub.config import DEFAULT_BUNDLES_DIR
from redub.minecraft_files import describe_path, objects_folder_linked
from redub.repeat_sounds import group_repeat_siblings, is_repeat_sound_path, repeat_group_key
from redub.selection_storage import load_selection_state, save_selection_state, seed_selection_file, selection_file_path


class SoundQueueMixin:
	def _load_index(self, index_path: Path | None) -> None:
		self.index_error = ""
		items: list[AudioItem] = []
		if index_path is not None:
			try:
				items = load_audio_items(index_path)
			except (OSError, ValueError, AttributeError) as exc:
				# a broken index acts like a missing one so the rest of the app still runs
				self.index_error = f"Could not read index file {index_path.name}: {exc}"
				index_path = None
		self.index_path = index_path
		self.items_all = items
		self.all_paths = [item.relative_path for item in self.items_all]
		self.repeat_groups = group_repeat_siblings(self.all_paths)
		self._update_missing_files_notice()
		if index_path is None:
			# no index means no sound list, so there's nothing to select or bundle up
			self._set_selection(set(), False)
			return
		try:
			create_missing_default_bundles(DEFAULT_BUNDLES_DIR, self.all_paths)
		except OSError:
			pass  # the Bundles page just won't show the defaults that couldn't be written
		selection_path = self._selection_path()
		seed_selection_file(selection_path)
		selected, hide_repeat = load_selection_state(selection_path, set(self.all_paths))
		self._set_selection(selected, hide_repeat)

	def _selection_path(self) -> Path:
		return selection_file_path(self.data_dir, self.index_path)

	def _objects_linked(self) -> bool:
		return self.objects_root is not None and objects_folder_linked(self.objects_root)

	def _update_missing_files_notice(self) -> None:
		lines = list(self.source_notes)
		if self.index_error:
			lines.append(self.index_error)
		if self.objects_root is not None and not self._objects_linked():
			lines.append(f"No objects folder at {describe_path(self.objects_root)}, so original sounds can't be played or recorded against.")
		if not lines:
			self.missing_files_var.set("")
			self.missing_files_label.pack_forget()
			return
		self.missing_files_var.set("\n".join(lines))
		if not self.missing_files_label.winfo_manager():
			self.missing_files_label.pack(anchor="w", pady=(2, 0))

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
		elif self.index_path is None:
			self.item_var.set("Current file: --")
			self.status_var.set("No index file linked, so there are no sounds to record yet.")
			self.record_button.configure(state="disabled")
		else:
			self.item_var.set("No selected sounds. Open Bundles and load a bundle, or make one with New Custom Bundle, to choose which sounds to record.")
			self.status_var.set("No selected sounds are configured.")
			self.record_button.configure(state="disabled")

	def _apply_selection(self, selected_paths: Iterable[str], hide_repeat_sounds: bool) -> None:
		selected = set(selected_paths)
		if self.index_path is not None:
			save_selection_state(self._selection_path(), selected, hide_repeat_sounds)
		self._set_selection(selected, hide_repeat_sounds)
		self._load_next_item()

	def _set_progress(self) -> None:
		if self.index_path is None:
			self.progress_var.set("Progress: --")
			return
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
