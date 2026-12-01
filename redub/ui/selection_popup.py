import tkinter as tk
from tkinter import ttk

from redub.repeat_sounds import is_repeat_sound_path
from redub.selection_tree import SelectionTreeNode, build_selection_tree, format_selection_node_text


class SelectionPopupMixin:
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
