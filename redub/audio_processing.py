from pathlib import Path

import numpy as np
import soundfile as sf

from redub.config import OGG_WRITE_BLOCK_FRAMES


def read_audio(path: Path) -> tuple[np.ndarray, int]:
	data, sample_rate = sf.read(path, dtype="float32", always_2d=True)
	# mix down to mono
	return data.mean(axis=1, dtype=np.float32), int(sample_rate)


def detect_silence_edges(audio: np.ndarray, sample_rate: int, threshold_ratio: float = 0.04, pad_ms: int = 25) -> tuple[int, int]:
	"""Return (lead_samples, tail_samples) of near-silence to trim from each end."""
	if audio.size == 0:
		return 0, 0

	magnitude = np.abs(audio)
	peak = float(magnitude.max())
	if peak <= 0:
		return 0, 0

	threshold = max(0.01, peak * threshold_ratio)
	active = np.flatnonzero(magnitude >= threshold)
	if active.size == 0:
		return 0, 0

	pad_samples = int(sample_rate * pad_ms / 1000)
	start = max(0, int(active[0]) - pad_samples)
	end = min(audio.size, int(active[-1]) + pad_samples + 1)
	return start, audio.size - end


def trim_audio(audio: np.ndarray, sample_rate: int, lead_ms: float, tail_ms: float) -> np.ndarray:
	lead_samples = max(0, int(sample_rate * lead_ms / 1000.0))
	tail_samples = max(0, int(sample_rate * tail_ms / 1000.0))
	start = min(audio.size, lead_samples)
	end = max(start, audio.size - tail_samples)
	return audio[start:end]


def resample_audio(audio: np.ndarray, src_sr: int, dst_sr: int) -> np.ndarray:
	if audio.size == 0 or src_sr == dst_sr:
		return audio
	duration = float(audio.size) / float(src_sr)
	new_len = int(round(duration * float(dst_sr)))
	if new_len <= 0:
		return np.zeros(0, dtype=np.float32)
	src_positions = np.linspace(0.0, duration, num=audio.size, endpoint=False)
	dst_positions = np.linspace(0.0, duration, num=new_len, endpoint=False)
	return np.interp(dst_positions, src_positions, audio).astype(np.float32)


def write_ogg(path: Path, audio: np.ndarray, sample_rate: int) -> None:
	# libsndfile's vorbis encoder hard-crashes the whole process (no exception) when handed a long clip
	# in one write call (~15s+), so feed it in small blocks instead
	# i have genuinely no idea how this fixes the issue but it does, thank god
	with sf.SoundFile(path, "w", sample_rate, 1, format="OGG", subtype="VORBIS") as handle:
		for start in range(0, audio.size, OGG_WRITE_BLOCK_FRAMES):
			handle.write(audio[start:start + OGG_WRITE_BLOCK_FRAMES])


def empty_audio() -> np.ndarray:
	return np.zeros(0, dtype=np.float32)
