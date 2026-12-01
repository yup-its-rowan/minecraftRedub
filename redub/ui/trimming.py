import numpy as np

from redub.audio_processing import empty_audio, trim_audio
from redub.config import MAX_TRIM_MS


class TrimmingMixin:
	def _refresh_durations(self) -> None:
		def describe(label: str, audio: np.ndarray, rate: int) -> str:
			return f"{label}: {audio.size / rate:.2f}s" if audio.size else f"{label}: --"

		self.original_duration_var.set(describe("Original", self.original_audio, self.original_rate))
		self.recorded_duration_var.set(describe("Recorded", self.recorded_audio, self.recorded_rate))
		self.trimmed_duration_var.set(describe("Trimmed", self.trimmed_audio, self.recorded_rate))
		if self.trim_too_long:
			self.aligned_duration_var.set("Final: exceeds target")
		elif self.aligned_audio.size:
			self.aligned_duration_var.set(describe("Final", self.aligned_audio, self.recorded_rate))
		elif self.original_audio.size:
			self.aligned_duration_var.set(f"Final: {self.original_audio.size / self.original_rate:.2f}s (target)")
		else:
			self.aligned_duration_var.set("Final: --")

	def _update_trim_value_labels(self) -> None:
		self.lead_value_label.configure(text=f"{self.lead_trim_var.get():.0f}")
		self.tail_value_label.configure(text=f"{self.tail_trim_var.get():.0f}")
		self.pre_value_label.configure(text=f"{self.pre_silence_var.get():.0f}")
		self.post_value_label.configure(text=f"{self.post_silence_var.get():.0f}")

	def _update_trim_slider_limits(self) -> None:
		# lead + tail can never exceed the recording, so each slider's max depends on the other one
		if self.recorded_audio.size == 0:
			self.lead_scale.configure(to=MAX_TRIM_MS)
			self.tail_scale.configure(to=MAX_TRIM_MS)
			return

		duration_ms = (self.recorded_audio.size / float(self.recorded_rate)) * 1000.0
		current_lead = float(self.lead_trim_var.get())
		current_tail = float(self.tail_trim_var.get())
		lead_max = max(0.0, duration_ms - current_tail)
		tail_max = max(0.0, duration_ms - current_lead)
		self.lead_scale.configure(to=lead_max)
		self.tail_scale.configure(to=tail_max)
		if current_lead > lead_max:
			self.lead_trim_var.set(lead_max)
		if current_tail > tail_max:
			self.tail_trim_var.set(tail_max)

	def _target_output_length(self) -> int:
		if self.original_audio.size == 0:
			return 0
		target_seconds = float(self.original_audio.size) / float(self.original_rate)
		return int(round(target_seconds * float(self.recorded_rate)))

	def _update_validation_state(self) -> None:
		target_len = self._target_output_length()
		trimmed_len = int(self.trimmed_audio.size)
		self.trim_too_long = target_len > 0 and trimmed_len > target_len
		if self.trim_too_long:
			target_seconds = target_len / float(self.recorded_rate)
			trimmed_seconds = trimmed_len / float(self.recorded_rate)
			self.warning_var.set(
				f"Trimmed clip is {trimmed_seconds:.2f}s, longer than the target {target_seconds:.2f}s. Reduce the crop before saving."
			)
		else:
			self.warning_var.set("")

		save_enabled = self.current_item is not None and self.recorded_audio.size > 0 and not self.trim_too_long
		self.save_button.configure(state="normal" if save_enabled else "disabled")

	def _enforce_silence_distribution(self, changed: str | None = None) -> None:
		# pre + post silence always has to fill exactly the gap between the trimmed clip and the target length
		if self.recorded_audio.size == 0:
			self.pre_silence_var.set(0.0)
			self.post_silence_var.set(0.0)
			return

		gap = max(0, self._target_output_length() - int(self.trimmed_audio.size))
		pre = max(0, int(self.recorded_rate * float(self.pre_silence_var.get()) / 1000.0))
		post = max(0, int(self.recorded_rate * float(self.post_silence_var.get()) / 1000.0))

		if gap <= 0:
			pre = post = 0
		elif changed == "post":
			post = min(post, gap)
			pre = gap - post
		else:
			pre = min(pre, gap)
			post = gap - pre

		self.pre_silence_var.set((pre / float(self.recorded_rate)) * 1000.0)
		self.post_silence_var.set((post / float(self.recorded_rate)) * 1000.0)

	def _build_aligned_audio(self, cropped: np.ndarray) -> np.ndarray:
		target_len = self._target_output_length()
		if target_len <= 0:
			return cropped
		if cropped.size >= target_len:
			return cropped[:target_len]

		max_gap = target_len - int(cropped.size)
		pre_samples = min(max_gap, max(0, int(self.recorded_rate * float(self.pre_silence_var.get()) / 1000.0)))
		out = np.zeros(target_len, dtype=np.float32)
		out[pre_samples:pre_samples + cropped.size] = cropped
		return out

	def _refresh_trimmed_preview(self, changed: str | None = None) -> None:
		if self.recorded_audio.size == 0:
			self.trimmed_audio = empty_audio()
		else:
			self.trimmed_audio = trim_audio(
				self.recorded_audio,
				self.recorded_rate,
				float(self.lead_trim_var.get()),
				float(self.tail_trim_var.get()),
			)
		self._update_validation_state()
		# silence has to be redistributed against the *new* trimmed length
		self._enforce_silence_distribution(changed=changed)
		if self.recorded_audio.size == 0 or self.trim_too_long:
			self.aligned_audio = empty_audio()
		else:
			self.aligned_audio = self._build_aligned_audio(self.trimmed_audio)

	def _current_take(self) -> np.ndarray:
		"""The most processed version of the recording that exists."""
		for audio in (self.aligned_audio, self.trimmed_audio):
			if audio.size:
				return audio
		return self.recorded_audio

	def _aligned_clip_markers(self) -> list[float] | None:
		target_len = self._target_output_length()
		if self.trimmed_audio.size == 0 or target_len <= 0:
			return None
		pre_samples = max(0, int(self.recorded_rate * float(self.pre_silence_var.get()) / 1000.0))
		start = min(target_len, pre_samples) / target_len
		end = min(target_len, pre_samples + int(self.trimmed_audio.size)) / target_len
		return [start, end]

	def _render_recorded_preview(self) -> None:
		preview_audio = self._current_take()
		# to make sure that the waveform's y axis is scaled to the original audio's peak y val
		self.recorded_canvas.show(
			preview_audio if preview_audio.size else None,
			reference_peak=self._waveform_reference_peak,
			markers=self._aligned_clip_markers() if self.aligned_audio.size else None,
		)

	def apply_trim_from_sliders(self, changed: str | None = None) -> None:
		self._update_trim_slider_limits()
		self._refresh_trimmed_preview(changed=changed)
		self._update_trim_value_labels()
		self._render_recorded_preview()
		self._refresh_durations()
		if self.recorded_audio.size:
			self.status_var.set("Trim/placement updated. Preview again or save the file.")
