import tkinter as tk

from redub.app_title import pick_app_title
from redub.config import BASE_DIR, DEFAULT_ASSETS_ROOT, DEFAULT_INDEX_FILE, DEFAULT_OBJECTS_ROOT
from redub.ui.app import MinecraftRedubApp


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
