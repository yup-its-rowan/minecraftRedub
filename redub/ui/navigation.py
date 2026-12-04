import numpy as np

from redub.audio_processing import empty_audio, read_audio


class NavigationMixin:
	def _go_to_index(self, index: int) -> None:
		self.current_index = index
		self.current_item = self.items[index]
		self._load_current_item()

	def _load_next_item(self) -> None:
		if not self.items:
			self._clear_loaded_audio()
			return
		index = self._find_next_unrecorded_index(self.current_index)
		if index is None:
			self._clear_loaded_audio()
			self.item_var.set("All selected audio files have already been created in compressContents/assets.")
			self.status_var.set("Nothing left to record.")
			return
		self._go_to_index(index)

	def _advance_to_next_unrecorded(self) -> None:
		self.current_index += 1
		self._load_next_item()

	def load_previous_item(self) -> None:
		self._stop_playing_audio()
		# to match the "next" button, this will just move down by 1 and load the previous item, no saving or anything
		if self.current_index <= 0 or not self.items:
			self.status_var.set("No previous item.")
			return
		self._go_to_index(min(self.current_index, len(self.items)) - 1)

	def next_without_saving(self) -> None:
		self._stop_playing_audio()
		# move up by 1, mirror logic for "previous" and still don't save anything
		if self.current_index >= len(self.items) - 1:
			self.status_var.set("No next item.")
			return
		self._go_to_index(self.current_index + 1)

	def _clear_loaded_audio(self) -> None:
		self.current_item = None
		self.original_audio = empty_audio()
		self.recorded_audio = empty_audio()
		self.trimmed_audio = empty_audio()
		self.aligned_audio = empty_audio()
		self.trim_too_long = False
		self.warning_var.set("")
		self.original_canvas.show(None)
		for variable in (self.lead_trim_var, self.tail_trim_var, self.pre_silence_var, self.post_silence_var):
			variable.set(0.0)
		# also blanks the recorded waveform and rescales the sliders to nothing
		self.apply_trim_from_sliders()
		self._set_progress()
		self.record_button.configure(text="Start Recording", state="disabled")
		self.save_button.configure(state="disabled")

	def _load_current_item(self) -> None:
		item = self.current_item
		if item is None:
			return

		# without the original we can still show and play an existing take
		self.original_audio = empty_audio()
		original_missing = ""
		if not self._objects_linked():
			original_missing = "Original unavailable: objects folder not linked"
		elif not (source_path := item.source_path(self.objects_root)).exists():
			original_missing = "Original missing from the objects folder"
		else:
			try:
				self.original_audio, self.original_rate = read_audio(source_path)
			except Exception as exc:
				original_missing = f"Could not load original: {exc}"

		peak = float(np.max(np.abs(self.original_audio))) if self.original_audio.size else 0.0
		self._waveform_reference_peak = peak if peak > 0 else 1.0

		status = f"Ready to record {item.relative_path}" if not original_missing else f"{original_missing}, so recording is disabled for {item.relative_path}"
		self.recorded_audio = empty_audio()
		target_path = item.target_path(self.assets_root)
		if target_path.exists():
			try:
				self.recorded_audio, self.recorded_rate = read_audio(target_path)
				if not original_missing:
					status = f"Loaded existing take for {item.relative_path}"
			except Exception:
				pass

		for variable in (self.lead_trim_var, self.tail_trim_var, self.pre_silence_var, self.post_silence_var):
			variable.set(0.0)
		self.original_canvas.show(self.original_audio, reference_peak=self._waveform_reference_peak, empty_text=original_missing or None)
		self.item_var.set(f"Current file: {item.relative_path}")
		self.record_button.configure(text="Start Recording", state="disabled" if original_missing else "normal")
		self.apply_trim_from_sliders()
		self._set_progress()
		self.status_var.set(status)
