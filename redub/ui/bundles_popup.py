import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from redub.bundles import bundle_file_paths, bundle_name_from_file, load_bundle_definition
from redub.config import BASE_DIR
from redub.ui.widgets import Tooltip, pointer_is_over


class BundlesPopupMixin:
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
