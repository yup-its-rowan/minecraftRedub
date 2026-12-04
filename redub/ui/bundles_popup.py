import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import messagebox, ttk

from redub.bundles import Bundle, bundle_file_paths, bundle_name_from_file, load_bundle
from redub.config import CUSTOM_BUNDLES_DIR, DEFAULT_BUNDLES_DIR
from redub.ui.widgets import Tooltip, pointer_is_over


class BundlesPopupMixin:
	def open_bundles_popup(self) -> None:
		dialog = self._open_dialog("bundles", "Bundles", "760x560")
		if dialog is None:
			return
		self._populate_bundles_popup(dialog)

	def _refresh_bundles_popup(self) -> None:
		dialog = self._dialogs.get("bundles")
		if dialog is None or not dialog.winfo_exists():
			return
		for child in dialog.winfo_children():
			child.destroy()
		self._populate_bundles_popup(dialog)

	def _populate_bundles_popup(self, dialog: tk.Toplevel) -> None:
		frame = ttk.Frame(dialog, padding=12)
		frame.pack(fill="both", expand=True)

		ttk.Label(
			frame,
			text="Click a default bundle to load it, or click one of your custom bundles to edit or load it.",
			style="Card.TLabel",
		).pack(anchor="w", pady=(0, 8))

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
			# winfo_manager, not winfo_ismapped: before the window is first drawn a packed scrollbar still reports unmapped
			shown = bool(scrollbar.winfo_manager())
			if needs_scroll and not shown:
				scrollbar.pack(side="right", fill="y")
			elif not needs_scroll and shown:
				scrollbar.pack_forget()

		def on_inner_configure(_event: tk.Event) -> None:
			canvas.configure(scrollregion=canvas.bbox("all"))
			update_scrollbar_visibility()

		inner_frame.bind("<Configure>", on_inner_configure)
		canvas.bind("<Configure>", lambda _event: update_scrollbar_visibility())

		any_loaded = False
		default_tiles = self._build_bundle_section(inner_frame, "Default Bundles")
		for index, bundle_path in enumerate(bundle_file_paths(DEFAULT_BUNDLES_DIR)):
			any_loaded |= self._build_bundle_file_tile(default_tiles, index, bundle_path, self._apply_bundle)

		custom_tiles = self._build_bundle_section(inner_frame, "Custom Bundles")
		custom_bundle_files = bundle_file_paths(CUSTOM_BUNDLES_DIR)
		if not custom_bundle_files:
			ttk.Label(custom_tiles, text="No custom bundles yet. Use New Custom Bundle to make one.", style="Muted.TLabel").grid(
				row=0, column=0, columnspan=3, sticky="w", padx=10, pady=(4, 0)
			)
		for index, bundle_path in enumerate(custom_bundle_files):
			any_loaded |= self._build_bundle_file_tile(custom_tiles, index, bundle_path, self.open_bundle_editor)
		if not any_loaded:
			ttk.Label(frame, text="Your current recording queue doesn't match any of these bundles.", style="Muted.TLabel").pack(
				anchor="w", pady=(0, 8), before=bundle_frame
			)

		custom_section = ttk.Frame(frame, style="Card.TFrame", padding=12)
		custom_section.pack(fill="x", pady=(12, 0))
		custom_section.columnconfigure(0, weight=1)
		ttk.Button(custom_section, text="New Custom Bundle", command=self.open_bundle_editor, style="Accent.TButton").grid(row=0, column=0, sticky="e")

	@staticmethod
	def _build_bundle_section(parent: ttk.Frame, heading: str) -> ttk.Frame:
		ttk.Label(parent, text=heading, style="BundleSection.TLabel").pack(anchor="w", padx=10, pady=(8, 0))
		tiles = ttk.Frame(parent)
		tiles.pack(fill="x")
		for column in range(3):
			tiles.columnconfigure(column, weight=1, uniform="bundle_tile")  # same column widths in every section so tiles line up
		return tiles

	def _build_bundle_file_tile(self, parent: ttk.Frame, index: int, bundle_path: Path, on_open: Callable[[Bundle], None]) -> bool:
		"""Returns True if this is the currently loaded bundle."""
		bundle = load_bundle(bundle_path)
		if bundle is None:

			def show_invalid() -> None:
				messagebox.showerror(
					self.app_title,
					f"The bundle file {bundle_path} is invalid or missing selected_paths.",
					parent=self._dialogs.get("bundles"),
				)

			self._build_bundle_tile(parent, index, bundle_name_from_file(bundle_path), "This bundle file is invalid.", show_invalid)
			return False
		loaded = self._is_loaded_bundle(bundle)
		self._build_bundle_tile(parent, index, bundle.name, bundle.description, lambda: on_open(bundle), loaded)
		return loaded

	def _is_loaded_bundle(self, bundle: Bundle) -> bool:
		if self.index_path is None:
			return False
		return bundle.hide_repeat_sounds == self.hide_repeat_sounds and bundle.selected_paths & set(self.all_paths) == self.selected_paths

	@staticmethod
	def _build_bundle_tile(
		parent: ttk.Frame, index: int, title: str, description: str, on_click: Callable[[], None], loaded: bool = False
	) -> None:
		tile_style = "BundleTileLoaded" if loaded else "BundleTile"
		tile = ttk.Frame(parent, style=f"{tile_style}.TFrame", width=220, height=160)
		tile.grid(row=index // 3, column=index % 3, padx=10, pady=10, sticky="n")
		title_label = ttk.Label(tile, text=title, style="BundleTitle.TLabel", wraplength=200, justify="center")
		title_label.place(relx=0.5, rely=0.45, anchor="center")
		label_styles = {title_label: "BundleTitle"}  # each style has a matching "...Hover" variant
		if loaded:
			loaded_label = ttk.Label(tile, text="Currently loaded", style="BundleLoaded.TLabel")
			loaded_label.place(relx=0.5, rely=0.82, anchor="center")
			label_styles[loaded_label] = "BundleLoaded"
		tooltip = Tooltip(tile, description or "No description provided.")

		def set_hover(hovered: bool) -> None:
			suffix = "Hover" if hovered else ""
			tile.configure(style=f"{tile_style}{suffix}.TFrame")
			for label, label_style in label_styles.items():
				label.configure(style=f"{label_style}{suffix}.TLabel")

		def click(_event: tk.Event) -> None:
			# the click may open a window over the tile, so don't leave its tooltip hanging around
			tooltip.hide()
			on_click()

		# moving onto the title label fires <Leave> on the tile, so check where the pointer actually is
		tile.bind("<Enter>", lambda _event: set_hover(True), add="+")
		tile.bind("<Leave>", lambda _event: set_hover(pointer_is_over(tile)), add="+")
		tile.bind("<Button-1>", click)
		for label in label_styles:
			label.bind("<Button-1>", click)
			label.bind("<Motion>", lambda _event: tooltip.follow_pointer(), add="+")

	def _apply_bundle(self, bundle: Bundle) -> None:
		if self.index_path is None:
			messagebox.showinfo(self.app_title, "Link your Minecraft files first so there are sounds to load.", parent=self._dialogs.get("bundles"))
			return
		known_paths = set(self.all_paths)
		self._apply_selection(bundle.selected_paths & known_paths, bundle.hide_repeat_sounds)
		self._close_dialog("bundles")
