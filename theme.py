"""Sunset theme (dark plum + orange) applied to every page of ShopEasy."""
import tkinter as tk
from tkinter import ttk

# ---- palette -------------------------------------------------------------
BG = "#1E1226"
SURFACE = "#2A1B38"
CARD = "#36244C"
BORDER = "#4D3668"
ACCENT = "#FF8A3D"
ACCENT_HOVER = "#FFA866"
ACCENT_DARK = "#D9691F"
TEXT = "#F6EBFF"
MUTED = "#B9A2CF"
SUCCESS = "#5BD6A0"
DANGER = "#FF5C7A"
GOLD = "#FFC857"

FAMILY = "Segoe UI"
EMOJI = "Segoe UI Emoji"


def font(size=10, weight="normal"):
    return (FAMILY, size, weight)


def rupees(amount):
    return f"₹{amount:,.2f}"


def apply(root):
    """Configure ttk styles + default colours for the whole app."""
    root.configure(bg=BG)
    root.option_add("*TCombobox*Listbox.background", SURFACE)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", BG)
    root.option_add("*TCombobox*Listbox.font", font(10))
    root.option_add("*Menu.background", SURFACE)
    root.option_add("*Menu.foreground", TEXT)
    root.option_add("*Menu.activeBackground", ACCENT)
    root.option_add("*Menu.activeForeground", BG)

    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=BG, foreground=TEXT, font=font(10))
    s.configure("TFrame", background=BG)
    s.configure("TLabel", background=BG, foreground=TEXT)

    s.configure("TCombobox", fieldbackground=SURFACE, background=CARD, foreground=TEXT,
                arrowcolor=ACCENT, bordercolor=BORDER, lightcolor=SURFACE,
                darkcolor=SURFACE, padding=6)
    s.map("TCombobox", fieldbackground=[("readonly", SURFACE)],
          foreground=[("readonly", TEXT)],
          selectbackground=[("readonly", SURFACE)],
          selectforeground=[("readonly", TEXT)])

    s.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT,
                rowheight=38, borderwidth=0, font=font(10), bordercolor=SURFACE,
                lightcolor=SURFACE, darkcolor=SURFACE)
    s.configure("Treeview.Heading", background=CARD, foreground=ACCENT,
                font=font(10, "bold"), relief="flat", padding=8)
    s.map("Treeview", background=[("selected", ACCENT)], foreground=[("selected", BG)])
    s.map("Treeview.Heading", background=[("active", BORDER)])

    s.configure("Vertical.TScrollbar", background=CARD, troughcolor=BG, bordercolor=BG,
                arrowcolor=ACCENT, lightcolor=CARD, darkcolor=CARD)
    s.map("Vertical.TScrollbar", background=[("disabled", SURFACE)],
          bordercolor=[("disabled", SURFACE)])
    s.configure("Horizontal.TProgressbar", troughcolor=BG, background=ACCENT,
                bordercolor=BG, lightcolor=ACCENT, darkcolor=ACCENT)

    s.configure("TNotebook", background=SURFACE, borderwidth=0, bordercolor=SURFACE,
                lightcolor=SURFACE, darkcolor=SURFACE)
    s.configure("TNotebook.Tab", background=CARD, foreground=MUTED, padding=(28, 10),
                font=font(11, "bold"), borderwidth=0, bordercolor=CARD,
                lightcolor=CARD, darkcolor=CARD)
    s.map("TNotebook.Tab", background=[("selected", ACCENT)],
          foreground=[("selected", BG)], bordercolor=[("selected", ACCENT)],
          lightcolor=[("selected", ACCENT)], darkcolor=[("selected", ACCENT)])

    s.configure("Horizontal.TScale", background=ACCENT, troughcolor=SURFACE,
                bordercolor=BORDER, lightcolor=ACCENT, darkcolor=ACCENT)
    s.map("Horizontal.TScale", background=[("active", ACCENT_HOVER)])


# ---- reusable widgets ----------------------------------------------------
class HoverButton(tk.Button):
    """Flat button that lights up on hover. kind: primary | ghost | danger | success"""
    PALETTE = {
        "primary": (ACCENT, ACCENT_HOVER, BG),
        "ghost": (CARD, BORDER, TEXT),
        "danger": (DANGER, "#FF8099", BG),
        "success": (SUCCESS, "#85E6BD", BG),
    }

    def __init__(self, parent, text, command=None, kind="primary", **kw):
        self._bg, self._hover, fg = self.PALETTE[kind]
        kw.setdefault("padx", 16)
        kw.setdefault("pady", 8)
        kw.setdefault("highlightthickness", 0)
        super().__init__(parent, text=text, command=command, bg=self._bg, fg=fg,
                         activebackground=self._hover, activeforeground=fg,
                         relief="flat", bd=0, cursor="hand2", font=font(10, "bold"), **kw)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)

    def _enter(self, _):
        if str(self["state"]) != "disabled":
            self.config(bg=self._hover)

    def _leave(self, _):
        if str(self["state"]) != "disabled":
            self.config(bg=self._bg)

    def disable(self, text=None):
        self.config(state="disabled", bg=BORDER, fg=MUTED, cursor="arrow")
        if text:
            self.config(text=text)


def label(parent, text="", size=10, weight="normal", fg=TEXT, bg=BG, **kw):
    return tk.Label(parent, text=text, font=font(size, weight), fg=fg, bg=bg, **kw)


def make_entry(parent, show=None, width=30, **kw):
    return tk.Entry(parent, show=show or "", width=width, bg=SURFACE, fg=TEXT,
                    insertbackground=ACCENT, relief="flat", font=font(11),
                    highlightthickness=2, highlightbackground=BORDER,
                    highlightcolor=ACCENT, disabledbackground=SURFACE, **kw)


def center(win, parent, w, h):
    parent.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
    win.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
