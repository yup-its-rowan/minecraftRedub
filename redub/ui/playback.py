import threading

import numpy as np
import sounddevice as sd


class PlaybackMixin:
	def play_original(self) -> None:
		if self.original_audio.size:
			self._play_audio(self.original_audio, self.original_rate)

	def play_recorded(self) -> None:
		audio = self._current_take()
		if audio.size:
			self._play_audio(audio, self.recorded_rate)

	def _stop_playing_audio(self) -> None:
		try:
			sd.stop()
		except Exception:
			pass

	def _play_audio(self, audio: np.ndarray, sample_rate: int) -> None:
		self._stop_playing_audio()

		def worker() -> None:
			with self._playback_lock:
				try:
					self._post_status("Playing audio...")
					sd.play(audio, sample_rate)
					sd.wait()
				except Exception as exc:
					self._post_status(f"Playback failed: {exc}")
				else:
					self._post_status("Playback finished.")

		threading.Thread(target=worker, daemon=True).start()
