import shutil
from pathlib import Path
from tkinter import filedialog, messagebox

import numpy as np

from redub.audio_processing import resample_audio, write_ogg
from redub.config import MAX_DISK_SAMPLE_RATE


class SavingMixin:
	def _fit_to_target_length(self, audio: np.ndarray) -> np.ndarray:
		# audio lengths NEED to match or else
		target_len = self._target_output_length()
		if target_len <= 0 or audio.size == 0 or audio.size == target_len:
			return audio
		if audio.size > target_len:
			return audio[:target_len]
		# pad with nothin to match length
		return np.pad(audio, (0, target_len - audio.size))

	def save_and_next(self) -> None:
		self._stop_playing_audio()
		if self.current_item is None:
			return
		if self.recorded_audio.size == 0:
			messagebox.showwarning(self.app_title, "Record audio before saving.")
			return
		if self.trim_too_long:
			self.status_var.set(self.warning_var.get() or "Trimmed clip is too long to save yet.")
			return

		audio = self._fit_to_target_length(self._current_take())
		if audio.size == 0:
			messagebox.showwarning(self.app_title, "The trimmed audio is empty. Adjust the trim or retry the recording.")
			return

		target_paths = self._collect_save_targets(self.current_item)
		target_path = target_paths[0]
		try:
			# normalize type / remove NaNs/infs to avoid libsndfile crashes
			# this part sucked cause randomly some files would not save, turned out because what we were using to save into .ogg didn't handle super big khz
			# so we resample to 48k if the recorded rate is higher than that, which isn't the max but is lowkey good enough
			audio = np.nan_to_num(audio.astype(np.float32, copy=False), nan=0.0, posinf=0.0, neginf=0.0)
			disk_rate = self.recorded_rate
			if disk_rate > MAX_DISK_SAMPLE_RATE:
				audio = resample_audio(audio, disk_rate, MAX_DISK_SAMPLE_RATE)
				disk_rate = MAX_DISK_SAMPLE_RATE
			audio = np.ascontiguousarray(audio, dtype=np.float32)

			for target_path in target_paths:
				target_path.parent.mkdir(parents=True, exist_ok=True)
				write_ogg(target_path, audio, disk_rate)
		except Exception as exc:
			# if theres a save error we should see it
			messagebox.showerror(self.app_title, f"Failed to save {target_path.as_posix()}\n\n{exc}")
			self.status_var.set(f"Save failed: {exc}")
			return

		self._advance_to_next_unrecorded()

	def check_completion(self) -> None:
		# this is more "just in case" and lowkey ill probably remove it later. i could also make it actually open all these files to make sure the files are valid
		missing = [item.relative_path for item in self.items if not item.target_path(self.assets_root).exists()]
		if not missing:
			messagebox.showinfo(self.app_title, "All items are present — no missing audio files.")
		else:
			messagebox.showinfo(self.app_title, f"Missing {len(missing)} files. Example: {missing[:10]}")

	def export_zip(self) -> None:
		# idk if this works, if this comment is still here by the time its tested in a stable state, then it probably does
		pack_root = self.assets_root.parent
		if not pack_root.exists():
			messagebox.showerror(self.app_title, f"Could not find the resource pack folder to export: {pack_root}")
			return
		selected = filedialog.asksaveasfilename(title="Export resource pack as zip", defaultextension=".zip", filetypes=[("Zip files", "*.zip")])
		if not selected:
			return
		try:
			shutil.make_archive(Path(selected).with_suffix("").as_posix(), "zip", root_dir=pack_root)
		except Exception as exc:
			messagebox.showerror(self.app_title, f"Failed to create zip: {exc}")
			return
		messagebox.showinfo(self.app_title, f"Exported pack to {selected}")
