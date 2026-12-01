import tkinter as tk
from tkinter import ttk

import numpy as np

from redub.audio_processing import empty_audio


def pointer_is_over(widget: tk.Misc) -> bool:
	"""True if the mouse pointer is over the widget or one of its descendants."""
	try:
		isHovering = widget.winfo_containing(*widget.winfo_pointerxy())
	except (KeyError, tk.TclError):
		return False
	while isHovering is not None:
		if isHovering == widget:
			return True
		isHovering = isHovering.master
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
		bins = min(sample_count, max(120, width)) #random number of bins i dont really care
		points_per_bin = max(1, sample_count // bins)
		amplitude = self._reference_peak if self._reference_peak > 0 else float(np.max(np.abs(self._data)))
		if amplitude <= 0:
			amplitude = 1.0
		center_y = height / 2
		step_x = width / bins

		for bin_index in range(bins):
			start = bin_index * points_per_bin
			end = sample_count if bin_index == bins - 1 else min(sample_count, start + points_per_bin)
			# this bit got shortened 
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
