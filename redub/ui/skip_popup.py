import tkinter as tk
from tkinter import ttk


class SkipPopupMixin:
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

		# self.items is already filtered by the selection and the hiderepeats toggle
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
