import tkinter as tk
from tkinter import messagebox, ttk

from redub.bundles import Bundle, bundle_file_paths, load_bundle, new_bundle_path, save_bundle
from redub.config import CUSTOM_BUNDLES_DIR
from redub.repeat_sounds import is_repeat_sound_path
from redub.selection_tree import SelectionTreeNode, build_selection_tree, format_selection_node_text


class BundleEditorMixin:
	def open_bundle_editor(self, bundle: Bundle | None = None) -> None:
		is_new = bundle is None
		if bundle is None:
			bundle = Bundle(name="")
		dialog = self._open_dialog("bundle_editor", "New Custom Bundle" if is_new else "Edit Bundle", "760x640")
		if dialog is None:
			return
		frame = ttk.Frame(dialog, padding=12)
		frame.pack(fill="both", expand=True)

		details = ttk.Frame(frame)
		details.pack(fill="x", pady=(0, 8))
		details.columnconfigure(1, weight=1)
		name_var = tk.StringVar(value=bundle.name)
		description_var = tk.StringVar(value=bundle.description)
		ttk.Label(details, text="Bundle Name").grid(row=0, column=0, sticky="w", pady=(0, 6))
		name_entry = ttk.Entry(details, textvariable=name_var)
		name_entry.grid(row=0, column=1, sticky="ew", padx=(12, 0), pady=(0, 6))
		ttk.Label(details, text="Description").grid(row=1, column=0, sticky="w")
		ttk.Entry(details, textvariable=description_var).grid(row=1, column=1, sticky="ew", padx=(12, 0))

		ttk.Label(frame, text="Select which sounds this bundle should include.", style="Card.TLabel").pack(anchor="w", pady=(0, 8))

		hide_repeat_var = tk.BooleanVar(value=bundle.hide_repeat_sounds)
		ttk.Checkbutton(frame, text="Hide Repeat Sounds", variable=hide_repeat_var).pack(anchor="w", pady=(0, 8))

		tree_frame = ttk.Frame(frame)
		tree_frame.pack(fill="both", expand=True)
		tree_scroll = ttk.Scrollbar(tree_frame, orient="vertical")
		tree_scroll.pack(side="right", fill="y")
		tree = ttk.Treeview(tree_frame, show="tree", yscrollcommand=tree_scroll.set)
		tree.pack(fill="both", expand=True)
		tree_scroll.config(command=tree.yview)

		node_by_item_id: dict[str, SelectionTreeNode] = {}
		working_selection = set(bundle.selected_paths)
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

		# a finished edit is usually the end of the trip to the Bundles page, so Cancel and Save close both windows
		def close_with_bundles_page() -> None:
			dialog.destroy()
			self._close_dialog("bundles")

		def save(load_after: bool) -> None:
			name = name_var.get().strip()
			if not name:
				messagebox.showerror(self.app_title, "Give the bundle a name before saving.", parent=dialog)
				name_entry.focus_set()
				return
			other_bundles = (load_bundle(path) for path in bundle_file_paths(CUSTOM_BUNDLES_DIR) if path != bundle.path)
			if any(other is not None and other.name.casefold() == name.casefold() for other in other_bundles):
				messagebox.showerror(self.app_title, f"You already have a bundle named {name}.", parent=dialog)
				name_entry.focus_set()
				return
			edited = Bundle(
				name=name,
				description=description_var.get().strip(),
				selected_paths=current_selection(),
				hide_repeat_sounds=hide_repeat_var.get(),
				path=bundle.path or new_bundle_path(CUSTOM_BUNDLES_DIR, name),
			)
			try:
				save_bundle(edited)
			except OSError as exc:
				messagebox.showerror(self.app_title, f"Could not save the bundle: {exc}", parent=dialog)
				return
			close_with_bundles_page()
			if load_after:
				self._apply_bundle(edited)

		def delete() -> None:
			if bundle.path is None:
				return
			if not messagebox.askyesno(self.app_title, f"Delete the bundle {bundle.name}? This can't be undone.", parent=dialog):
				return
			try:
				bundle.path.unlink(missing_ok=True)
			except OSError as exc:
				messagebox.showerror(self.app_title, f"Could not delete the bundle: {exc}", parent=dialog)
				return
			dialog.destroy()
			self._refresh_bundles_popup()

		button_frame = ttk.Frame(frame)
		button_frame.pack(fill="x", pady=(12, 0))
		ttk.Button(button_frame, text="Save & Load", command=lambda: save(load_after=True), style="Accent.TButton").pack(side="right")
		ttk.Button(button_frame, text="Save", command=lambda: save(load_after=False), style="Accent.TButton").pack(side="right", padx=(0, 8))
		ttk.Button(button_frame, text="Cancel", command=close_with_bundles_page).pack(side="right", padx=(0, 8))
		if not is_new:
			ttk.Button(button_frame, text="Delete", command=delete).pack(side="left")
		name_entry.focus_set()
