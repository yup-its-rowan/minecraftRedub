import queue
import threading
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import ttk

import numpy as np
import sounddevice as sd

from redub.audio_items import AudioItem
from redub.audio_processing import empty_audio
from redub.config import APP_TITLE, BASE_DIR, DEFAULT_RECORD_DELAY_SECONDS, DEFAULT_SAMPLE_RATE, SETTINGS_FILE
from redub.ui.bundle_editor import BundleEditorMixin
from redub.ui.bundles_popup import BundlesPopupMixin
from redub.ui.linking import LinkingMixin
from redub.ui.navigation import NavigationMixin
from redub.ui.playback import PlaybackMixin
from redub.ui.recording import RecordingMixin
from redub.ui.saving import SavingMixin
from redub.ui.skip_popup import SkipPopupMixin
from redub.ui.sound_queue import SoundQueueMixin
from redub.ui.theme import apply_theme
from redub.ui.trimming import TrimmingMixin
from redub.ui.widgets import Tooltip, WaveformCanvas


class MinecraftRedubApp(
	SoundQueueMixin,
	NavigationMixin,
	TrimmingMixin,
	PlaybackMixin,
	RecordingMixin,
	SavingMixin,
	BundlesPopupMixin,
	BundleEditorMixin,
	SkipPopupMixin,
	LinkingMixin,
):
	def __init__(
		self,
		root: tk.Tk,
		assets_root: Path,
		data_dir: Path = BASE_DIR,
		settings_path: Path = SETTINGS_FILE,
		app_title: str = APP_TITLE,
	) -> None:
		self.root = root
		self.app_title = app_title
		self.assets_root = assets_root
		self.data_dir = data_dir
		self.settings_path = settings_path
		self.objects_root: Path | None = None
		self.minecraft_assets: Path | None = None
		self.launcher_name = "Minecraft"
		self.index_choice: str | None = None
		self.source_notes: list[str] = []

		self.index_path: Path | None = None
		self.index_error = ""
		self.items_all: list[AudioItem] = []
		self.all_paths: list[str] = []
		self.repeat_groups: dict[tuple[str, str, str], list[str]] = {}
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
		self.missing_files_var = tk.StringVar(value="")
		self._version_menu_var = tk.StringVar(value="")
		self._recorded_count = 0  # sounds in the current queue that already have a take, set by _set_progress
		self.warning_var = tk.StringVar(value="")
		self.progress_var = tk.StringVar(value="")
		self.item_var = tk.StringVar(value="")
		self.original_duration_var = tk.StringVar(value="Original: --")

		self._build_ui()
		self.root.protocol("WM_DELETE_WINDOW", self._on_root_close)
		self._resolve_sources()
		self.root.after(100, self._drain_ui_queue)
		self.root.after(150, self._load_next_item)

	def _build_ui(self) -> None:
		self.root.title(self.app_title)
		self.root.geometry("1180x860")
		self.root.minsize(1080, 780)
		self.root.configure(background="#0f172a")
		apply_theme(self.root)

		outer = ttk.Frame(self.root, padding=16)
		outer.pack(fill="both", expand=True)

		self._build_header(outer)
		self._build_status_bar(outer)
		self._build_controls(outer)
		self._build_trim_panel(outer)
		self._build_waveforms(outer)
		self._build_footer(outer)
		self._bind_keyboard_shortcuts()

	def _build_header(self, outer: ttk.Frame) -> None:
		header = ttk.Frame(outer)
		header.pack(fill="x", pady=(0, 12))
		title_row = ttk.Frame(header)
		title_row.pack(fill="x")
		ttk.Label(title_row, text="minecraft redub", style="Title.TLabel").pack(side="left", anchor="w")
		header_actions = ttk.Frame(title_row)
		header_actions.pack(side="right", anchor="e")
		self.export_button = ttk.Button(header_actions, text="Export Zip", command=self.export_zip, takefocus=False)
		self.export_button.pack(side="right", padx=(8, 0))
		ttk.Button(header_actions, text="Bundles", command=self.open_bundles_popup, takefocus=False).pack(side="right", padx=(8, 0))
		self.skip_button = ttk.Button(header_actions, text="Skip To", command=self.open_skip_popup, takefocus=False)
		self.skip_button.pack(side="right", padx=(8, 0))
		#dropdown time
		self.version_button = ttk.Menubutton(header_actions, text="Link Minecraft", takefocus=False)
		self.version_menu = tk.Menu(self.version_button, tearoff=False, postcommand=self._rebuild_version_menu)
		self.version_button["menu"] = self.version_menu
		self.version_button.bind("<Button-1>", self._on_version_button_press)
		self.version_tooltip = Tooltip(self.version_button, "")
		self.version_button.pack(side="right", padx=(8, 0))
		ttk.Label(header, text="redub the 'craft w/ a resource pack", style="Muted.TLabel").pack(side="top", anchor="w", pady=(4, 0), padx=(12, 0))

	def _build_status_bar(self, outer: ttk.Frame) -> None:
		status_bar = ttk.Frame(outer, style="Card.TFrame", padding=12)
		status_bar.pack(fill="x", pady=(0, 12))
		ttk.Label(status_bar, textvariable=self.item_var, style="Card.TLabel").pack(anchor="w")
		ttk.Label(status_bar, textvariable=self.progress_var, style="Card.TLabel").pack(anchor="w", pady=(2, 0))
		ttk.Label(status_bar, textvariable=self.status_var, style="Card.TLabel").pack(anchor="w", pady=(2, 0))
		ttk.Label(status_bar, textvariable=self.warning_var, style="Warning.TLabel").pack(anchor="w", pady=(2, 0))
		self.missing_files_label = ttk.Label(status_bar, textvariable=self.missing_files_var, style="Warning.TLabel")

	def _build_controls(self, outer: ttk.Frame) -> None:
		controls = ttk.Frame(outer)
		controls.pack(fill="x", pady=(0, 12))

		left_controls = ttk.Frame(controls, style="Card.TFrame", padding=12)
		left_controls.pack(side="left", fill="both", expand=True, padx=(0, 6))
		right_controls = ttk.Frame(controls, style="Card.TFrame", padding=12)
		right_controls.pack(side="left", fill="both", expand=True, padx=(6, 0))

		ttk.Label(left_controls, text="Source Audio", style="Card.TLabel", font=("Segoe UI", 11, "bold")).pack(anchor="w")
		ttk.Label(left_controls, textvariable=self.original_duration_var, style="Card.TLabel").pack(anchor="w", pady=(2, 0))
		self.play_original_button = ttk.Button(left_controls, text="Play Original", command=self.play_original, style="Accent.TButton", takefocus=False)
		self.play_original_button.pack(anchor="w", pady=(10, 0))
		self.record_button = ttk.Button(left_controls, text="Start Recording", command=self.toggle_recording, style="Accent.TButton", takefocus=False)
		self.record_button.pack(anchor="w", pady=(8, 0))

		buttons = ttk.Frame(right_controls, style="Card.TFrame")
		buttons.pack(anchor="w", fill="x")
		self.previous_button = ttk.Button(buttons, text="Previous", command=self.load_previous_item, style="Accent.TButton", takefocus=False)
		self.previous_button.pack(side="left", padx=(0, 8))
		self.play_recorded_button = ttk.Button(buttons, text="Play Recorded", command=self.play_recorded, style="Accent.TButton", takefocus=False)
		self.play_recorded_button.pack(side="left", padx=(0, 8))
		self.next_button = ttk.Button(buttons, text="Next But Dont Save", command=self.next_without_saving, style="Accent.TButton", takefocus=False)
		self.next_button.pack(side="left", padx=(0, 8))
		self.save_button = ttk.Button(buttons, text="Save & Next", command=self.save_and_next, style="Accent.TButton", takefocus=False)
		self.save_button.pack(side="right")

	def _build_trim_panel(self, outer: ttk.Frame) -> None:
		trim_panel = ttk.Frame(outer, style="Card.TFrame", padding=12)
		trim_panel.pack(fill="x", pady=(0, 12))
		ttk.Label(trim_panel, text="Trim Controls", style="Card.TLabel", font=("Segoe UI", 11, "bold")).pack(anchor="w")

		# one grid for all four sliders so they line up
		trim_grid = ttk.Frame(trim_panel, style="Card.TFrame")
		trim_grid.pack(fill="x", pady=(8, 0))
		trim_grid.columnconfigure(1, weight=1)

		# slider ranges get rescaled to the loaded clips in apply_trim_from_sliders
		self._slider_labels: dict[ttk.Scale, tuple[ttk.Label, ...]] = {}  # greyed out along with their slider

		def add_slider(row: int, text: str, variable: tk.DoubleVar, changed: str | None) -> tuple[ttk.Scale, ttk.Label]:
			name_label = ttk.Label(trim_grid, text=text, style="Card.TLabel")
			name_label.grid(row=row, column=0, sticky="w", pady=(0, 4))
			scale = ttk.Scale(trim_grid, from_=0, to=1, variable=variable, command=lambda _value: self.apply_trim_from_sliders(changed=changed))
			scale.grid(row=row, column=1, sticky="ew", padx=(12, 8), pady=(0, 4))
			# fixed width so the number changing doesn't resize the slider while dragging it
			value_label = ttk.Label(trim_grid, text="0", style="Card.TLabel", width=8, anchor="e")
			value_label.grid(row=row, column=2, sticky="e", pady=(0, 4))
			self._slider_labels[scale] = (name_label, value_label)
			return scale, value_label

		self.lead_scale, self.lead_value_label = add_slider(0, "Lead Trim (ms)", self.lead_trim_var, None)
		self.tail_scale, self.tail_value_label = add_slider(1, "Tail Trim (ms)", self.tail_trim_var, None)
		ttk.Label(trim_grid, text="Silence Placement (ms)", style="Card.TLabel", font=("Segoe UI", 10, "bold")).grid(row=2, column=0, columnspan=3, sticky="w", pady=(10, 4))
		self.pre_scale, self.pre_value_label = add_slider(3, "Pre-Silence (ms)", self.pre_silence_var, "pre")
		self.post_scale, self.post_value_label = add_slider(4, "Post-Silence (ms)", self.post_silence_var, "post")

	def _build_waveforms(self, outer: ttk.Frame) -> None:
		waveforms = ttk.Frame(outer)
		waveforms.pack(fill="both", expand=True)
		self.original_canvas = WaveformCanvas(waveforms, "Original Waveform", "#38bdf8")
		self.original_canvas.pack(side="left", fill="both", expand=True, padx=(0, 6))
		self.recorded_canvas = WaveformCanvas(waveforms, "Recorded Waveform", "#f59e0b")
		self.recorded_canvas.pack(side="left", fill="both", expand=True, padx=(6, 0))

	def _build_footer(self, outer: ttk.Frame) -> None:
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

	def _refresh_button_states(self) -> None:
		"""Grey out every button that wouldn't do anything right now. Call after anything that changes what's loaded."""
		recording = self.recording or self._recording_thread is not None
		has_original = self.current_item is not None and self.original_audio.size > 0
		enabled = {
			self.play_original_button: self.original_audio.size > 0,
			self.play_recorded_button: self._current_take().size > 0,
			self.previous_button: bool(self.items) and self.current_index > 0,
			self.next_button: self.current_index < len(self.items) - 1,
			# while recording this turns into stop, so its always on
			self.record_button: recording or has_original,
			self.save_button: has_original and self.recorded_audio.size > 0 and not self.trim_too_long,
			self.skip_button: bool(self.items),
			self.export_button: self._recorded_count > 0,
			# can't switch mid record
			self.version_button: not recording,
		}
		for button, can_press in enabled.items():
			button.state(["!disabled"] if can_press else ["disabled"])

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
	
	#alr this is cause its annoying closing twice
	def _close_dialog(self, key: str) -> None:
		dialog = self._dialogs.pop(key, None)
		if dialog is not None and dialog.winfo_exists():
			dialog.destroy()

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

	def _on_root_close(self) -> None:
		self._stop_playing_audio()
		try:
			self._close_input_stream()
		except Exception:
			pass
		self.root.destroy()
