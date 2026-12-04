import threading
import time

import numpy as np
import sounddevice as sd

from redub.audio_processing import detect_silence_edges
from redub.config import DEFAULT_SAMPLE_RATE


class RecordingMixin:
	def toggle_recording(self) -> None:
		if self.recording:
			self.stop_recording()
		else:
			self.start_recording()

	def start_recording(self) -> None:
		if self.current_item is None or self.recording or self._recording_thread is not None:
			return
		if self.original_audio.size == 0:
			self.status_var.set("Can't record without the original sound. Link your Minecraft files first.")
			return

		self._stop_playing_audio()
		self.record_button.configure(text="Stop Recording")
		self.status_var.set(f"Recording will start in {self.record_delay_ms / 1000:.2f}s. Release the trigger now.")

		def reset_after_failure() -> None:
			self._recording_thread = None
			self.record_button.configure(text="Start Recording")
			self._refresh_button_states()

		def worker() -> None:
			try:
				time.sleep(self.record_delay_ms / 1000.0)
				self._begin_input_stream()
			except Exception as exc:
				self._post_status(f"Recording failed to start: {exc}")
				self._ui_queue.put(reset_after_failure)

		self._recording_thread = threading.Thread(target=worker, daemon=True)
		self._recording_thread.start()
		self._refresh_button_states()

	def _begin_input_stream(self) -> None:
		with self._recording_lock:
			if self.recording:
				return

			self._recorded_chunks = []
			sample_rate = max(self.original_rate, DEFAULT_SAMPLE_RATE)

			def callback(indata, _frames, _time_info, status) -> None:
				if status:
					self._post_status(f"Recording warning: {status}")
				self._recorded_chunks.append(indata.copy())

			stream = sd.InputStream(samplerate=sample_rate, channels=1, dtype="float32", callback=callback)
			stream.start()
			self._recording_stream = stream
			self._recording_rate = sample_rate
			self.recording = True
			self._post_status("Recording started. Click Stop Recording when finished.")

	def _close_input_stream(self) -> None:
		with self._recording_lock:
			stream = self._recording_stream
			self._recording_stream = None
			self.recording = False
		if stream is not None:
			try:
				stream.stop()
			finally:
				stream.close()

	def stop_recording(self) -> None:
		if not self.recording:
			if self._recording_thread is not None:
				self.status_var.set("Waiting for the delayed recording start to finish...")
			return

		self._close_input_stream()
		chunks = self._recorded_chunks
		self._recorded_chunks = []
		self._recording_thread = None
		self.record_button.configure(text="Start Recording")
		self._refresh_button_states()

		if not chunks:
			self.status_var.set("No audio captured. Try recording again.")
			return

		self.recorded_audio = np.concatenate(chunks, axis=0).reshape(-1).astype(np.float32, copy=False)
		self.recorded_rate = self._recording_rate
		lead_samples, tail_samples = detect_silence_edges(self.recorded_audio, self.recorded_rate)
		self.lead_trim_var.set(lead_samples / self.recorded_rate * 1000.0)
		self.tail_trim_var.set(tail_samples / self.recorded_rate * 1000.0)
		self.apply_trim_from_sliders()
		self.status_var.set("Recording captured. Review the waveform, adjust trim, or retry the recording.")
