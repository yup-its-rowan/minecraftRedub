import re
from collections import defaultdict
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


def repeat_group_key(path: str) -> tuple[str, str, str]:
	# cave1.ogg, cave2.ogg and cave.ogg in the same folder all share a key
	rel = PurePosixPath(path)
	base, _ = _split_trailing_number(path)
	return str(rel.parent), base.lower(), rel.suffix.lower()


def group_repeat_siblings(paths: Iterable[str]) -> dict[tuple[str, str, str], list[str]]:
	# built once per index so finding a sound's siblings is a lookup instead of a scan of every path
	groups: defaultdict[tuple[str, str, str], list[str]] = defaultdict(list)
	for path in paths:
		groups[repeat_group_key(path)].append(path)
	return {key: sorted(group) for key, group in groups.items()}
