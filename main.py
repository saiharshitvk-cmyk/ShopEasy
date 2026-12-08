"""ShopEasy - run with:  python main.py   (demo login: demo / demo123)"""
import tkinter as tk
from datetime import datetime
from tkinter import messagebox

import database as db
import theme as T
from store import LoginPage, DashboardPage, CartPage, PaymentPage, OrdersPage


class NavBar(tk.Frame):
    TABS = (("Dashboard", "🏬  Shop"), ("Cart", "🛒  Cart"), ("Orders", "📦  Orders"))

    def __init__(self, parent, app):
        super().__init__(parent, bg=T.SURFACE)
        T.label(self, "🛍 ShopEasy", size=16, weight="bold", fg=T.ACCENT, bg=T.SURFACE).pack(
            side="left", padx=(22, 26), pady=14)
        self.buttons = {}
        for key, text in self.TABS:
            b = tk.Button(self, text=text, command=lambda k=key: app.show(k), relief="flat", bd=0,
                          font=T.font(11, "bold"), bg=T.SURFACE, fg=T.MUTED,
                          activebackground=T.CARD, activeforeground=T.TEXT, padx=16, pady=10,
                          cursor="hand2", highlightthickness=0)
            b.pack(side="left", padx=2)
            self.buttons[key] = b
        T.HoverButton(self, "Logout", app.logout, kind="ghost", pady=6).pack(side="right", padx=20)
        self.user_lbl = T.label(self, "", size=10, fg=T.MUTED, bg=T.SURFACE)
        self.user_lbl.pack(side="right", padx=4)

    def set_active(self, name):
        name = name if name in self.buttons else "Cart"      # Payment belongs to the Cart flow
        for key, b in self.buttons.items():
            b.config(bg=T.CARD if key == name else T.SURFACE,
                     fg=T.ACCENT if key == name else T.MUTED)

    def set_cart_count(self, n):
        self.buttons["Cart"].config(text=f"🛒  Cart ({n})" if n else "🛒  Cart")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ShopEasy — Sunset Edition")
        self.geometry("1200x780")
        self.minsize(1050, 700)
        T.apply(self)
        db.init_db()

        self.user = None
        self.coupon = None            # (code, percent) or None
        self._toast_job = None
        self._nav_visible = False
        self._build_menu()

        # status bar (packed first so it always stays at the bottom)
        bar = tk.Frame(self, bg=T.SURFACE)
        bar.pack(side="bottom", fill="x")
        self.status = T.label(bar, "Ready", size=9, fg=T.MUTED, bg=T.SURFACE)
        self.status.pack(side="left", padx=14, pady=5)
        self.clock = T.label(bar, "", size=9, fg=T.MUTED, bg=T.SURFACE)
        self.clock.pack(side="right", padx=14)

        self.nav = NavBar(self, self)
        self.container = tk.Frame(self, bg=T.BG)
        self.container.pack(fill="both", expand=True)
        self.container.grid_rowconfigure(0, weight=1)
        self.container.grid_columnconfigure(0, weight=1)

        self.pages = {}
        for name, cls in (("Login", LoginPage), ("Dashboard", DashboardPage), ("Cart", CartPage),
                          ("Payment", PaymentPage), ("Orders", OrdersPage)):
            page = cls(self.container, self)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[name] = page

        self.bind("<Control-f>", lambda e: self._focus_search())
        self._tick()
        self.show("Login")

    # ---- menu bar
    def _build_menu(self):
        menubar = tk.Menu(self, tearoff=0)
        file_m = tk.Menu(menubar, tearoff=0)
        file_m.add_command(label="Logout", command=self.logout)
        file_m.add_separator()
        file_m.add_command(label="Exit", command=self.destroy)
        go_m = tk.Menu(menubar, tearoff=0)
        for i, (key, text) in enumerate((("Dashboard", "Shop"), ("Cart", "Cart"), ("Orders", "Orders")), 1):
            go_m.add_command(label=text, accelerator=f"Ctrl+{i}", command=lambda k=key: self._go(k))
            self.bind(f"<Control-Key-{i}>", lambda e, k=key: self._go(k))
        go_m.add_command(label="Search products", accelerator="Ctrl+F", command=self._focus_search)
        help_m = tk.Menu(menubar, tearoff=0)
        help_m.add_command(label="Demo credentials", command=lambda: messagebox.showinfo(
            "Demo credentials", "Username: demo\nPassword: demo123\n\n"
            "Coupons: SUNSET10, STUDENT15, WELCOME20\nTest card: 4242 4242 4242 4242"))
        help_m.add_command(label="About", command=lambda: messagebox.showinfo(
            "About ShopEasy", "ShopEasy 1.0\nPython + Tkinter + SQLite\nSunset theme 🌅"))
        menubar.add_cascade(label="File", menu=file_m)
        menubar.add_cascade(label="Go", menu=go_m)
        menubar.add_cascade(label="Help", menu=help_m)
        self.config(menu=menubar)

    def _go(self, name):
        if self.user:
            self.show(name)

    def _focus_search(self):
        if self.user:
            self.show("Dashboard")
            self.pages["Dashboard"].search.focus_set()

    # ---- navigation
    def show(self, name):
        if name == "Login":
            if self._nav_visible:
                self.nav.pack_forget()
                self._nav_visible = False
        elif not self._nav_visible:
            self.nav.pack(side="top", fill="x", before=self.container)
            self._nav_visible = True
        page = self.pages[name]
        if hasattr(page, "on_show"):
            page.on_show()
        page.tkraise()
        self.nav.set_active(name)

    def login(self, user):
        self.user = user
        self.coupon = None
        self.nav.user_lbl.config(text=f"👤 {user['full_name']}")
        self.update_cart_badge()
        self.show("Dashboard")
        self.toast(f"Welcome, {user['full_name'].split()[0]}!", "ok")

    def logout(self):
        if self.user is None:
            return
        self.user = None
        self.coupon = None
        self.pages["Login"].reset()
        self.show("Login")
        self.toast("You have been logged out.")

    # ---- shared helpers used by the pages
    def add_to_cart(self, pid, qty=1):
        ok, msg = db.cart_add(self.user["id"], pid, qty)
        self.toast(("🛒 " if ok else "⚠ ") + msg, "ok" if ok else "error")
        self.update_cart_badge()
        return ok

    def update_cart_badge(self):
        if self.user:
            self.nav.set_cart_count(db.cart_count(self.user["id"]))

    def toast(self, msg, kind="info"):
        colour = {"info": T.TEXT, "ok": T.SUCCESS, "error": T.DANGER}[kind]
        self.status.config(text=msg, fg=colour)
        if self._toast_job:
            self.after_cancel(self._toast_job)
        self._toast_job = self.after(4500, lambda: self.status.config(text="Ready", fg=T.MUTED))

    def _tick(self):
        self.clock.config(text=datetime.now().strftime("%a %d %b %Y   %H:%M:%S"))
        self.after(1000, self._tick)


if __name__ == "__main__":
    App().mainloop()
