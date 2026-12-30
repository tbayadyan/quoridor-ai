"""Look of the app: fonts, colours and ttk styles, set up in one place.

Only appearance lives here. Tabs refer to the style and font names below
instead of hard-coding sizes, so the whole app stays consistent and text
has a readable size on every platform (macOS draws Tk points as pixels,
so the old 8-9 pt fonts looked tiny there).
"""

import sys

# ---------------------------------------------------------------- colours
BG = "#f4f5f7"            # window and tab background
CARD = "#ffffff"          # cards (grouped settings, results)
BORDER = "#dde1e6"
TEXT = "#1f2933"
MUTED = "#5f6b7a"
ACCENT = "#2b6cb0"        # same blue as Player 1
ACCENT_HOVER = "#245a94"
ACCENT_SOFT = "#e6eef8"
BUTTON = "#eef0f3"
BUTTON_HOVER = "#e2e6ea"
HEADING = "#f0f2f5"
HELP_BG = "#fafbfc"
SCROLL_THUMB = "#a9b2bc"
SCROLL_THUMB_HOVER = "#8a95a1"

# status card colours per game state: (background, text colour, symbol)
STATUS = {
    "turn": ("#e6eef8", ACCENT, "\u25b6"),          # ▶
    "think": ("#eef0f3", TEXT, "\u22ef"),           # ⋯
    "win": ("#e3f3e9", "#2f855a", "\u2605"),        # ★
    "lose": ("#fbe9e9", "#c53030", "\u2715"),       # ✕
    "idle": ("#eef0f3", TEXT, "\u25cf"),            # ●
}

# ---------------------------------------------------------------- fonts
# Named Tk fonts, usable anywhere a font is expected: font=FONT_BOLD
FONT_SMALL = "QSmall"
FONT_BODY = "QBody"
FONT_BOLD = "QBold"
FONT_STATUS = "QStatus"
FONT_TITLE = "QTitle"
FONT_BIG = "QBig"
FONT_MONO = "QMono"
_FONTS = []


def base_size():
    """Default text size for this platform (Tk sizes are in points)."""
    if sys.platform == "darwin":
        return 13
    return 10


def _setup_fonts(root):
    try:
        from tkinter import font as tkfont
    except ImportError:          # the test suite's fake tkinter
        return
    try:
        base = base_size()
        default = tkfont.nametofont("TkDefaultFont")
        default.configure(size=base)
        family = default.actual("family")
        for name in ("TkTextFont", "TkMenuFont"):
            tkfont.nametofont(name).configure(family=family, size=base)
        tkfont.nametofont("TkHeadingFont").configure(family=family, size=base, weight="bold")
        tkfont.nametofont("TkFixedFont").configure(size=base)
        mono = tkfont.nametofont("TkFixedFont").actual("family")
        specs = {
            FONT_SMALL: dict(family=family, size=base - 2),
            FONT_BODY: dict(family=family, size=base),
            FONT_BOLD: dict(family=family, size=base, weight="bold"),
            FONT_STATUS: dict(family=family, size=base + 1, weight="bold"),
            FONT_TITLE: dict(family=family, size=base + 5, weight="bold"),
            FONT_BIG: dict(family=family, size=base + 13, weight="bold"),
            FONT_MONO: dict(family=mono, size=base - 1),
        }
        existing = set(tkfont.names(root))
        for name, spec in specs.items():
            if name in existing:
                tkfont.nametofont(name).configure(**spec)
            else:
                # keep a reference: Tk deletes a named font when its Python object dies
                _FONTS.append(tkfont.Font(root, name=name, **spec))
        return default.metrics("linespace")
    except Exception:            # never let styling stop the app from starting
        return None


def setup(root):
    """Configure fonts and ttk styles. Call once, right after tk.Tk()."""
    from tkinter import ttk
    linespace = _setup_fonts(root) or 16
    try:
        root.configure(background=BG)
    except Exception:
        pass

    style = ttk.Style(root)
    if "clam" in (style.theme_names() or ()):
        style.theme_use("clam")      # looks the same on Windows, macOS and Linux

    style.configure(".", background=BG, foreground=TEXT, bordercolor=BORDER,
                    lightcolor=BG, darkcolor=BG, troughcolor="#e4e7eb",
                    focuscolor=ACCENT_SOFT, selectbackground=ACCENT_SOFT,
                    selectforeground=TEXT, font="TkDefaultFont")
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Title.TLabel", font=FONT_TITLE)
    style.configure("Status.TLabel", font=FONT_STATUS, foreground=ACCENT)
    style.configure("TSeparator", background=BORDER)

    # cards: white boxes with a thin border; their children get Card.* styles
    style.configure("Card.TLabelframe", background=CARD, bordercolor=BORDER,
                    lightcolor=CARD, darkcolor=CARD, relief="solid", borderwidth=1)
    style.configure("Card.TLabelframe.Label", background=CARD, foreground=TEXT,
                    font=FONT_BOLD)
    style.configure("Card.TFrame", background=CARD)
    style.configure("Card.TLabel", background=CARD)
    style.configure("CardMuted.TLabel", background=CARD, foreground=MUTED)
    style.configure("CardStatus.TLabel", background=CARD, font=FONT_STATUS, foreground=ACCENT)
    for cls in ("TRadiobutton", "TCheckbutton"):
        style.configure(f"Card.{cls}", background=CARD)
        style.map(f"Card.{cls}", background=[("active", CARD)])
    style.map("TRadiobutton", background=[("active", BG)])
    style.map("TCheckbutton", background=[("active", BG)])

    # buttons
    style.configure("TButton", background=BUTTON, bordercolor=BORDER, lightcolor=BUTTON,
                    darkcolor=BUTTON, padding=(10, 4), relief="flat")
    style.map("TButton",
              background=[("disabled", BUTTON), ("pressed", BUTTON_HOVER), ("active", BUTTON_HOVER)],
              lightcolor=[("active", BUTTON_HOVER)], darkcolor=[("active", BUTTON_HOVER)],
              foreground=[("disabled", "#a0a8b2")])
    style.configure("Accent.TButton", background=ACCENT, foreground="white", bordercolor=ACCENT,
                    lightcolor=ACCENT, darkcolor=ACCENT, font=FONT_BOLD, padding=(12, 6))
    style.map("Accent.TButton",
              background=[("disabled", "#9db6d4"), ("pressed", ACCENT_HOVER), ("active", ACCENT_HOVER)],
              lightcolor=[("active", ACCENT_HOVER)], darkcolor=[("active", ACCENT_HOVER)],
              bordercolor=[("active", ACCENT_HOVER)], foreground=[("disabled", "white")])
    style.configure("Link.TButton", background=CARD, foreground=ACCENT, bordercolor=CARD,
                    lightcolor=CARD, darkcolor=CARD, padding=(4, 1))
    style.map("Link.TButton", background=[("active", ACCENT_SOFT)],
              lightcolor=[("active", ACCENT_SOFT)], darkcolor=[("active", ACCENT_SOFT)])

    # inputs
    for cls in ("TCombobox", "TSpinbox", "TEntry"):
        style.configure(cls, fieldbackground="white", background=BUTTON, bordercolor=BORDER,
                        lightcolor="white", darkcolor="white", arrowcolor=MUTED, padding=(4, 2))
    style.map("TCombobox", fieldbackground=[("readonly", "white")],
              selectbackground=[("readonly", "white")], selectforeground=[("readonly", TEXT)])
    style.configure("TProgressbar", background=ACCENT, troughcolor="#e4e7eb",
                    bordercolor=BORDER, lightcolor=ACCENT, darkcolor=ACCENT)
    style.configure("TScale", background=BG, troughcolor="#e4e7eb")
    # scrollbar handle dark enough to see against the track
    style.configure("TScrollbar", background=SCROLL_THUMB, troughcolor="#e4e7eb",
                    bordercolor="#e4e7eb", lightcolor=SCROLL_THUMB, darkcolor=SCROLL_THUMB,
                    arrowcolor=MUTED, gripcount=0)
    style.map("TScrollbar", background=[("active", SCROLL_THUMB_HOVER)],
              lightcolor=[("active", SCROLL_THUMB_HOVER)], darkcolor=[("active", SCROLL_THUMB_HOVER)])

    # no dotted focus outline on buttons
    for name in ("TButton", "Accent.TButton", "Link.TButton"):
        style.configure(name, focusthickness=0, focuscolor="")

    # segmented switch ("Horizontal | Vertical", "5x5 | 7x7 | 9x9"): a row of
    # ttk.Radiobuttons sharing one variable, drawn as joined buttons
    style.configure("Seg.Toolbutton", background="white", foreground=TEXT, bordercolor=BORDER,
                    lightcolor="white", darkcolor="white", relief="solid", borderwidth=1,
                    padding=(12, 4), anchor="center", focusthickness=0)
    style.map("Seg.Toolbutton",
              background=[("selected", ACCENT), ("active", BUTTON_HOVER)],
              lightcolor=[("selected", ACCENT), ("active", BUTTON_HOVER)],
              darkcolor=[("selected", ACCENT), ("active", BUTTON_HOVER)],
              bordercolor=[("selected", ACCENT)],
              foreground=[("selected", "white")],
              font=[("selected", FONT_BOLD)],
              relief=[("selected", "solid"), ("active", "solid")])
    # chip: like a switch button, but the chosen one gets a blue outline
    style.configure("Chip.Toolbutton", background="white", foreground=TEXT, bordercolor=BORDER,
                    lightcolor="white", darkcolor="white", relief="solid", borderwidth=1,
                    padding=(10, 4), focusthickness=0)
    style.map("Chip.Toolbutton",
              background=[("selected", ACCENT_SOFT), ("active", BUTTON_HOVER)],
              lightcolor=[("selected", ACCENT_SOFT), ("active", BUTTON_HOVER)],
              darkcolor=[("selected", ACCENT_SOFT), ("active", BUTTON_HOVER)],
              bordercolor=[("selected", ACCENT)],
              relief=[("selected", "solid"), ("active", "solid")])
    _checkbox_images(root, style)

    # notebook tabs
    style.configure("TNotebook", background=BG, bordercolor=BORDER, tabmargins=(6, 4, 6, 0))
    style.configure("TNotebook.Tab", background=BUTTON, foreground=MUTED, padding=(16, 6),
                    bordercolor=BORDER, lightcolor=BUTTON)
    style.map("TNotebook.Tab",
              background=[("selected", BG), ("active", BUTTON_HOVER)],
              foreground=[("selected", ACCENT)],
              lightcolor=[("selected", BG)])

    # tables
    style.configure("Treeview", background="white", fieldbackground="white", foreground=TEXT,
                    bordercolor=BORDER, lightcolor="white", darkcolor="white",
                    rowheight=int(linespace) + 8)
    style.map("Treeview", background=[("selected", ACCENT_SOFT)],
              foreground=[("selected", TEXT)])
    style.configure("Treeview.Heading", background=HEADING, foreground=TEXT, font=FONT_BOLD,
                    bordercolor=BORDER, lightcolor=HEADING, darkcolor=HEADING, relief="flat",
                    padding=(4, 4))
    style.map("Treeview.Heading", background=[("active", BUTTON_HOVER)])
    return style


_IMAGES = []


def _box_image(root, checked):
    """A 16x16 rounded checkbox (blue with a white tick when checked), drawn
    pixel by pixel so no image files are needed. 6 px of empty space on the
    right separates it from the label."""
    import tkinter as tk
    img = tk.PhotoImage(master=root, width=22, height=16)
    fill = ACCENT if checked else "white"
    edge = ACCENT if checked else "#9aa5b1"
    corners = {(0, 0), (15, 0), (0, 15), (15, 15)}
    for y in range(16):
        row = []
        for x in range(16):
            if (x, y) in corners:
                row.append(None)
            elif x in (0, 15) or y in (0, 15):
                row.append(edge)
            else:
                row.append(fill)
        for x, color in enumerate(row):
            if color:
                img.put(color, (x, y))
    if checked:
        tick = [(4, 8), (5, 9), (6, 10), (7, 11), (8, 10), (9, 9), (10, 8), (11, 7), (12, 6)]
        for x, y in tick:
            for dy in (0, -1):
                img.put("white", (x, y + dy))
    return img


def _checkbox_images(root, style):
    try:
        off, on = _box_image(root, False), _box_image(root, True)
        _IMAGES.extend((off, on))
        style.element_create("Q.Checkbutton.indicator", "image", off,
                             ("selected", on), sticky="w")
        style.layout("TCheckbutton", [
            ("Checkbutton.padding", {"sticky": "nswe", "children": [
                ("Q.Checkbutton.indicator", {"side": "left", "sticky": ""}),
                ("Checkbutton.label", {"side": "left", "sticky": "nswe"})]})])
    except Exception:        # keep the theme's own checkbox if this fails
        pass


def dot_image(root, color, size=12):
    """A small filled circle, used next to 'Blue' / 'Red' on the side chips."""
    import tkinter as tk
    try:
        img = tk.PhotoImage(master=root, width=size + 6, height=size)
        r = size / 2
        for y in range(size):
            for x in range(size):
                if (x + 0.5 - r) ** 2 + (y + 0.5 - r) ** 2 <= r * r:
                    img.put(color, (x, y))
        _IMAGES.append(img)
        return img
    except Exception:
        return None


_CARD_STYLES = {"TLabel": "Card.TLabel", "TFrame": "Card.TFrame",
                "TRadiobutton": "Card.TRadiobutton", "TCheckbutton": "Card.TCheckbutton"}


def _children(widget):
    children = getattr(widget, "winfo_children", None)
    try:
        return list(children() or ()) if callable(children) else []
    except Exception:
        return []


def _class_and_style(widget):
    try:
        return widget.winfo_class(), str(widget.cget("style"))
    except Exception:
        return None, ""


def paint_card(widget):
    """Give every plain label/frame/radio/check inside a card the card's white
    background. Widgets that already chose a style are left alone, except
    Muted/Status labels, which get their card versions."""
    for child in _children(widget):
        cls, current = _class_and_style(child)
        if cls in _CARD_STYLES and not current:
            child.configure(style=_CARD_STYLES[cls])
        elif current == "Muted.TLabel":
            child.configure(style="CardMuted.TLabel")
        elif current == "Status.TLabel":
            child.configure(style="CardStatus.TLabel")
        paint_card(child)


def paint_cards(widget):
    """Find every card (Card.TLabelframe) below widget and paint its insides."""
    for child in _children(widget):
        cls, current = _class_and_style(child)
        if cls == "TLabelframe" and current == "Card.TLabelframe":
            paint_card(child)
        else:
            paint_cards(child)
