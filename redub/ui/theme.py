import tkinter as tk
from tkinter import ttk


def apply_theme(root: tk.Tk) -> None:
	style = ttk.Style(root)
	style.theme_use("clam")
	style.configure("TFrame", background="#0f172a")
	style.configure("Card.TFrame", background="#111827")
	style.configure("BundleTile.TFrame", background="#111827", relief="ridge", borderwidth=1)
	style.configure("BundleTileHover.TFrame", background="#1f2937", relief="ridge", borderwidth=1)
	style.configure("TLabel", background="#0f172a", foreground="#e5e7eb", font=("Segoe UI", 10))
	style.configure("BundleTitle.TLabel", background="#111827", foreground="#e5e7eb", font=("Segoe UI", 11, "bold"))
	style.configure("BundleTitleHover.TLabel", background="#1f2937", foreground="#e5e7eb", font=("Segoe UI", 11, "bold"))
	style.configure("BundleTileLoaded.TFrame", background="#111827", relief="solid", borderwidth=2, bordercolor="#fbbf24")
	style.configure("BundleTileLoadedHover.TFrame", background="#1f2937", relief="solid", borderwidth=2, bordercolor="#fbbf24")
	style.configure("BundleLoaded.TLabel", background="#111827", foreground="#fbbf24", font=("Segoe UI", 9, "bold"))
	style.configure("BundleLoadedHover.TLabel", background="#1f2937", foreground="#fbbf24", font=("Segoe UI", 9, "bold"))
	style.configure("BundleSection.TLabel", background="#0f172a", foreground="#f8fafc", font=("Segoe UI", 11, "bold"))
	style.configure("Muted.TLabel", background="#0f172a", foreground="#94a3b8", font=("Segoe UI", 9))
	style.configure("Card.TLabel", background="#111827", foreground="#e5e7eb", font=("Segoe UI", 10))
	style.configure("Warning.TLabel", background="#111827", foreground="#f87171", font=("Segoe UI", 9, "bold"))
	style.configure("Title.TLabel", background="#0f172a", foreground="#f8fafc", font=("Segoe UI Semibold", 18))
	style.configure("TButton", padding=(12, 8), font=("Segoe UI", 10))
	style.configure("TMenubutton", padding=(12, 8), font=("Segoe UI", 10))
	style.configure("Accent.TButton", padding=(12, 8), font=("Segoe UI", 10, "bold"), foreground="#0f172a")
	# greyed out when they can't be pressed. disabled goes first so it beats hover
	disabled_colors = {
		"foreground": "#6b7280",
		"background": "#1f2937",
		"lightcolor": "#1f2937",
		"darkcolor": "#1f2937",
		"bordercolor": "#374151",
		"arrowcolor": "#6b7280",
	}

	def grey_out(style_name: str, **extra: list[tuple[str, str]]) -> None:
		parent = style_name.split(".", 1)[1] if "." in style_name else "."
		for option in {*disabled_colors, *extra}:
			current = style.map(style_name, option) or style.map(parent, option)
			kept = [tuple(spec) for spec in current if "disabled" not in spec[:-1]]
			first = [("disabled", disabled_colors[option])] if option in disabled_colors else []
			style.map(style_name, **{option: [*first, *extra.get(option, []), *kept]})

	grey_out("TButton")
	grey_out("TMenubutton") 
	#unimportant color choices to change
	grey_out("Accent.TButton", foreground=[("active", "#0f172a")], background=[("active", "#fbbf24")])
	grey_out("Horizontal.TScale", troughcolor=[("disabled", "#111827")])
	style.map("Card.TLabel", foreground=[("disabled", "#6b7280")], background=[("disabled", "#111827")])
