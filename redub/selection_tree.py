from collections.abc import Iterable
from dataclasses import dataclass, field


@dataclass(eq=False)
class SelectionTreeNode:
	name: str
	full_path: str
	parent: "SelectionTreeNode | None" = field(repr=False)
	is_file: bool
	children: "dict[str, SelectionTreeNode]" = field(default_factory=dict, repr=False)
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

	def sorted_children(self) -> "list[SelectionTreeNode]":
		return sorted(self.children.values(), key=lambda child: (not child.is_file, child.name.lower()))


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
