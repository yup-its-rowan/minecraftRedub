import tkinter as tk

from redub.app_title import pick_app_title
from redub.config import BASE_DIR, DEFAULT_ASSETS_ROOT
from redub.ui.app import MinecraftRedubApp


def main() -> None:
	app_title = pick_app_title(BASE_DIR)
	# the app tries to find Minecraft's index + objects itself
	root = tk.Tk()
	MinecraftRedubApp(root, assets_root=BASE_DIR / DEFAULT_ASSETS_ROOT, data_dir=BASE_DIR, app_title=app_title)
	root.mainloop()


if __name__ == "__main__":
	main()
