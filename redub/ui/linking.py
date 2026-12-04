import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from redub.minecraft_files import (
	IndexChoice,
	assets_dir_from,
	describe_path,
	find_minecraft_assets,
	index_choices,
	index_file,
	installed_versions,
	launcher_name_for,
	newest_index_id,
)
from redub.settings import load_settings, save_settings

MAX_VERSIONS_SHOWN = 4


class LinkingMixin:
	def _resolve_sources(self) -> None:
		settings = load_settings(self.settings_path)
		notes: list[str] = []
		assets = None
		saved = settings.get("minecraft_assets")
		if saved:
			assets = assets_dir_from(Path(saved))
		if assets is None:
			found = find_minecraft_assets()
			if found is not None:
				launcher, assets = found
				settings.update(minecraft_assets=str(assets), launcher=launcher)
				save_settings(self.settings_path, settings)
			elif saved:
				notes.append(f"The linked Minecraft folder {saved} is gone. Click Link Minecraft (top right) to choose where it is now.")

		self.minecraft_assets = assets
		self.launcher_name = str(settings.get("launcher") or "Minecraft")
		self.index_choice = settings.get("index_id")  # None means always use the newest
		index = None
		if assets is not None:
			index_id = self.index_choice
			if index_id and not index_file(assets, index_id).is_file():
				notes.append(f"Asset index {index_id} isn't downloaded anymore, so the newest one is used instead.")
				index_id = None
			index_id = index_id or newest_index_id(assets)
			if index_id is None:
				notes.append(f"No asset index in {describe_path(assets)}. Launch Minecraft once so it downloads one.")
			else:
				index = index_file(assets, index_id)
			self.objects_root = assets / "objects"
		else:
			# nothing to read from, the app shows placeholders until Minecraft gets linked
			self.objects_root = None
			if not saved:
				notes.append("Couldn't find Minecraft in any launcher's usual folder. Click Link Minecraft (top right) to choose your Minecraft folder.")

		self.source_notes = notes
		self._load_index(index)
		self._update_version_button()

	def _update_version_button(self) -> None:
		if self.minecraft_assets is None:
			self.version_button.configure(text="Link Minecraft")
			self.version_tooltip.text = "Find your Minecraft install, or choose its folder"
			return
		where = f"{self.launcher_name} at {describe_path(self.minecraft_assets)}"
		if self.index_path is None:
			self.version_button.configure(text="Minecraft: no version")
			self.version_tooltip.text = where
			return
		index_id = self.index_path.stem
		versions = installed_versions(self.minecraft_assets).get(index_id, [])
		self.version_button.configure(text=f"Minecraft {versions[0]}" if versions else f"Asset index {index_id}")
		mode = "always the newest" if self.index_choice is None else "chosen"
		self.version_tooltip.text = f"{where}\nAsset index {index_id} ({mode})"

	def _on_version_button_press(self, _event: tk.Event) -> str | None:
		self.version_tooltip.hide()
		if self.version_button.instate(["disabled"]):
			return "break"  # nothin happens
		if self.minecraft_assets is None:
			self.link_minecraft_files()
			return "break"
		return None

	def _rebuild_version_menu(self) -> None:
		menu = self.version_menu
		menu.delete(0, "end")
		if self.minecraft_assets is None:
			menu.add_command(label="Link Minecraft…", command=self.link_minecraft_files)
			return
		choices = index_choices(self.minecraft_assets)
		self._version_menu_var.set(self.index_choice or "")
		newest = next((choice for choice in choices if choice.downloaded), None)
		menu.add_radiobutton(
			label=f"Always newest: {self._describe_choice(newest)}" if newest else "Always newest",
			variable=self._version_menu_var,
			value="",
			command=lambda: self._choose_index(None),
		)
		if choices:
			menu.add_separator()
		for choice in choices:
			menu.add_radiobutton(
				label=self._describe_choice(choice) + ("" if choice.downloaded else "  (launch once first)"),
				variable=self._version_menu_var,
				value=choice.index_id,
				state="normal" if choice.downloaded else "disabled",
				command=lambda choice=choice: self._choose_index(choice),
			)
		menu.add_separator()
		menu.add_command(label="Change Minecraft folder…", command=self.choose_minecraft_folder)

	def _choose_index(self, choice: IndexChoice | None) -> None:
		if self._busy_recording():
			self._version_menu_var.set(self.index_choice or "")
			return
		settings = load_settings(self.settings_path)
		settings["index_id"] = choice.index_id if choice else None
		save_settings(self.settings_path, settings)
		self._reload_sources(f"Now redubbing {self._describe_choice(choice) if choice else 'the newest version'}.")

	def _reload_sources(self, status: str) -> None:
		self._stop_playing_audio()
		self._resolve_sources()
		self._load_next_item()
		# these list the old sounds, so rebuild or close them
		self._close_dialog("skip")
		self._refresh_bundles_popup()
		self.status_var.set(status)

	def _busy_recording(self) -> bool:
		if self.recording or self._recording_thread is not None:
			self.status_var.set("Stop recording before changing Minecraft files or versions.")
			return True
		return False

	def link_minecraft_files(self) -> None:
		if self._busy_recording():
			return
		found = find_minecraft_assets()
		if found is not None:
			self._link_assets(*found)
			return
		messagebox.showinfo(self.app_title, "Couldn't find Minecraft in any launcher's usual folder. Choose your .minecraft folder (or your launcher's data folder).")
		self.choose_minecraft_folder()

	def choose_minecraft_folder(self) -> None:
		if self._busy_recording():
			return
		start = self.minecraft_assets.parent if self.minecraft_assets is not None else Path.home()
		chosen = filedialog.askdirectory(title="Choose your .minecraft folder or launcher data folder", initialdir=str(start))
		if not chosen:
			return
		assets = assets_dir_from(Path(chosen))
		if assets is None:
			messagebox.showerror(self.app_title, f"{chosen} doesn't have Minecraft's assets/indexes folder inside. Pick your .minecraft folder or your launcher's data folder.")
			return
		self._link_assets(launcher_name_for(assets), assets)

	def _link_assets(self, launcher: str, assets: Path) -> None:
		settings = load_settings(self.settings_path)
		if settings.get("minecraft_assets") != str(assets):
			settings["index_id"] = None  # a different install may not have the old version, go back to newest
		settings.update(minecraft_assets=str(assets), launcher=launcher)
		save_settings(self.settings_path, settings)
		self._reload_sources(f"Linked {launcher} at {describe_path(assets)}.")

	@staticmethod
	def _describe_choice(choice: IndexChoice) -> str:
		if not choice.versions:
			return f"asset index {choice.index_id}"
		shown = ", ".join(choice.versions[:MAX_VERSIONS_SHOWN])
		extra = len(choice.versions) - MAX_VERSIONS_SHOWN
		return f"{shown}{f' +{extra} more' if extra > 0 else ''} (index {choice.index_id})"
