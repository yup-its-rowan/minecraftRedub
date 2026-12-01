import re
from collections.abc import Iterable
from pathlib import PurePosixPath #using posix path to avoid windows backslash issues

TRAILING_NUMBER_RE = re.compile(r"^(.*?)(\d+)$") #sexy trailing number regex


def _split_trailing_number(path: str) -> tuple[str, int | None]:
	stem = PurePosixPath(path).stem
	match = TRAILING_NUMBER_RE.match(stem)
	return (match.group(1), int(match.group(2))) if match else (stem, None)


def is_repeat_sound_path(path: str) -> bool:
	_, number = _split_trailing_number(path)
	isRepeatSound = number is not None and number != 1
	return isRepeatSound


def collect_repeat_sibling_paths(relative_path: str, known_paths: Iterable[str]) -> list[str]:
	rel = PurePosixPath(relative_path)
	base, _ = _split_trailing_number(relative_path)
	ext = rel.suffix.lower()
	pattern = re.compile(rf"^{re.escape(base)}(\d+)?$", re.IGNORECASE)

	listOfRepeatSounds = []
	for path in known_paths:
		possibleSound = PurePosixPath(path)
		if possibleSound.parent == rel.parent and possibleSound.suffix.lower() == ext and pattern.match(possibleSound.stem):
			listOfRepeatSounds.append(path)
	return sorted(listOfRepeatSounds)
