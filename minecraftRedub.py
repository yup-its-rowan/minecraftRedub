from __future__ import annotations

import itertools
import json
import queue
import random
import re
import shutil
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import numpy as np
import sounddevice as sd
import soundfile as sf
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


APP_TITLE = "minecraft redub"
ALTERNATE_APP_TITLES = [
	"MINECRAFT REDUB",
	"minecraft redubski",
	"mimecrafl redvb"
]
BASE_DIR = Path(__file__).resolve().parent
DEFAULT_INDEX_FILE = "29.json"
DEFAULT_ASSETS_ROOT = Path("compressContents") / "assets"
DEFAULT_OBJECTS_ROOT = Path("objects")
DEFAULT_RECORD_DELAY_SECONDS = 0.75
DEFAULT_SAMPLE_RATE = 44100
MAX_DISK_SAMPLE_RATE = 48000
OGG_WRITE_BLOCK_FRAMES = 16384
MAX_TRIM_MS = 1500
MAX_ALIGN_PADDING_MS = 5000
TRAILING_NUMBER_RE = re.compile(r"^(.*?)(\d+)$")


@dataclass(frozen=True)
class AudioItem:
	relative_path: str
	object_hash: str

	def source_path(self, objects_root: Path) -> Path:
		return objects_root / self.object_hash[:2] / self.object_hash

	def target_path(self, assets_root: Path) -> Path:
		return assets_root / self.relative_path


@dataclass(eq=False)
class SelectionTreeNode:
	name: str
	full_path: str
	parent: SelectionTreeNode | None = field(repr=False)
	is_file: bool
	children: dict[str, SelectionTreeNode] = field(default_factory=dict, repr=False)
	checked: bool = False
	partial: bool = False

	def update_state_from_children(self) -> None:
		if self.is_file:
			return
		children = self.children.values()
		all_checked = bool(self.children) and all(child.checked and not child.partial for child in children)
		any_checked = any(child.checked or child.partial for child in children)
		self.checked = all_checked
		self.partial = any_checked and not all_checked

	def set_checked(self, checked: bool) -> None:
		self.checked = checked
		self.partial = False
		for child in self.children.values():
			child.set_checked(checked)

	def update_parent_states(self) -> None:
		if self.parent is None:
			return
		self.parent.update_state_from_children()
		self.parent.update_parent_states()

	def collect_selected_files(self) -> list[str]:
		if self.is_file:
			return [self.full_path] if self.checked else []
		selected: list[str] = []
		for child in self.children.values():
			selected.extend(child.collect_selected_files())
		return selected

	def sorted_children(self) -> list[SelectionTreeNode]:
		return sorted(self.children.values(), key=lambda child: (not child.is_file, child.name.lower()))


def selection_file_path(index_path: Path) -> Path:
	return index_path.with_name(index_path.stem + ".selection.json")


def load_selection_state(index_path: Path, known_paths: set[str]) -> tuple[set[str], bool]:
	try:
		data = json.loads(selection_file_path(index_path).read_text(encoding="utf-8"))
	except (OSError, ValueError):
		return set(known_paths), False

	if isinstance(data, list):
		data = {"selected_paths": data}
	if not isinstance(data, dict):
		return set(known_paths), False

	selected_raw = data.get("selected_paths")
	if isinstance(selected_raw, list):
		selected = {path for path in selected_raw if isinstance(path, str)} & known_paths
	else:
		selected = set(known_paths)
	return selected, bool(data.get("hide_repeat_sounds", False))


def save_selection_state(index_path: Path, selected_paths: Iterable[str], hide_repeat_sounds: bool) -> None:
	try:
		selection_file_path(index_path).write_text(
			json.dumps(
				{
					"selected_paths": sorted(selected_paths),
					"hide_repeat_sounds": bool(hide_repeat_sounds),
				},
				indent=2,
			),
			encoding="utf-8",
		)
	except OSError:
		pass


def bundle_file_paths(base_path: Path) -> list[Path]:
	return sorted(base_path.glob("bundle.*.selection.json"))


def bundle_name_from_file(bundle_path: Path) -> str:
	name = bundle_path.name.removeprefix("bundle.").removesuffix(".selection.json")
	return name.replace("_", " ").strip().title()


def load_bundle_definition(bundle_path: Path) -> dict[str, object]:
	try:
		data = json.loads(bundle_path.read_text(encoding="utf-8"))
	except (OSError, ValueError):
		return {}
	return data if isinstance(data, dict) else {}


def _split_trailing_number(path: str) -> tuple[str, int | None]:
	stem = PurePosixPath(path).stem
	match = TRAILING_NUMBER_RE.match(stem)
	return (match.group(1), int(match.group(2))) if match else (stem, None)


def is_repeat_sound_path(path: str) -> bool:
	_, number = _split_trailing_number(path)
	return number is not None and number != 1


def collect_repeat_sibling_paths(relative_path: str, known_paths: Iterable[str]) -> list[str]:
	rel = PurePosixPath(relative_path)
	base, _ = _split_trailing_number(relative_path)
	ext = rel.suffix.lower()
	pattern = re.compile(rf"^{re.escape(base)}(\d+)?$", re.IGNORECASE)

	siblings = []
	for path in known_paths:
		candidate = PurePosixPath(path)
		if candidate.parent == rel.parent and candidate.suffix.lower() == ext and pattern.match(candidate.stem):
			siblings.append(path)
	return sorted(siblings)


def build_selection_tree(all_paths: Iterable[str], selected_paths: set[str]) -> SelectionTreeNode:
	root = SelectionTreeNode(name="", full_path="", parent=None, is_file=False)
	for path_text in sorted(all_paths):
		parts = path_text.split("/")
		current = root
		for index, part in enumerate(parts):
			if part not in current.children:
				current.children[part] = SelectionTreeNode(
					name=part,
					full_path="/".join(parts[: index + 1]),
					parent=current,
					is_file=index == len(parts) - 1,
				)
			current = current.children[part]
		if current.is_file:
			current.checked = current.full_path in selected_paths

	# propagate states upward
	def update_node(node: SelectionTreeNode) -> None:
		for child in node.children.values():
			update_node(child)
		node.update_state_from_children()

	update_node(root)
	return root


def format_selection_node_text(node: SelectionTreeNode) -> str:
	if node.partial:
		prefix = "[-]"
	elif node.checked:
		prefix = "[x]"
	else:
		prefix = "[ ]"
	return f"{prefix} {node.name}" if node.name else prefix


def load_audio_items(index_path: Path) -> list[AudioItem]:
	with index_path.open("r", encoding="utf-8") as handle:
		index_data = json.load(handle)

	items: list[AudioItem] = []
	for path_text, metadata in index_data.get("objects", {}).items():
		if not path_text.lower().endswith(".ogg") or not isinstance(metadata, dict):
			continue
		object_hash = str(metadata.get("hash", ""))
		if len(object_hash) < 2:
			continue
		items.append(AudioItem(relative_path=path_text.replace("\\", "/"), object_hash=object_hash))
	return items


def pick_app_title(base_path: Path) -> str:
	savestate_path = base_path / "savestate.txt"
	if not savestate_path.exists():
		try:
			savestate_path.write_text("1", encoding="utf-8")
		except OSError:
			pass
		return APP_TITLE

	try:
		count = int(savestate_path.read_text(encoding="utf-8").strip())
	except (OSError, ValueError):
		# silently fail if not a number cause idk
		return APP_TITLE

	try:
		savestate_path.write_text(str(count + 1), encoding="utf-8")
	except OSError:
		pass
	if random.randint(0, 100) > 40:
		return APP_TITLE
	return random.choice(ALTERNATE_APP_TITLES)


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
	with sf.SoundFile(path, "w", sample_rate, 1, format="OGG", subtype="VORBIS") as handle:
		for start in range(0, audio.size, OGG_WRITE_BLOCK_FRAMES):
			handle.write(audio[start:start + OGG_WRITE_BLOCK_FRAMES])


def empty_audio() -> np.ndarray:
	return np.zeros(0, dtype=np.float32)


def pointer_is_over(widget: tk.Misc) -> bool:
	"""True if the mouse pointer is over the widget or one of its descendants."""
	try:
		hovered = widget.winfo_containing(*widget.winfo_pointerxy())
	except (KeyError, tk.TclError):
		return False
	while hovered is not None:
		if hovered == widget:
			return True
		hovered = hovered.master
	return False


class WaveformCanvas(ttk.Frame):
	def __init__(self, master: tk.Misc, title: str, color: str) -> None:
		super().__init__(master)
		ttk.Label(self, text=title, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 4))
		self._canvas = tk.Canvas(self, width=460, height=180, background="#111827", highlightthickness=1, highlightbackground="#374151")
		self._canvas.pack(fill="both", expand=True)
		self._canvas.bind("<Configure>", lambda _event: self.redraw())
		self._color = color
		self._data = empty_audio()
		self._reference_peak = 0.0
		self._marker_positions: list[float] = []

	def show(self, audio: np.ndarray | None, reference_peak: float | None = None, markers: list[float] | None = None) -> None:
		self._data = empty_audio() if audio is None else np.asarray(audio, dtype=np.float32)
		self._reference_peak = max(0.0, float(reference_peak)) if reference_peak is not None else 0.0
		self._marker_positions = [min(1.0, max(0.0, float(p))) for p in markers or []]
		self.redraw()

	def redraw(self) -> None:
		self._canvas.delete("all")
		width = max(1, self._canvas.winfo_width())
		height = max(1, self._canvas.winfo_height())
		self._canvas.create_line(0, height // 2, width, height // 2, fill="#374151")

		if self._data.size == 0:
			self._canvas.create_text(width // 2, height // 2, text="No audio loaded", fill="#9ca3af")
			return

		sample_count = self._data.size
		bins = min(sample_count, max(120, width))
		points_per_bin = max(1, sample_count // bins)
		amplitude = self._reference_peak if self._reference_peak > 0 else float(np.max(np.abs(self._data)))
		if amplitude <= 0:
			amplitude = 1.0
		center_y = height / 2
		step_x = width / bins

		for bin_index in range(bins):
			start = bin_index * points_per_bin
			end = sample_count if bin_index == bins - 1 else min(sample_count, start + points_per_bin)
			segment = self._data[start:end]
			if segment.size == 0:
				continue
			peak = float(np.max(np.abs(segment)))
			bar_height = max(1.0, (peak / amplitude) * (height * 0.38))
			x = bin_index * step_x
			self._canvas.create_line(x, center_y - bar_height, x, center_y + bar_height, fill=self._color)

		for marker in self._marker_positions:
			x = marker * width
			self._canvas.create_line(x, 0, x, height, fill="#ef4444", width=2)


class Tooltip:
	def __init__(self, widget: tk.Widget, text: str) -> None:
		self.widget = widget
		self.text = text
		self.tipwindow: tk.Toplevel | None = None
		self._after_id: str | None = None

		widget.bind("<Enter>", self._schedule_show, add="+")
		widget.bind("<Leave>", self._on_leave, add="+")
		widget.bind("<Motion>", self._move_tip, add="+")

	def _schedule_show(self, _event: tk.Event) -> None:
		if self._after_id is None and self.tipwindow is None:
			self._after_id = self.widget.after(300, self._show_tip)

	def _move_tip(self, event: tk.Event) -> None:
		if self.tipwindow:
			self.tipwindow.geometry(f"+{event.x_root + 16}+{event.y_root + 16}")

	def _show_tip(self) -> None:
		self._after_id = None
		if self.tipwindow or not self.text:
			return
		x = self.widget.winfo_rootx() + 16
		y = self.widget.winfo_rooty() + self.widget.winfo_height() + 8
		self.tipwindow = tk.Toplevel(self.widget)
		self.tipwindow.wm_overrideredirect(True)
		self.tipwindow.wm_geometry(f"+{x}+{y}")
		tk.Label(
			self.tipwindow,
			text=self.text,
			justify="left",
			background="#111827",
			foreground="#f8fafc",
			relief="solid",
			borderwidth=1,
			font=("Segoe UI", 9),
			padx=6,
			pady=4,
		).pack()

	def _on_leave(self, _event: tk.Event) -> None:
		# only hide once the pointer is actually gone
		if not pointer_is_over(self.widget):
			self._hide_tip()

	def _hide_tip(self) -> None:
		if self._after_id is not None:
			self.widget.after_cancel(self._after_id)
			self._after_id = None
		if self.tipwindow:
			self.tipwindow.destroy()
			self.tipwindow = None


class MinecraftRedubApp:
	def __init__(self, root: tk.Tk, index_path: Path, assets_root: Path, objects_root: Path, app_title: str = APP_TITLE) -> None:
		self.root = root
		self.app_title = app_title
		self.assets_root = assets_root
		self.objects_root = objects_root

		self.index_path = index_path
		self.items_all: list[AudioItem] = []
		self.all_paths: list[str] = []
		self.selected_paths: set[str] = set()
		self.hide_repeat_sounds = False
		self.items: list[AudioItem] = []
		self.current_index = 0
		self.current_item: AudioItem | None = None
		self._dialogs: dict[str, tk.Toplevel] = {}

		self.original_audio = empty_audio()
		self.original_rate = DEFAULT_SAMPLE_RATE
		self.recorded_audio = empty_audio()
		self.recorded_rate = DEFAULT_SAMPLE_RATE
		self.trimmed_audio = empty_audio()
		self.aligned_audio = empty_audio()
		self._waveform_reference_peak = 1.0
		self.trim_too_long = False

		self.record_delay_ms = int(DEFAULT_RECORD_DELAY_SECONDS * 1000)
		self.recording = False
		self._recording_thread: threading.Thread | None = None
		self._recording_stream: sd.InputStream | None = None
		self._recording_rate = DEFAULT_SAMPLE_RATE
		self._recorded_chunks: list[np.ndarray] = []
		self._recording_lock = threading.Lock()
		self._playback_lock = threading.Lock()
		#thread stuff idk
		self._ui_queue: queue.Queue[Callable[[], None]] = queue.Queue()

		self.lead_trim_var = tk.DoubleVar(value=0.0)
		self.tail_trim_var = tk.DoubleVar(value=0.0)
		self.pre_silence_var = tk.DoubleVar(value=0.0)
		self.post_silence_var = tk.DoubleVar(value=0.0)
		self.status_var = tk.StringVar(value="Loading assets...")
		self.warning_var = tk.StringVar(value="")
		self.progress_var = tk.StringVar(value="")
		self.item_var = tk.StringVar(value="")
		self.original_duration_var = tk.StringVar(value="Original: --")
		self.recorded_duration_var = tk.StringVar(value="Recorded: --")
		self.trimmed_duration_var = tk.StringVar(value="Trimmed: --")
		self.aligned_duration_var = tk.StringVar(value="Final: --")

		self._build_ui()
		self.root.protocol("WM_DELETE_WINDOW", self._on_root_close)
		self._load_index(index_path)
		self.root.after(100, self._drain_ui_queue)
		self.root.after(150, self._load_next_item)

	# ---------- UI construction ----------

	def _build_ui(self) -> None:
		self.root.title(self.app_title)
		self.root.geometry("1180x860")
		self.root.minsize(1080, 780)
		self.root.configure(background="#0f172a")

		style = ttk.Style(self.root)
		style.theme_use("clam")
		style.configure("TFrame", background="#0f172a")
		style.configure("Card.TFrame", background="#111827")
		style.configure("BundleTile.TFrame", background="#111827", relief="ridge", borderwidth=1)
		style.configure("BundleTileHover.TFrame", background="#1f2937", relief="ridge", borderwidth=1)
		style.configure("TLabel", background="#0f172a", foreground="#e5e7eb", font=("Segoe UI", 10))
		style.configure("BundleTitle.TLabel", background="#111827", foreground="#e5e7eb", font=("Segoe UI", 11, "bold"))
		style.configure("BundleTitleHover.TLabel", background="#1f2937", foreground="#e5e7eb", font=("Segoe UI", 11, "bold"))
		style.configure("Muted.TLabel", background="#0f172a", foreground="#94a3b8", font=("Segoe UI", 9))
		style.configure("Card.TLabel", background="#111827", foreground="#e5e7eb", font=("Segoe UI", 10))
		style.configure("Warning.TLabel", background="#111827", foreground="#f87171", font=("Segoe UI", 9, "bold"))
		style.configure("Title.TLabel", background="#0f172a", foreground="#f8fafc", font=("Segoe UI Semibold", 18))
		style.configure("TButton", padding=(12, 8), font=("Segoe UI", 10))
		style.configure("Accent.TButton", padding=(12, 8), font=("Segoe UI", 10, "bold"), foreground="#0f172a")
		style.map("Accent.TButton", foreground=[("active", "#0f172a")], background=[("active", "#fbbf24")])

		outer = ttk.Frame(self.root, padding=16)
		outer.pack(fill="both", expand=True)

		header = ttk.Frame(outer)
		header.pack(fill="x", pady=(0, 12))
		title_row = ttk.Frame(header)
		title_row.pack(fill="x")
		ttk.Label(title_row, text="minecraft redub", style="Title.TLabel").pack(side="left", anchor="w")
		header_actions = ttk.Frame(title_row)
		header_actions.pack(side="right", anchor="e")
		for text, command in (
			("Export Zip", self.export_zip),
			("Check Completion", self.check_completion),
			("Bundles", self.open_bundles_popup),
			("Skip To", self.open_skip_popup),
			("Open Index File", self.choose_index_file),
		):
			ttk.Button(header_actions, text=text, command=command, takefocus=False).pack(side="right", padx=(8, 0))
		ttk.Label(header, text="redub the 'craft w/ a resource pack", style="Muted.TLabel").pack(side="top", anchor="w", pady=(4, 0), padx=(12, 0))

		status_bar = ttk.Frame(outer, style="Card.TFrame", padding=12)
		status_bar.pack(fill="x", pady=(0, 12))
		ttk.Label(status_bar, textvariable=self.item_var, style="Card.TLabel").pack(anchor="w")
		ttk.Label(status_bar, textvariable=self.progress_var, style="Card.TLabel").pack(anchor="w", pady=(2, 0))
		ttk.Label(status_bar, textvariable=self.status_var, style="Card.TLabel").pack(anchor="w", pady=(2, 0))
		ttk.Label(status_bar, textvariable=self.warning_var, style="Warning.TLabel").pack(anchor="w", pady=(2, 0))

		controls = ttk.Frame(outer)
		controls.pack(fill="x", pady=(0, 12))

		left_controls = ttk.Frame(controls, style="Card.TFrame", padding=12)
		left_controls.pack(side="left", fill="both", expand=True, padx=(0, 6))
		right_controls = ttk.Frame(controls, style="Card.TFrame", padding=12)
		right_controls.pack(side="left", fill="both", expand=True, padx=(6, 0))

		ttk.Label(left_controls, text="Source Audio", style="Card.TLabel", font=("Segoe UI", 11, "bold")).pack(anchor="w")
		ttk.Label(left_controls, textvariable=self.original_duration_var, style="Card.TLabel").pack(anchor="w", pady=(2, 0))
		ttk.Button(left_controls, text="Play Original", command=self.play_original, style="Accent.TButton", takefocus=False).pack(anchor="w", pady=(10, 0))
		self.record_button = ttk.Button(left_controls, text="Start Recording", command=self.toggle_recording, style="Accent.TButton", takefocus=False)
		self.record_button.pack(anchor="w", pady=(8, 0))

		ttk.Label(right_controls, text="Recording Workflow", style="Card.TLabel", font=("Segoe UI", 11, "bold")).pack(anchor="w")
		ttk.Label(right_controls, textvariable=self.recorded_duration_var, style="Card.TLabel").pack(anchor="w", pady=(2, 0))
		ttk.Label(right_controls, textvariable=self.trimmed_duration_var, style="Card.TLabel").pack(anchor="w", pady=(2, 0))
		ttk.Label(right_controls, textvariable=self.aligned_duration_var, style="Card.TLabel").pack(anchor="w", pady=(2, 0))

		buttons = ttk.Frame(right_controls, style="Card.TFrame")
		buttons.pack(anchor="w", pady=(10, 0), fill="x")
		ttk.Button(buttons, text="Previous", command=self.load_previous_item, style="Accent.TButton", takefocus=False).pack(side="left", padx=(0, 8))
		ttk.Button(buttons, text="Play Recorded", command=self.play_recorded, style="Accent.TButton", takefocus=False).pack(side="left", padx=(0, 8))
		ttk.Button(buttons, text="Next But Dont Save", command=self.next_without_saving, style="Accent.TButton", takefocus=False).pack(side="left", padx=(0, 8))
		self.save_button = ttk.Button(buttons, text="Save & Next", command=self.save_and_next, style="Accent.TButton", takefocus=False)
		self.save_button.pack(side="right")

		trim_panel = ttk.Frame(outer, style="Card.TFrame", padding=12)
		trim_panel.pack(fill="x", pady=(0, 12))
		ttk.Label(trim_panel, text="Trim Controls", style="Card.TLabel", font=("Segoe UI", 11, "bold")).pack(anchor="w")

		# one grid for all four sliders so they line up
		trim_grid = ttk.Frame(trim_panel, style="Card.TFrame")
		trim_grid.pack(fill="x", pady=(8, 0))
		trim_grid.columnconfigure(1, weight=1)

		def add_slider(row: int, text: str, variable: tk.DoubleVar, limit: int, changed: str | None) -> tuple[ttk.Scale, ttk.Label]:
			ttk.Label(trim_grid, text=text, style="Card.TLabel").grid(row=row, column=0, sticky="w", pady=(0, 4))
			scale = ttk.Scale(trim_grid, from_=0, to=limit, variable=variable, command=lambda _value: self.apply_trim_from_sliders(changed=changed))
			scale.grid(row=row, column=1, sticky="ew", padx=(12, 8), pady=(0, 4))
			value_label = ttk.Label(trim_grid, text="0", style="Card.TLabel")
			value_label.grid(row=row, column=2, sticky="e", pady=(0, 4))
			return scale, value_label

		self.lead_scale, self.lead_value_label = add_slider(0, "Lead Trim (ms)", self.lead_trim_var, MAX_TRIM_MS, None)
		self.tail_scale, self.tail_value_label = add_slider(1, "Tail Trim (ms)", self.tail_trim_var, MAX_TRIM_MS, None)
		ttk.Label(trim_grid, text="Silence Placement (ms)", style="Card.TLabel", font=("Segoe UI", 10, "bold")).grid(row=2, column=0, columnspan=3, sticky="w", pady=(10, 4))
		_, self.pre_value_label = add_slider(3, "Pre-Silence (ms)", self.pre_silence_var, MAX_ALIGN_PADDING_MS, "pre")
		_, self.post_value_label = add_slider(4, "Post-Silence (ms)", self.post_silence_var, MAX_ALIGN_PADDING_MS, "post")

		waveforms = ttk.Frame(outer)
		waveforms.pack(fill="both", expand=True)
		self.original_canvas = WaveformCanvas(waveforms, "Original Waveform", "#38bdf8")
		self.original_canvas.pack(side="left", fill="both", expand=True, padx=(0, 6))
		self.recorded_canvas = WaveformCanvas(waveforms, "Recorded Waveform", "#f59e0b")
		self.recorded_canvas.pack(side="left", fill="both", expand=True, padx=(6, 0))

		footer_row = ttk.Frame(outer)
		footer_row.pack(fill="x", pady=(12, 0))
		ttk.Label(
			footer_row,
			text=(
				"Recording starts after a short delay so the key or click used to trigger it is not captured. "
				"Adjust trim if needed, then hit save."
			),
			style="Muted.TLabel",
			wraplength=940,
			justify="left",
		).pack(side="left", fill="x", expand=True)
		hint_label = ttk.Label(footer_row, text="Keyboard shortcuts", style="Muted.TLabel", cursor="question_arrow")
		hint_label.pack(side="right")
		Tooltip(
			hint_label,
			"Left / A: Previous\n"
			"Right / D: Next but don't save\n"
			"Down / S: Play recorded\n"
			"Up / W: Play original\n"
			"Space: Start/Stop recording\n"
			"Enter: Save & Next\n"
		)

		self._bind_keyboard_shortcuts()

	def _bind_keyboard_shortcuts(self) -> None:
		bindings: list[tuple[tuple[str, ...], Callable[[], None]]] = [
			(("<Left>", "<Key-a>"), self.load_previous_item),
			(("<Right>", "<Key-d>"), self.next_without_saving),
			(("<Down>", "<Key-s>"), self.play_recorded),
			(("<Up>", "<Key-w>"), self.play_original),
			(("<space>",), self.toggle_recording),
			(("<Return>",), self.save_and_next),
		]
		for sequences, action in bindings:
			for sequence in sequences:
				self.root.bind(sequence, lambda _event, action=action: self._invoke_action(action))

	@staticmethod
	def _invoke_action(action: Callable[[], None]) -> str:
		action()
		return "break"

	def _open_dialog(self, key: str, title: str, geometry: str) -> tk.Toplevel | None:
		"""Create a popup, or focus the existing one and return None if it's already open."""
		existing = self._dialogs.get(key)
		if existing is not None and existing.winfo_exists():
			existing.lift()
			return None
		dialog = tk.Toplevel(self.root)
		dialog.title(title)
		dialog.transient(self.root)
		dialog.geometry(geometry)
		self._dialogs[key] = dialog
		return dialog

	# ---------- index / selection ----------

	def _load_index(self, index_path: Path) -> None:
		self.index_path = index_path
		self.items_all = load_audio_items(index_path)
		self.all_paths = [item.relative_path for item in self.items_all]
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
			self.item_var.set("No selected sounds. Open Bundles and use Custom Bundle to choose which sounds to record.")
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

	def open_selection_popup(self) -> None:
		dialog = self._open_dialog("selection", "Select Sounds", "760x560")
		if dialog is None:
			return
		frame = ttk.Frame(dialog, padding=12)
		frame.pack(fill="both", expand=True)

		ttk.Label(frame, text="Select which sounds should be included in the recording queue.", style="Card.TLabel").pack(anchor="w", pady=(0, 8))

		hide_repeat_var = tk.BooleanVar(value=self.hide_repeat_sounds)
		ttk.Checkbutton(frame, text="Hide Repeat Sounds", variable=hide_repeat_var).pack(anchor="w", pady=(0, 8))

		tree_frame = ttk.Frame(frame)
		tree_frame.pack(fill="both", expand=True)
		tree_scroll = ttk.Scrollbar(tree_frame, orient="vertical")
		tree_scroll.pack(side="right", fill="y")
		tree = ttk.Treeview(tree_frame, show="tree", yscrollcommand=tree_scroll.set)
		tree.pack(fill="both", expand=True)
		tree_scroll.config(command=tree.yview)

		node_by_item_id: dict[str, SelectionTreeNode] = {}
		working_selection = set(self.selected_paths)
		selection_root: SelectionTreeNode | None = None
		tree_paths: set[str] = set()

		def current_selection() -> set[str]:
			# paths hidden from the tree (e.g. repeat sounds) keep whatever state they had
			if selection_root is None:
				return set(working_selection)
			return (working_selection - tree_paths) | set(selection_root.collect_selected_files())

		def rebuild_tree() -> None:
			nonlocal selection_root, tree_paths, working_selection
			working_selection = current_selection()
			open_states = {node.full_path: tree.item(item_id, "open") for item_id, node in node_by_item_id.items()}
			tree.delete(*tree.get_children())
			node_by_item_id.clear()

			hide_repeat = hide_repeat_var.get()
			visible_paths = [path for path in self.all_paths if not (hide_repeat and is_repeat_sound_path(path))]
			tree_paths = set(visible_paths)
			selection_root = build_selection_tree(visible_paths, working_selection)

			def insert_node(node: SelectionTreeNode, parent: str) -> None:
				item_id = tree.insert(
					parent,
					"end",
					text=format_selection_node_text(node),
					open=open_states.get(node.full_path, not node.is_file),
				)
				node_by_item_id[item_id] = node
				for child in node.sorted_children():
					insert_node(child, item_id)

			for child in selection_root.sorted_children():
				insert_node(child, "")

		def refresh_labels() -> None:
			for item_id, node in node_by_item_id.items():
				tree.item(item_id, text=format_selection_node_text(node))

		def toggle_node(item_id: str) -> None:
			node = node_by_item_id.get(item_id)
			if node is None:
				return
			node.set_checked(not node.checked)
			node.update_parent_states()
			refresh_labels()

		# clicking the expand arrow should only expand/collapse, not toggle the checkbox
		pressed_item: str | None = None

		def on_tree_press(event: tk.Event) -> None:
			nonlocal pressed_item
			on_indicator = tree.identify_element(event.x, event.y) == "Treeitem.indicator"
			pressed_item = None if on_indicator else tree.identify_row(event.y)

		def on_tree_release(event: tk.Event) -> None:
			nonlocal pressed_item
			item_id = tree.identify_row(event.y)
			on_indicator = tree.identify_element(event.x, event.y) == "Treeitem.indicator"
			if item_id and item_id == pressed_item and not on_indicator:
				toggle_node(item_id)
			pressed_item = None

		tree.bind("<ButtonPress-1>", on_tree_press)
		tree.bind("<ButtonRelease-1>", on_tree_release)
		hide_repeat_var.trace_add("write", lambda *_: rebuild_tree())
		rebuild_tree()

		def save_selection() -> None:
			self._apply_selection(current_selection(), hide_repeat_var.get())
			dialog.destroy()

		button_frame = ttk.Frame(frame)
		button_frame.pack(fill="x", pady=(12, 0))
		ttk.Button(button_frame, text="Save Selection", command=save_selection, style="Accent.TButton").pack(side="right")
		ttk.Button(button_frame, text="Cancel", command=dialog.destroy).pack(side="right", padx=(0, 8))

	def open_bundles_popup(self) -> None:
		dialog = self._open_dialog("bundles", "Bundles", "760x560")
		if dialog is None:
			return
		frame = ttk.Frame(dialog, padding=12)
		frame.pack(fill="both", expand=True)

		ttk.Label(frame, text="Choose a developer bundle to load a curated sound selection.", style="Card.TLabel").pack(anchor="w", pady=(0, 8))

		bundle_files = bundle_file_paths(BASE_DIR)
		if not bundle_files:
			ttk.Label(frame, text="No bundles available in the project root.", style="Card.TLabel").pack(anchor="w", pady=(8, 0))
		else:
			bundle_frame = ttk.Frame(frame)
			bundle_frame.pack(fill="both", expand=True)

			canvas = tk.Canvas(bundle_frame, background="#111827", highlightthickness=0)
			scrollbar = ttk.Scrollbar(bundle_frame, orient="vertical", command=canvas.yview)
			canvas.pack(side="left", fill="both", expand=True)
			canvas.configure(yscrollcommand=scrollbar.set)

			inner_frame = ttk.Frame(canvas)
			canvas.create_window((0, 0), window=inner_frame, anchor="nw")

			def update_scrollbar_visibility() -> None:
				bbox = canvas.bbox("all")
				if bbox is None:
					return
				needs_scroll = bbox[3] - bbox[1] > max(canvas.winfo_height(), 1)
				if needs_scroll and not scrollbar.winfo_ismapped():
					scrollbar.pack(side="right", fill="y")
				elif not needs_scroll and scrollbar.winfo_ismapped():
					scrollbar.pack_forget()

			def on_inner_configure(_event: tk.Event) -> None:
				canvas.configure(scrollregion=canvas.bbox("all"))
				update_scrollbar_visibility()

			inner_frame.bind("<Configure>", on_inner_configure)
			canvas.bind("<Configure>", lambda _event: update_scrollbar_visibility())

			for bundle_index, bundle_path in enumerate(bundle_files):
				self._build_bundle_tile(inner_frame, bundle_index, bundle_path, dialog)
			for column in range(3):
				inner_frame.columnconfigure(column, weight=1)

		custom_section = ttk.Frame(frame, style="Card.TFrame", padding=12)
		custom_section.pack(fill="x", pady=(12, 0))
		custom_section.columnconfigure(0, weight=1)
		ttk.Button(custom_section, text="Custom Bundle", command=self.open_selection_popup, style="Accent.TButton").grid(row=0, column=0, sticky="e")

	def _build_bundle_tile(self, parent: ttk.Frame, index: int, bundle_path: Path, dialog: tk.Toplevel) -> None:
		bundle_data = load_bundle_definition(bundle_path)
		bundle_title = str(bundle_data.get("bundle_name") or bundle_name_from_file(bundle_path))
		bundle_description = str(bundle_data.get("description", "No description provided."))

		tile = ttk.Frame(parent, style="BundleTile.TFrame", width=220, height=160)
		tile.grid(row=index // 3, column=index % 3, padx=10, pady=10, sticky="n")
		title_label = ttk.Label(tile, text=bundle_title, style="BundleTitle.TLabel", wraplength=200, justify="center")
		title_label.place(relx=0.5, rely=0.45, anchor="center")

		def set_hover(hovered: bool) -> None:
			tile.configure(style="BundleTileHover.TFrame" if hovered else "BundleTile.TFrame")
			title_label.configure(style="BundleTitleHover.TLabel" if hovered else "BundleTitle.TLabel")

		def apply_bundle(_event: tk.Event | None = None) -> None:
			selected_raw = bundle_data.get("selected_paths")
			if not isinstance(selected_raw, list):
				messagebox.showerror(self.app_title, f"Bundle {bundle_title} is invalid or missing selected_paths.", parent=dialog)
				return
			known_paths = set(self.all_paths)
			selected = {path for path in selected_raw if isinstance(path, str) and path in known_paths}
			self._apply_selection(selected, bool(bundle_data.get("hide_repeat_sounds", False)))
			dialog.destroy()

		# moving onto the title label fires <Leave> on the tile, so check where the pointer actually is
		tile.bind("<Enter>", lambda _event: set_hover(True), add="+")
		tile.bind("<Leave>", lambda _event: set_hover(pointer_is_over(tile)), add="+")
		tile.bind("<Button-1>", apply_bundle)
		title_label.bind("<Button-1>", apply_bundle)
		Tooltip(tile, bundle_description)

	def open_skip_popup(self) -> None:
		dialog = self._open_dialog("skip", "Skip to Sound", "520x580")
		if dialog is None:
			return
		frame = ttk.Frame(dialog, padding=12)
		frame.pack(fill="both", expand=True)

		ttk.Label(frame, text="Choose a sound from the current saved selection.", style="Card.TLabel").pack(anchor="w", pady=(0, 8))

		list_frame = ttk.Frame(frame)
		list_frame.pack(fill="both", expand=True)
		scrollbar = ttk.Scrollbar(list_frame, orient="vertical")
		scrollbar.pack(side="right", fill="y")
		listbox = tk.Listbox(
			list_frame,
			yscrollcommand=scrollbar.set,
			activestyle="none",
			exportselection=False,
			selectmode="browse",
		)
		listbox.pack(fill="both", expand=True)
		scrollbar.config(command=listbox.yview)

		# self.items is already filtered by the selection and the hide-repeats toggle
		for item in self.items:
			listbox.insert("end", item.relative_path)
		if self.current_item is not None:
			listbox.selection_set(self.current_index)
			listbox.see(self.current_index)

		def go_to_selected(_event: tk.Event | None = None) -> None:
			selection = listbox.curselection()
			if not selection:
				return
			self._go_to_index(selection[0])
			dialog.destroy()

		listbox.bind("<Double-Button-1>", go_to_selected)

		button_frame = ttk.Frame(frame)
		button_frame.pack(fill="x", pady=(12, 0))
		go_button = ttk.Button(button_frame, text="Go", command=go_to_selected, style="Accent.TButton")
		go_button.pack(side="right")
		if not self.items:
			go_button.configure(state="disabled")
		ttk.Button(button_frame, text="Cancel", command=dialog.destroy).pack(side="right", padx=(0, 8))

	# ---------- background thread -> UI ----------

	def _drain_ui_queue(self) -> None:
		try:
			while True:
				self._ui_queue.get_nowait()()
		except queue.Empty:
			pass
		finally:
			self.root.after(120, self._drain_ui_queue)

	def _post_status(self, message: str) -> None:
		self._ui_queue.put(lambda: self.status_var.set(message))

	# ---------- navigation ----------

	def _set_progress(self) -> None:
		total = len(self.items)
		created = sum(1 for item in self.items if item.target_path(self.assets_root).exists())
		self.progress_var.set(f"Progress: {created}/{total} created, {total - created} remaining")

	def _collect_save_targets(self, item: AudioItem) -> list[Path]:
		if self.hide_repeat_sounds:
			group_paths = collect_repeat_sibling_paths(item.relative_path, self.all_paths)
		else:
			group_paths = [item.relative_path]
		return [self.assets_root / path for path in group_paths]

	def _find_next_unrecorded_index(self, start: int) -> int | None:
		# look forward from start first, then wrap around so skipped sounds aren't forgotten
		start = min(max(0, start), len(self.items))
		order = itertools.chain(range(start, len(self.items)), range(0, start))
		return next((i for i in order if not self.items[i].target_path(self.assets_root).exists()), None)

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
		self.recorded_canvas.show(None)
		self._refresh_durations()
		self._set_progress()
		self.record_button.configure(text="Start Recording", state="disabled")
		self.save_button.configure(state="disabled")

	def _load_current_item(self) -> None:
		item = self.current_item
		if item is None:
			return

		source_path = item.source_path(self.objects_root)
		if not source_path.exists():
			self.status_var.set(f"Source missing for {item.relative_path}: {source_path}")
			self.record_button.configure(state="disabled")
			return

		try:
			self.original_audio, self.original_rate = read_audio(source_path)
		except Exception as exc:
			self.status_var.set(f"Could not load source audio: {exc}")
			return

		peak = float(np.max(np.abs(self.original_audio))) if self.original_audio.size else 0.0
		self._waveform_reference_peak = peak if peak > 0 else 1.0

		status = f"Ready to record {item.relative_path}"
		self.recorded_audio = empty_audio()
		target_path = item.target_path(self.assets_root)
		if target_path.exists():
			try:
				self.recorded_audio, self.recorded_rate = read_audio(target_path)
				status = f"Loaded existing take for {item.relative_path}"
			except Exception:
				pass

		for variable in (self.lead_trim_var, self.tail_trim_var, self.pre_silence_var, self.post_silence_var):
			variable.set(0.0)
		self.original_canvas.show(self.original_audio, reference_peak=self._waveform_reference_peak)
		self.item_var.set(f"Current file: {item.relative_path}")
		self.record_button.configure(text="Start Recording", state="normal")
		self.apply_trim_from_sliders()
		self._set_progress()
		self.status_var.set(status)

	# ---------- trimming / alignment ----------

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

	# ---------- playback ----------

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

	# ---------- recording ----------

	def toggle_recording(self) -> None:
		if self.recording:
			self.stop_recording()
		else:
			self.start_recording()

	def start_recording(self) -> None:
		if self.current_item is None or self.recording or self._recording_thread is not None:
			return

		self._stop_playing_audio()
		self.record_button.configure(text="Stop Recording")
		self.status_var.set(f"Recording will start in {self.record_delay_ms / 1000:.2f}s. Release the trigger now.")

		def reset_after_failure() -> None:
			self._recording_thread = None
			self.record_button.configure(text="Start Recording")

		def worker() -> None:
			try:
				time.sleep(self.record_delay_ms / 1000.0)
				self._begin_input_stream()
			except Exception as exc:
				self._post_status(f"Recording failed to start: {exc}")
				self._ui_queue.put(reset_after_failure)

		self._recording_thread = threading.Thread(target=worker, daemon=True)
		self._recording_thread.start()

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

		if not chunks:
			self.status_var.set("No audio captured. Try recording again.")
			return

		self.recorded_audio = np.concatenate(chunks, axis=0).reshape(-1).astype(np.float32, copy=False)
		self.recorded_rate = self._recording_rate
		lead_samples, tail_samples = detect_silence_edges(self.recorded_audio, self.recorded_rate)
		self.lead_trim_var.set(min(MAX_TRIM_MS, lead_samples / self.recorded_rate * 1000.0))
		self.tail_trim_var.set(min(MAX_TRIM_MS, tail_samples / self.recorded_rate * 1000.0))
		self.apply_trim_from_sliders()
		self.status_var.set("Recording captured. Review the waveform, adjust trim, or retry the recording.")

	# ---------- saving / export ----------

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

	def _on_root_close(self) -> None:
		self._stop_playing_audio()
		try:
			self._close_input_stream()
		except Exception:
			pass
		self.root.destroy()


def main() -> None:
	app_title = pick_app_title(BASE_DIR)
	index_path = BASE_DIR / DEFAULT_INDEX_FILE
	assets_root = BASE_DIR / DEFAULT_ASSETS_ROOT
	objects_root = BASE_DIR / DEFAULT_OBJECTS_ROOT
	if not index_path.exists():
		raise FileNotFoundError(f"Could not find index file: {index_path}")
	if not objects_root.exists():
		raise FileNotFoundError(f"Could not find objects directory: {objects_root}")

	root = tk.Tk()
	MinecraftRedubApp(root, index_path=index_path, assets_root=assets_root, objects_root=objects_root, app_title=app_title)
	root.mainloop()


if __name__ == "__main__":
	main()
