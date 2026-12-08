"""The five screens of ShopEasy: Login, Dashboard, Cart, Payment, Orders."""
import re
import tkinter as tk
from datetime import datetime
from tkinter import ttk, messagebox, filedialog

import database as db
import theme as T
from theme import HoverButton, make_entry, label, rupees

GST_RATE = 0.18
SHIPPING_FEE = 49
FREE_SHIPPING_ABOVE = 999


# =========================================================================
# helpers
# =========================================================================
def calc_totals(items, percent=0):
    subtotal = sum(i["price"] * i["qty"] for i in items)
    discount = round(subtotal * percent / 100, 2)
    taxable = subtotal - discount
    shipping = 0 if (subtotal == 0 or taxable >= FREE_SHIPPING_ABOVE) else SHIPPING_FEE
    tax = round(taxable * GST_RATE, 2)
    return {"subtotal": subtotal, "discount": discount, "shipping": shipping,
            "tax": tax, "total": round(taxable + shipping + tax, 2)}


def receipt_text(order, items, customer):
    w = 46
    out = ["SHOPEASY - ORDER RECEIPT", "=" * w,
           f"Order #   : {order['id']:05d}",
           f"Date      : {order['created_at']}",
           f"Customer  : {customer}",
           f"Payment   : {order['payment_method']}",
           f"Ship to   : {order['address']}", "-" * w]
    for it in items:
        out.append(f"{it['name'][:20]:<20}{it['qty']:>3} x {it['price']:>8,.2f}"
                   f"{it['qty'] * it['price']:>10,.2f}")
    out.append("-" * w)
    for key, text in (("subtotal", "Subtotal"), ("discount", "Discount"),
                      ("shipping", "Shipping"), ("tax", "GST (18%)")):
        out.append(f"{text:<30}{order[key]:>16,.2f}")
    out += ["=" * w, f"{'TOTAL (INR)':<30}{order['total']:>16,.2f}", "=" * w,
            "Thank you for shopping with ShopEasy!"]
    return "\n".join(out)


def luhn_ok(number):
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def field(parent, caption, bg=T.SURFACE, show=None, **kw):
    label(parent, caption, size=9, weight="bold", fg=T.MUTED, bg=bg).pack(anchor="w")
    e = make_entry(parent, show=show, **kw)
    e.pack(fill="x", ipady=7, pady=(3, 11))
    return e


def grid_field(parent, caption, row, col, span=1, bg=T.BG, **kw):
    label(parent, caption, size=9, weight="bold", fg=T.MUTED, bg=bg).grid(
        row=row, column=col, columnspan=span, sticky="w", padx=8, pady=(8, 0))
    e = make_entry(parent, **kw)
    e.grid(row=row + 1, column=col, columnspan=span, sticky="ew", padx=8, ipady=6)
    return e


def summary_rows(parent, bg):
    labels = {}
    frame = tk.Frame(parent, bg=bg)
    frame.pack(fill="x", pady=(10, 0))
    frame.columnconfigure(0, weight=1)
    rows = [("subtotal", "Subtotal"), ("discount", "Discount"), ("shipping", "Shipping"),
            ("tax", "GST (18%)"), ("total", "Total")]
    for r, (key, text) in enumerate(rows):
        big = key == "total"
        label(frame, text, size=12 if big else 10, weight="bold" if big else "normal",
              fg=T.TEXT if big else T.MUTED, bg=bg).grid(row=r, column=0, sticky="w", pady=3)
        labels[key] = label(frame, "", size=15 if big else 10, weight="bold" if big else "normal",
                            fg=T.ACCENT if big else T.TEXT, bg=bg)
        labels[key].grid(row=r, column=1, sticky="e")
    return labels


def fill_summary(labels, t):
    labels["subtotal"].config(text=rupees(t["subtotal"]))
    has_disc = t["discount"] > 0
    labels["discount"].config(text=f"− {rupees(t['discount'])}" if has_disc else "—",
                              fg=T.SUCCESS if has_disc else T.TEXT)
    free = t["shipping"] == 0
    labels["shipping"].config(text="FREE" if free else rupees(t["shipping"]),
                              fg=T.SUCCESS if free else T.TEXT)
    labels["tax"].config(text=rupees(t["tax"]))
    labels["total"].config(text=rupees(t["total"]))


class ScrollFrame(tk.Frame):
    """Vertically scrollable frame (Canvas + Scrollbar) with mouse-wheel support."""

    def __init__(self, parent):
        super().__init__(parent, bg=T.BG)
        self.canvas = tk.Canvas(self, bg=T.BG, highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=T.BG)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(
            self._win, width=e.width))
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind_all(seq, self._wheel, add="+")

    def _wheel(self, e):
        if not self.winfo_viewable() or self.inner.winfo_reqheight() <= self.canvas.winfo_height():
            return
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except KeyError:
            return
        while w is not None and w is not self:
            w = w.master
        if w is None:
            return
        step = -1 if (e.num == 4 or getattr(e, "delta", 0) > 0) else 1
        self.canvas.yview_scroll(step * 2, "units")


# =========================================================================
# 1. LOGIN
# =========================================================================
class LoginPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=T.BG)
        self.app = app

        art = tk.Canvas(self, bg=T.SURFACE, width=460, highlightthickness=0)
        art.pack(side="left", fill="y")
        art.bind("<Configure>", lambda e: self._draw(art))

        right = tk.Frame(self, bg=T.BG)
        right.pack(side="left", fill="both", expand=True)
        box = tk.Frame(right, bg=T.SURFACE, highlightthickness=1, highlightbackground=T.BORDER)
        box.place(relx=0.5, rely=0.5, anchor="center")
        self.nb = ttk.Notebook(box)
        self.nb.pack(padx=2, pady=2)
        self.nb.add(self._login_tab(), text="Sign in")
        self.nb.add(self._register_tab(), text="Create account")

    # ---- artwork: a retro sunset drawn on a Canvas
    def _draw(self, c):
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        cx, cy, r = w / 2, h * 0.62, 150
        c.create_oval(cx - r - 45, cy - r - 45, cx + r + 45, cy + r + 45, fill="#3A2450", outline="")
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=T.ACCENT, outline="")
        for i in range(1, 7):
            y = cy + 8 + i * 22
            c.create_rectangle(cx - r - 5, y, cx + r + 5, y + 2 + i * 2, fill=T.SURFACE, outline="")
        c.create_rectangle(0, cy + r, w, h, fill=T.SURFACE, outline="")
        c.create_text(w / 2, 95, text="🛍  ShopEasy", fill=T.ACCENT, font=(T.FAMILY, 34, "bold"))
        c.create_text(w / 2, 145, text="Shopping, made sunset-smooth.", fill=T.MUTED,
                      font=(T.FAMILY, 13))
        c.create_text(w / 2, h - 36, text="Python  •  Tkinter  •  SQLite", fill=T.MUTED,
                      font=(T.FAMILY, 10))

    def _login_tab(self):
        f = tk.Frame(self.nb, bg=T.SURFACE, padx=40, pady=28)
        tk.Frame(f, bg=T.SURFACE, height=44).pack()
        label(f, "Welcome back 👋", size=21, weight="bold", bg=T.SURFACE).pack(anchor="w")
        label(f, "Sign in to continue shopping", fg=T.MUTED, bg=T.SURFACE).pack(anchor="w", pady=(0, 18))
        self.l_user = field(f, "USERNAME", width=34)
        self.l_pass = field(f, "PASSWORD", show="•", width=34)
        self.show_pw = tk.BooleanVar(value=False)
        tk.Checkbutton(f, text="Show password", variable=self.show_pw, command=self._toggle_pw,
                       bg=T.SURFACE, fg=T.TEXT, selectcolor=T.BG, activebackground=T.SURFACE,
                       activeforeground=T.ACCENT, font=T.font(9), bd=0,
                       highlightthickness=0).pack(anchor="w")
        self.l_msg = label(f, "", size=9, fg=T.DANGER, bg=T.SURFACE)
        self.l_msg.pack(anchor="w", pady=(8, 4))
        HoverButton(f, "Sign in  →", self._login, pady=10).pack(fill="x")
        label(f, "Demo account:  demo / demo123", size=9, fg=T.MUTED, bg=T.SURFACE).pack(pady=(14, 0))
        for e in (self.l_user, self.l_pass):
            e.bind("<Return>", self._login)
        return f

    def _register_tab(self):
        f = tk.Frame(self.nb, bg=T.SURFACE, padx=40, pady=28)
        label(f, "Join ShopEasy ✨", size=21, weight="bold", bg=T.SURFACE).pack(anchor="w")
        label(f, "Takes less than a minute", fg=T.MUTED, bg=T.SURFACE).pack(anchor="w", pady=(0, 14))
        self.r_name = field(f, "FULL NAME", width=34)
        self.r_email = field(f, "EMAIL", width=34)
        self.r_user = field(f, "USERNAME", width=34)
        self.r_pass = field(f, "PASSWORD (min 6 characters)", show="•", width=34)
        self.r_pass2 = field(f, "CONFIRM PASSWORD", show="•", width=34)
        self.r_msg = label(f, "", size=9, fg=T.DANGER, bg=T.SURFACE)
        self.r_msg.pack(anchor="w", pady=(0, 4))
        HoverButton(f, "Create account", self._register, pady=10).pack(fill="x")
        return f

    def _toggle_pw(self):
        self.l_pass.config(show="" if self.show_pw.get() else "•")

    @staticmethod
    def _say(lbl, text, ok=False):
        lbl.config(text=text, fg=T.SUCCESS if ok else T.DANGER)

    def _login(self, _event=None):
        u, p = self.l_user.get().strip(), self.l_pass.get()
        if not u or not p:
            return self._say(self.l_msg, "Enter both username and password.")
        user = db.verify_user(u, p)
        if user is None:
            self.l_pass.delete(0, "end")
            return self._say(self.l_msg, "Incorrect username or password.")
        self.l_msg.config(text="")
        self.app.login(user)

    def _register(self):
        name, email = self.r_name.get().strip(), self.r_email.get().strip()
        user, pw, pw2 = self.r_user.get().strip(), self.r_pass.get(), self.r_pass2.get()
        if len(name) < 2:
            return self._say(self.r_msg, "Please enter your full name.")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", email):
            return self._say(self.r_msg, "Enter a valid email address.")
        if not re.fullmatch(r"[A-Za-z0-9_]{3,20}", user):
            return self._say(self.r_msg, "Username: 3-20 letters, digits or _ only.")
        if len(pw) < 6:
            return self._say(self.r_msg, "Password must be at least 6 characters.")
        if pw != pw2:
            return self._say(self.r_msg, "Passwords do not match.")
        ok, msg = db.create_user(user, name, email, pw)
        if not ok:
            return self._say(self.r_msg, msg)
        for e in (self.r_name, self.r_email, self.r_user, self.r_pass, self.r_pass2):
            e.delete(0, "end")
        self.r_msg.config(text="")
        self.nb.select(0)
        self.l_user.delete(0, "end")
        self.l_user.insert(0, user)
        self.l_pass.focus_set()
        self._say(self.l_msg, "Account created! Sign in to continue.", ok=True)

    def reset(self):
        self.l_pass.delete(0, "end")
        self.show_pw.set(False)
        self._toggle_pw()
        self.nb.select(0)

    def on_show(self):
        self.l_user.focus_set()


# =========================================================================
# 2. DASHBOARD (products)
# =========================================================================
class DashboardPage(tk.Frame):
    COLS = 3

    def __init__(self, parent, app):
        super().__init__(parent, bg=T.BG)
        self.app = app
        self._job = None
        self._ready = False

        banner = tk.Frame(self, bg=T.CARD)
        banner.pack(fill="x", padx=24, pady=(18, 10))
        self.hello = label(banner, "", size=17, weight="bold", bg=T.CARD)
        self.hello.pack(side="left", padx=20, pady=14)
        label(banner, "✨ Use code SUNSET10 at checkout for 10% off", size=11, weight="bold",
              fg=T.ACCENT, bg=T.CARD).pack(side="right", padx=20)

        bar = tk.Frame(self, bg=T.BG)
        bar.pack(fill="x", padx=24, pady=6)
        self.q = tk.StringVar()
        self.search = make_entry(bar, width=26, textvariable=self.q)
        self.search.pack(side="left", ipady=6)
        self.q.trace_add("write", lambda *_: self._schedule())

        self.cat = ttk.Combobox(bar, values=["All"] + db.get_categories(), state="readonly", width=13)
        self.cat.set("All")
        self.cat.pack(side="left", padx=(12, 0), ipady=3)
        self.sort = ttk.Combobox(bar, values=db.SORT_OPTIONS, state="readonly", width=18)
        self.sort.set("Featured")
        self.sort.pack(side="left", padx=(12, 0), ipady=3)
        for cb in (self.cat, self.sort):
            cb.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        top = db.max_price()
        self.price = tk.DoubleVar(value=top)
        self.price_lbl = label(bar, "", size=10, weight="bold", fg=T.ACCENT)
        self.price_lbl.pack(side="right")
        ttk.Scale(bar, from_=0, to=top, orient="horizontal", variable=self.price, length=170,
                  style="Horizontal.TScale",
                  command=lambda v: self._schedule()).pack(side="right", padx=10)
        label(bar, "Max price", size=9, fg=T.MUTED).pack(side="right")

        self.count = label(self, "", size=10, fg=T.MUTED)
        self.count.pack(anchor="w", padx=26, pady=(6, 0))
        self.grid_area = ScrollFrame(self)
        self.grid_area.pack(fill="both", expand=True, padx=(18, 12), pady=(0, 8))
        self._ready = True

    def _schedule(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(150, self.refresh)

    def on_show(self):
        first = self.app.user["full_name"].split()[0]
        self.hello.config(text=f"Hello, {first}! 👋  What are we shopping for?")
        self.refresh()

    def refresh(self):
        if not self._ready:
            return
        self._job = None
        cap = int(round(self.price.get() / 100.0) * 100)
        self.price_lbl.config(text=f"Up to ₹{cap:,}")
        inner = self.grid_area.inner
        for w in inner.winfo_children():
            w.destroy()
        products = db.get_products(self.q.get().strip(), self.cat.get(),
                                   cap, self.sort.get())
        self.count.config(text=f"{len(products)} product{'s' if len(products) != 1 else ''} found")
        if not products:
            label(inner, "😕  No products match your filters.", size=14, fg=T.MUTED).grid(
                row=0, column=0, pady=60)
        for c in range(self.COLS):
            inner.columnconfigure(c, weight=1, uniform="col")
        for i, p in enumerate(products):
            self._card(inner, p).grid(row=i // self.COLS, column=i % self.COLS,
                                      padx=8, pady=8, sticky="nsew")
        self.grid_area.canvas.yview_moveto(0)

    def _card(self, parent, p):
        card = tk.Frame(parent, bg=T.CARD, highlightthickness=1, highlightbackground=T.BORDER)
        art = tk.Frame(card, bg=T.SURFACE)
        art.pack(fill="x")
        tk.Label(art, text=p["icon"], font=(T.EMOJI, 42), bg=T.SURFACE, fg=T.TEXT).pack(pady=12)
        body = tk.Frame(card, bg=T.CARD, padx=14, pady=10)
        body.pack(fill="both", expand=True)

        label(body, p["category"].upper(), size=8, weight="bold", fg=T.ACCENT, bg=T.CARD).pack(anchor="w")
        name = label(body, p["name"], size=12, weight="bold", bg=T.CARD, cursor="hand2",
                     anchor="w", justify="left", wraplength=230)
        name.pack(anchor="w")
        name.bind("<Button-1>", lambda e, p=p: self._details(p))
        name.bind("<Enter>", lambda e, w=name: w.config(fg=T.ACCENT))
        name.bind("<Leave>", lambda e, w=name: w.config(fg=T.TEXT))
        stars = "★" * round(p["rating"]) + "☆" * (5 - round(p["rating"]))
        label(body, f"{stars}  {p['rating']:.1f}", fg=T.GOLD, bg=T.CARD).pack(anchor="w", pady=2)

        info = tk.Frame(body, bg=T.CARD)
        info.pack(fill="x", pady=(2, 8))
        label(info, rupees(p["price"]), size=15, weight="bold", bg=T.CARD).pack(side="left")
        if p["stock"] == 0:
            txt, col = "Out of stock", T.DANGER
        elif p["stock"] <= 5:
            txt, col = f"Only {p['stock']} left!", T.GOLD
        else:
            txt, col = f"{p['stock']} in stock", T.SUCCESS
        label(info, txt, size=9, weight="bold", fg=col, bg=T.CARD).pack(side="right")

        row = tk.Frame(body, bg=T.CARD)
        row.pack(fill="x")
        spin = tk.Spinbox(row, from_=1, to=max(1, min(p["stock"], 10)), width=3, justify="center",
                          font=T.font(11), bg=T.SURFACE, fg=T.TEXT, buttonbackground=T.BORDER,
                          insertbackground=T.ACCENT, relief="flat", highlightthickness=1,
                          highlightbackground=T.BORDER, state="readonly",
                          readonlybackground=T.SURFACE, disabledbackground=T.SURFACE,
                          disabledforeground=T.MUTED)
        spin.pack(side="left", ipady=5)
        btn = HoverButton(row, "🛒  Add to cart", pady=6,
                          command=lambda: self._add(p["id"], spin))
        btn.pack(side="left", fill="x", expand=True, padx=(8, 0))
        if p["stock"] == 0:
            btn.disable("Unavailable")
            spin.config(state="disabled")
        return card

    def _add(self, pid, spin):
        try:
            qty = int(spin.get())
        except ValueError:
            qty = 1
        self.app.add_to_cart(pid, qty)

    def _details(self, p):
        root = self.winfo_toplevel()
        top = tk.Toplevel(self)
        top.title(p["name"])
        top.configure(bg=T.SURFACE)
        top.transient(root)
        top.resizable(False, False)
        T.center(top, root, 440, 440)
        tk.Label(top, text=p["icon"], font=(T.EMOJI, 56), bg=T.SURFACE, fg=T.TEXT).pack(pady=(22, 6))
        label(top, p["name"], size=18, weight="bold", bg=T.SURFACE).pack()
        label(top, f"{p['category']}  •  ★ {p['rating']:.1f}", fg=T.MUTED, bg=T.SURFACE).pack(pady=4)
        label(top, p["description"], bg=T.SURFACE, wraplength=380, justify="center").pack(pady=10)
        label(top, rupees(p["price"]), size=20, weight="bold", fg=T.ACCENT, bg=T.SURFACE).pack()
        row = tk.Frame(top, bg=T.SURFACE)
        row.pack(pady=18)
        add = HoverButton(row, "Add to cart", command=lambda: (self.app.add_to_cart(p["id"], 1),
                                                               top.destroy()))
        add.pack(side="left", padx=6)
        if p["stock"] == 0:
            add.disable("Out of stock")
        HoverButton(row, "Close", top.destroy, kind="ghost").pack(side="left", padx=6)


# =========================================================================
# 3. CART
# =========================================================================
class CartPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=T.BG)
        self.app = app

        left = tk.Frame(self, bg=T.BG)
        left.pack(side="left", fill="both", expand=True, padx=(24, 12), pady=18)
        label(left, "Your Cart 🛒", size=20, weight="bold").pack(anchor="w", pady=(0, 10))

        wrap = tk.Frame(left, bg=T.SURFACE)
        wrap.pack(fill="both", expand=True)
        cols = (("name", "Product", 300, "w"), ("price", "Price", 110, "e"),
                ("qty", "Qty", 70, "center"), ("total", "Total", 120, "e"))
        self.tree = ttk.Treeview(wrap, columns=[c[0] for c in cols], show="headings",
                                 selectmode="browse")
        for key, text, width, anchor in cols:
            self.tree.heading(key, text=text)
            self.tree.column(key, width=width, anchor=anchor)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Delete>", lambda e: self._remove())
        self.empty = label(wrap, "Your cart is empty.\nHead to the shop to add something! 🛍",
                           size=13, fg=T.MUTED, bg=T.SURFACE, justify="center")

        btns = tk.Frame(left, bg=T.BG)
        btns.pack(fill="x", pady=(12, 0))
        HoverButton(btns, "＋  Qty", lambda: self._change(+1), kind="ghost").pack(side="left")
        HoverButton(btns, "－  Qty", lambda: self._change(-1), kind="ghost").pack(side="left", padx=8)
        HoverButton(btns, "Remove", self._remove, kind="danger").pack(side="left")
        HoverButton(btns, "Clear cart", self._clear, kind="ghost").pack(side="right")

        right = tk.Frame(self, bg=T.SURFACE, width=340, padx=24, pady=22)
        right.pack(side="right", fill="y", padx=(12, 24), pady=18)
        right.pack_propagate(False)
        label(right, "Order summary", size=16, weight="bold", bg=T.SURFACE).pack(anchor="w")

        label(right, "HAVE A COUPON?", size=9, weight="bold", fg=T.MUTED, bg=T.SURFACE).pack(
            anchor="w", pady=(16, 3))
        crow = tk.Frame(right, bg=T.SURFACE)
        crow.pack(fill="x")
        self.coupon = make_entry(crow, width=14)
        self.coupon.pack(side="left", fill="x", expand=True, ipady=6)
        self.coupon.bind("<Return>", lambda e: self._apply_coupon())
        HoverButton(crow, "Apply", self._apply_coupon, pady=5).pack(side="left", padx=(8, 0))
        self.c_msg = label(right, "Try SUNSET10, STUDENT15 or WELCOME20", size=9, fg=T.MUTED,
                           bg=T.SURFACE)
        self.c_msg.pack(anchor="w", pady=(4, 6))

        ttk.Separator(right).pack(fill="x", pady=8)
        self.rows = summary_rows(right, T.SURFACE)
        self.note = label(right, "", size=9, fg=T.MUTED, bg=T.SURFACE, wraplength=290, justify="left")
        self.note.pack(anchor="w", pady=(8, 0))
        HoverButton(right, "Proceed to payment  →", self._checkout, pady=11).pack(
            side="bottom", fill="x")
        HoverButton(right, "← Continue shopping", lambda: app.show("Dashboard"),
                    kind="ghost").pack(side="bottom", fill="x", pady=(0, 8))

    def items(self):
        return db.cart_get(self.app.user["id"])

    def on_show(self):
        self.refresh()

    def refresh(self, keep=None):
        items = self.items()
        self.tree.delete(*self.tree.get_children())
        for it in items:
            self.tree.insert("", "end", iid=str(it["id"]), values=(
                f"{it['icon']}  {it['name']}", rupees(it["price"]), it["qty"],
                rupees(it["price"] * it["qty"])))
        if keep and self.tree.exists(str(keep)):
            self.tree.selection_set(str(keep))
        if items:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.5, anchor="center")
        percent = self.app.coupon[1] if self.app.coupon else 0
        fill_summary(self.rows, calc_totals(items, percent))
        if items and calc_totals(items, percent)["shipping"]:
            self.note.config(text=f"🚚 Free shipping on orders above {rupees(FREE_SHIPPING_ABOVE)}")
        else:
            self.note.config(text="")
        if self.app.coupon:
            self.c_msg.config(text=f"✔ {self.app.coupon[0]} applied ({percent}% off)", fg=T.SUCCESS)
        self.app.update_cart_badge()

    def _selected(self):
        sel = self.tree.selection()
        if not sel:
            self.app.toast("Select an item in the cart first.", "error")
            return None
        return int(sel[0])

    def _change(self, delta):
        pid = self._selected()
        if pid is None:
            return
        uid = self.app.user["id"]
        current = next(i["qty"] for i in self.items() if i["id"] == pid)
        new = current + delta
        if new <= 0:
            db.cart_remove(uid, pid)
            return self.refresh()
        ok, msg = db.cart_set_qty(uid, pid, new)
        if not ok:
            self.app.toast(msg, "error")
        self.refresh(keep=pid)

    def _remove(self):
        pid = self._selected()
        if pid is not None:
            db.cart_remove(self.app.user["id"], pid)
            self.refresh()

    def _clear(self):
        if self.items() and messagebox.askyesno("Clear cart", "Remove everything from your cart?"):
            db.cart_clear(self.app.user["id"])
            self.app.coupon = None
            self.c_msg.config(text="Try SUNSET10, STUDENT15 or WELCOME20", fg=T.MUTED)
            self.refresh()

    def _apply_coupon(self):
        code = self.coupon.get().strip()
        row = db.get_coupon(code) if code else None
        if row is None:
            self.app.coupon = None
            self.c_msg.config(text="✖ Invalid coupon code", fg=T.DANGER)
        else:
            self.app.coupon = (row["code"], row["percent"])
            self.app.toast(f"Coupon {row['code']} applied!", "ok")
        self.refresh()

    def _checkout(self):
        if not self.items():
            return self.app.toast("Your cart is empty.", "error")
        self.app.show("Payment")


# =========================================================================
# 4. PAYMENT
# =========================================================================
class PaymentPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=T.BG)
        self.app = app
        self.items, self.totals = [], {}

        label(self, "Checkout 💳", size=20, weight="bold").pack(anchor="w", padx=24, pady=(18, 6))
        body = tk.Frame(self, bg=T.BG)
        body.pack(fill="both", expand=True, padx=24, pady=(0, 18))
        right = tk.Frame(body, bg=T.SURFACE, width=340, padx=22, pady=20)
        right.pack(side="right", fill="y", padx=(18, 0))
        right.pack_propagate(False)
        left = ScrollFrame(body)
        left.pack(side="left", fill="both", expand=True)
        form = left.inner

        # -- delivery details
        ship = tk.LabelFrame(form, text="  📍 Delivery details  ", bg=T.BG, fg=T.ACCENT,
                             font=T.font(11, "bold"), bd=0, highlightthickness=1,
                             highlightbackground=T.BORDER)
        ship.pack(fill="x", pady=(0, 12), padx=(0, 8))
        for c in (0, 1):
            ship.columnconfigure(c, weight=1)
        self.f_name = grid_field(ship, "FULL NAME", 0, 0)
        self.f_phone = grid_field(ship, "PHONE (10 digits)", 0, 1)
        label(ship, "ADDRESS", size=9, weight="bold", fg=T.MUTED).grid(
            row=2, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 0))
        self.f_addr = tk.Text(ship, height=2, width=40, bg=T.SURFACE, fg=T.TEXT, relief="flat",
                              insertbackground=T.ACCENT, font=T.font(11), highlightthickness=2,
                              highlightbackground=T.BORDER, highlightcolor=T.ACCENT, wrap="word")
        self.f_addr.grid(row=3, column=0, columnspan=2, sticky="ew", padx=8)
        self.f_city = grid_field(ship, "CITY", 4, 0)
        self.f_pin = grid_field(ship, "PIN CODE (6 digits)", 4, 1)
        tk.Frame(ship, bg=T.BG, height=12).grid(row=6, column=0)

        # -- payment method
        pay = tk.LabelFrame(form, text="  💰 Payment method  ", bg=T.BG, fg=T.ACCENT,
                            font=T.font(11, "bold"), bd=0, highlightthickness=1,
                            highlightbackground=T.BORDER)
        pay.pack(fill="x", padx=(0, 8))
        self.method = tk.StringVar(value="Card")
        tabs = tk.Frame(pay, bg=T.BG)
        tabs.pack(fill="x", padx=8, pady=10)
        for value, text in (("Card", "💳  Card"), ("UPI", "📱  UPI"), ("COD", "💵  Cash on delivery")):
            tk.Radiobutton(tabs, text=text, value=value, variable=self.method, indicatoron=False,
                           command=self._switch, bg=T.CARD, fg=T.TEXT, selectcolor=T.ACCENT_DARK,
                           activebackground=T.BORDER, activeforeground=T.TEXT, relief="flat",
                           bd=0, highlightthickness=0, font=T.font(10, "bold"), padx=16, pady=8, cursor="hand2"
                           ).pack(side="left", padx=(0, 8))
        self.dyn = tk.Frame(pay, bg=T.BG)
        self.dyn.pack(fill="x", pady=(0, 10))

        self.card_f = tk.Frame(self.dyn, bg=T.BG)
        for c in (0, 1):
            self.card_f.columnconfigure(c, weight=1)
        self.card_var, self.exp_var, self.cvv_var = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.f_card = grid_field(self.card_f, "CARD NUMBER", 0, 0, span=2, textvariable=self.card_var)
        self.f_cname = grid_field(self.card_f, "NAME ON CARD", 2, 0, span=2)
        self.f_exp = grid_field(self.card_f, "EXPIRY (MM/YY)", 4, 0, textvariable=self.exp_var)
        self.f_cvv = grid_field(self.card_f, "CVV", 4, 1, show="•", textvariable=self.cvv_var)
        label(self.card_f, "Demo card: 4242 4242 4242 4242 · any future expiry · any CVV",
              size=9, fg=T.MUTED).grid(row=6, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 0))
        self.card_var.trace_add("write", self._fmt_card)
        self.exp_var.trace_add("write", self._fmt_exp)
        self.cvv_var.trace_add("write", lambda *_: self.cvv_var.set(
            re.sub(r"\D", "", self.cvv_var.get())[:4]))

        self.upi_f = tk.Frame(self.dyn, bg=T.BG)
        self.upi_f.columnconfigure(0, weight=1)
        self.f_upi = grid_field(self.upi_f, "UPI ID (e.g. name@okbank)", 0, 0)
        self.cod_f = tk.Frame(self.dyn, bg=T.BG)
        label(self.cod_f, "Pay in cash when your order arrives. No extra handling fee. 🚚",
              fg=T.MUTED).pack(anchor="w", padx=8, pady=8)

        # -- order summary (right)
        label(right, "Order summary", size=16, weight="bold", bg=T.SURFACE).pack(anchor="w")
        self.lst = tk.Listbox(right, height=6, bg=T.SURFACE, fg=T.TEXT, relief="flat",
                              highlightthickness=0, bd=0, font=T.font(10), activestyle="none",
                              selectbackground=T.SURFACE, selectforeground=T.TEXT)
        self.lst.pack(fill="x", pady=(10, 0))
        ttk.Separator(right).pack(fill="x", pady=8)
        self.rows = summary_rows(right, T.SURFACE)
        self.pay_btn = HoverButton(right, "Pay now", self._pay, kind="success", pady=12)
        self.pay_btn.pack(side="bottom", fill="x")
        HoverButton(right, "← Back to cart", lambda: app.show("Cart"), kind="ghost").pack(
            side="bottom", fill="x", pady=(0, 8))
        self.terms = tk.BooleanVar(value=False)
        tk.Checkbutton(right, text="I agree to the Terms & Conditions and Return Policy",
                       variable=self.terms, bg=T.SURFACE, fg=T.TEXT, selectcolor=T.BG,
                       activebackground=T.SURFACE, activeforeground=T.ACCENT, bd=0,
                       highlightthickness=0, wraplength=270, justify="left", anchor="w",
                       font=T.font(9)).pack(side="bottom", fill="x", pady=(0, 8))
        self.err = label(right, "", size=9, weight="bold", fg=T.DANGER, bg=T.SURFACE,
                         wraplength=290, justify="left", anchor="w")
        self.err.pack(side="bottom", fill="x", pady=(0, 6))
        self._switch()

    # ---- input formatting
    def _fmt_card(self, *_):
        d = re.sub(r"\D", "", self.card_var.get())[:16]
        out = " ".join(d[i:i + 4] for i in range(0, len(d), 4))
        if out != self.card_var.get():
            self.card_var.set(out)

    def _fmt_exp(self, *_):
        d = re.sub(r"\D", "", self.exp_var.get())[:4]
        out = d if len(d) <= 2 else d[:2] + "/" + d[2:]
        if out != self.exp_var.get():
            self.exp_var.set(out)

    def _switch(self):
        for f in (self.card_f, self.upi_f, self.cod_f):
            f.pack_forget()
        {"Card": self.card_f, "UPI": self.upi_f, "COD": self.cod_f}[self.method.get()].pack(fill="x")

    # ---- lifecycle
    def on_show(self):
        self.items = self.app.pages["Cart"].items()
        if not self.items:
            self.app.toast("Your cart is empty.", "error")
            return self.after(10, lambda: self.app.show("Cart"))
        percent = self.app.coupon[1] if self.app.coupon else 0
        self.totals = calc_totals(self.items, percent)
        self.lst.delete(0, "end")
        for it in self.items:
            self.lst.insert("end", f" {it['icon']}  {it['name']}  × {it['qty']}")
        fill_summary(self.rows, self.totals)
        self.pay_btn.config(text=f"Pay {rupees(self.totals['total'])}")
        if not self.f_name.get():
            self.f_name.insert(0, self.app.user["full_name"])
        self.err.config(text="")

    # ---- validation + payment flow
    def _validate(self):
        if len(self.f_name.get().strip()) < 2:
            return "Enter the recipient's name."
        if not re.fullmatch(r"[6-9]\d{9}", self.f_phone.get().strip()):
            return "Phone must be a valid 10-digit mobile number."
        if len(self.f_addr.get("1.0", "end").strip()) < 10:
            return "Please enter a complete delivery address."
        if not self.f_city.get().strip():
            return "Enter your city."
        if not re.fullmatch(r"\d{6}", self.f_pin.get().strip()):
            return "PIN code must be 6 digits."
        m = self.method.get()
        if m == "Card":
            num = self.card_var.get().replace(" ", "")
            if len(num) != 16 or not luhn_ok(num):
                return "Card number is invalid (try 4242 4242 4242 4242)."
            if len(self.f_cname.get().strip()) < 2:
                return "Enter the name on the card."
            ex = re.fullmatch(r"(\d{2})/(\d{2})", self.exp_var.get())
            if not ex or not 1 <= int(ex[1]) <= 12:
                return "Expiry must look like MM/YY."
            now = datetime.now()
            if (int(ex[2]), int(ex[1])) < (now.year % 100, now.month):
                return "This card has expired."
            if len(self.cvv_var.get()) not in (3, 4):
                return "CVV must be 3 or 4 digits."
        elif m == "UPI" and not re.fullmatch(r"[\w.\-]{2,}@[A-Za-z]{2,}", self.f_upi.get().strip()):
            return "Enter a valid UPI ID like name@okbank."
        if not self.terms.get():
            return "Please accept the Terms & Conditions to continue."
        return ""

    def _pay(self):
        msg = self._validate()
        self.err.config(text=("⚠ " + msg) if msg else "")
        if msg:
            return
        if messagebox.askyesno("Confirm payment",
                               f"Pay {rupees(self.totals['total'])} via {self.method.get()}?"):
            self._processing()

    def _processing(self):
        root = self.winfo_toplevel()
        top = tk.Toplevel(self)
        top.title("Processing")
        top.configure(bg=T.SURFACE)
        top.transient(root)
        top.resizable(False, False)
        top.protocol("WM_DELETE_WINDOW", lambda: None)
        T.center(top, root, 400, 170)
        top.grab_set()
        label(top, "Processing payment…", size=14, weight="bold", bg=T.SURFACE).pack(pady=(24, 4))
        status = label(top, "", fg=T.MUTED, bg=T.SURFACE)
        status.pack()
        bar = ttk.Progressbar(top, length=320, mode="determinate", maximum=100)
        bar.pack(pady=18)
        steps = ["Contacting bank…", "Verifying details…", "Confirming your order…"]

        def tick(v=0):
            bar["value"] = v
            status.config(text=steps[min(v // 34, 2)])
            if v >= 100:
                top.grab_release()
                top.destroy()
                self._complete()
            else:
                self.after(35, lambda: tick(v + 2))
        tick()

    def _complete(self):
        m = self.method.get()
        if m == "Card":
            method = f"Card ending {self.card_var.get()[-4:]}"
        elif m == "UPI":
            method = f"UPI ({self.f_upi.get().strip()})"
        else:
            method = "Cash on delivery"
        address = (f"{self.f_name.get().strip()}, {self.f_addr.get('1.0', 'end').strip()}, "
                   f"{self.f_city.get().strip()} - {self.f_pin.get().strip()} "
                   f"(Ph: {self.f_phone.get().strip()})")
        try:
            oid = db.place_order(self.app.user["id"], self.items, self.totals, method, address)
        except db.StockError as exc:
            messagebox.showerror("Out of stock", f"{exc}\nPlease adjust your cart.")
            return self.app.show("Cart")
        self.app.coupon = None
        self._reset_form()
        self.app.update_cart_badge()
        self._success(oid)

    def _reset_form(self):
        for e in (self.f_name, self.f_phone, self.f_city, self.f_pin, self.f_cname, self.f_upi):
            e.delete(0, "end")
        self.f_addr.delete("1.0", "end")
        self.card_var.set("")
        self.exp_var.set("")
        self.cvv_var.set("")
        self.terms.set(False)

    def _success(self, oid):
        root = self.winfo_toplevel()
        top = tk.Toplevel(self)
        top.title("Order placed")
        top.configure(bg=T.SURFACE)
        top.transient(root)
        T.center(top, root, 520, 600)
        label(top, "✅", size=34, bg=T.SURFACE).pack(pady=(16, 0))
        label(top, "Payment successful!", size=18, weight="bold", fg=T.SUCCESS, bg=T.SURFACE).pack()
        label(top, "Your order is confirmed. Here's your receipt:", fg=T.MUTED, bg=T.SURFACE).pack(pady=4)
        txt = tk.Text(top, height=21, width=54, bg=T.BG, fg=T.TEXT, relief="flat",
                      font=("Consolas", 10), padx=12, pady=10)
        txt.insert("1.0", receipt_text(db.get_order(oid), db.get_order_items(oid),
                                       self.app.user["full_name"]))
        txt.config(state="disabled")
        txt.pack(padx=20, pady=8)
        row = tk.Frame(top, bg=T.SURFACE)
        row.pack(pady=8)

        def go(page):
            top.destroy()
            self.app.show(page)
        HoverButton(row, "View my orders", lambda: go("Orders")).pack(side="left", padx=6)
        HoverButton(row, "Keep shopping", lambda: go("Dashboard"), kind="ghost").pack(side="left", padx=6)
        top.protocol("WM_DELETE_WINDOW", lambda: go("Dashboard"))


# =========================================================================
# 5. ORDERS
# =========================================================================
class OrdersPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=T.BG)
        self.app = app
        label(self, "My Orders 📦", size=20, weight="bold").pack(anchor="w", padx=24, pady=(18, 0))

        stats = tk.Frame(self, bg=T.BG)
        stats.pack(fill="x", padx=24)
        self.stat = {}
        for key, title in (("count", "Orders placed"), ("spent", "Total spent"), ("last", "Last order")):
            card = tk.Frame(stats, bg=T.CARD, padx=18, pady=10, highlightthickness=1,
                            highlightbackground=T.BORDER)
            card.pack(side="left", padx=(0, 12), pady=10)
            label(card, title, size=9, fg=T.MUTED, bg=T.CARD).pack(anchor="w")
            self.stat[key] = label(card, "—", size=16, weight="bold", fg=T.ACCENT, bg=T.CARD)
            self.stat[key].pack(anchor="w")

        pane = tk.PanedWindow(self, orient="vertical", bg=T.BG, sashwidth=8, bd=0)
        pane.pack(fill="both", expand=True, padx=24, pady=(0, 8))
        top = tk.Frame(pane, bg=T.SURFACE)
        cols = (("id", "Order #", 90), ("date", "Date", 160), ("pay", "Payment", 260), ("total", "Total", 120))
        self.tree = ttk.Treeview(top, columns=[c[0] for c in cols], show="headings",
                                 selectmode="browse", height=5)
        for key, text, width in cols:
            self.tree.heading(key, text=text)
            self.tree.column(key, width=width, anchor="e" if key == "total" else "w")
        sb = ttk.Scrollbar(top, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._show_selected())
        pane.add(top, minsize=130)

        bottom = tk.Frame(pane, bg=T.BG)
        self.detail = tk.Text(bottom, bg=T.SURFACE, fg=T.TEXT, relief="flat", font=("Consolas", 10),
                              padx=14, pady=10, state="disabled", height=10)
        dsb = ttk.Scrollbar(bottom, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=dsb.set)
        self.detail.pack(side="left", fill="both", expand=True)
        dsb.pack(side="right", fill="y")
        pane.add(bottom, minsize=150)

        btns = tk.Frame(self, bg=T.BG)
        btns.pack(fill="x", padx=24, pady=(0, 14))
        HoverButton(btns, "💾  Export receipt", self._export, kind="ghost").pack(side="left")
        HoverButton(btns, "🔁  Reorder these items", self._reorder).pack(side="left", padx=8)

    def on_show(self):
        orders = db.get_orders(self.app.user["id"])
        self.tree.delete(*self.tree.get_children())
        for o in orders:
            self.tree.insert("", "end", iid=str(o["id"]), values=(
                f"#{o['id']:05d}", o["created_at"], o["payment_method"], rupees(o["total"])))
        self.stat["count"].config(text=str(len(orders)))
        self.stat["spent"].config(text=rupees(sum(o["total"] for o in orders)))
        self.stat["last"].config(text=orders[0]["created_at"][:10] if orders else "—")
        if orders:
            self.tree.selection_set(str(orders[0]["id"]))
        else:
            self._set_detail("No orders yet.\n\nPlace your first order from the Shop page!")

    def _set_detail(self, text):
        self.detail.config(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.config(state="disabled")

    def _current(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _show_selected(self):
        oid = self._current()
        if oid:
            self._set_detail(receipt_text(db.get_order(oid), db.get_order_items(oid),
                                          self.app.user["full_name"]))

    def _export(self):
        oid = self._current()
        if oid is None:
            return self.app.toast("Select an order first.", "error")
        path = filedialog.asksaveasfilename(
            defaultextension=".txt", initialfile=f"receipt_{oid:05d}.txt",
            filetypes=[("Text files", "*.txt")], title="Save receipt")
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self.detail.get("1.0", "end").strip() + "\n")
            self.app.toast(f"Receipt saved to {path}", "ok")

    def _reorder(self):
        oid = self._current()
        if oid is None:
            return self.app.toast("Select an order first.", "error")
        skipped = 0
        for it in db.get_order_items(oid):
            ok, _ = db.cart_add(self.app.user["id"], it["product_id"], it["qty"])
            skipped += not ok
        self.app.update_cart_badge()
        self.app.toast("Items added to cart." if not skipped else
                       f"Added to cart ({skipped} item(s) skipped: low stock).",
                       "ok" if not skipped else "error")
        self.app.show("Cart")
