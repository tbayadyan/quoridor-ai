"""This is a tiny stand-in for tkinter so the GUI code can be exercised without a display.

It only records what the code asks for => it draws nothing. Is used by
tests/test_gui_smoke.py to catch errors in the app's own logic (wrong names,
bad arguments to our own functions, crashes in event handlers).
"""

import itertools
import sys
import types

_ids = itertools.count(1)


def _noop(*args, **kwargs):
    return None


class Widget:
    def __init__(self, *args, **kwargs):
        self._options = dict(kwargs)
        self._after = []

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _noop

    def configure(self, cnf=None, **kwargs):
        if isinstance(cnf, dict):
            kwargs.update(cnf)
        self._options.update(kwargs)

    config = configure

    def cget(self, key):
        return self._options.get(key, "")

    def after(self, ms, func=None, *args):
        if func is not None:
            self._after.append((func, args))
        return f"after#{next(_ids)}"

    def winfo_width(self):
        return 620

    def winfo_height(self):
        return 560

    def winfo_screenwidth(self):
        return 1600

    def winfo_screenheight(self):
        return 1000


class Canvas(Widget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.items = 0

    def _create(self, *args, **kwargs):
        for a in args:
            float(a)                    # coordinates must be numbers
        self.items += 1
        return self.items

    create_rectangle = create_oval = create_line = create_text = _create

    def delete(self, *args):
        if "all" in args:
            self.items = 0


class Treeview(Widget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.children = {"": []}
        self.data = {}
        self._selection = ()

    def insert(self, parent, index, iid=None, **kwargs):
        if parent not in self.children:
            raise KeyError(f"Treeview parent {parent!r} does not exist")
        iid = iid or f"I{next(_ids)}"
        self.children[parent].append(iid)
        self.children[iid] = []
        values = list(kwargs.get("values", ()))
        self.data[iid] = {"text": kwargs.get("text", ""), "values": values,
                          "tags": tuple(kwargs.get("tags", ())), "open": kwargs.get("open", False),
                          "parent": parent}
        return iid

    def get_children(self, item=""):
        return tuple(self.children.get(item, ()))

    def delete(self, *items):
        for item in items:
            if item not in self.data:
                raise KeyError(f"Treeview item {item!r} not found")
            for child in list(self.children.get(item, ())):
                self.delete(child)
            parent = self.data[item]["parent"]
            self.children[parent].remove(item)
            del self.children[item]
            del self.data[item]

    def item(self, item, option=None, **kwargs):
        if item not in self.data:
            raise KeyError(f"Treeview item {item!r} not found")
        d = self.data[item]
        if kwargs:
            if "tags" in kwargs:
                kwargs["tags"] = tuple(kwargs["tags"])
            d.update(kwargs)
            return None
        if option is not None:
            return d.get(option)
        return dict(d)

    def set(self, item, column=None, value=None):
        if item not in self.data:
            raise KeyError(f"Treeview item {item!r} not found")
        cols = list(self._options.get("columns", ()))
        if column not in cols:
            raise KeyError(f"unknown column {column!r}")
        vals = self.data[item]["values"]
        while len(vals) < len(cols):
            vals.append("")
        vals[cols.index(column)] = value

    def selection(self):
        return self._selection

    def selection_set(self, item):
        if item not in self.data:
            raise KeyError(item)
        self._selection = (item,)

    def see(self, item):
        if item not in self.data:
            raise KeyError(item)


class Variable:
    def __init__(self, master=None, value=None, name=None):
        self._value = value

    def get(self):
        return self._value

    def set(self, value):
        self._value = value


class StringVar(Variable):
    def __init__(self, master=None, value="", name=None):
        super().__init__(master, value, name)


class IntVar(Variable):
    def __init__(self, master=None, value=0, name=None):
        super().__init__(master, value, name)

    def get(self):
        return int(self._value)


class DoubleVar(Variable):
    def __init__(self, master=None, value=0.0, name=None):
        super().__init__(master, value, name)

    def get(self):
        return float(self._value)


class BooleanVar(Variable):
    def __init__(self, master=None, value=False, name=None):
        super().__init__(master, value, name)

    def get(self):
        return bool(self._value)


class Style(Widget):
    def theme_names(self):
        return ("clam", "default")


def install():
    tk = types.ModuleType("tkinter")
    ttk = types.ModuleType("tkinter.ttk")
    filedialog = types.ModuleType("tkinter.filedialog")
    messagebox = types.ModuleType("tkinter.messagebox")
    for name in ("Tk", "Toplevel", "Label", "Text", "Frame", "Button"):
        setattr(tk, name, type(name, (Widget,), {}))
    tk.Canvas = Canvas
    tk.StringVar, tk.IntVar, tk.DoubleVar, tk.BooleanVar = StringVar, IntVar, DoubleVar, BooleanVar
    tk.TclError = type("TclError", (Exception,), {})
    tk.ROUND = "round"
    for name in ("Frame", "LabelFrame", "Label", "Button", "Combobox", "Spinbox",
                 "Radiobutton", "Checkbutton", "Scale", "Progressbar", "Notebook", "Scrollbar"):
        setattr(ttk, name, type(name, (Widget,), {}))
    ttk.Treeview = Treeview
    ttk.Style = Style
    filedialog.askdirectory = lambda **kw: ""
    messagebox.showinfo = messagebox.showerror = _noop
    font = types.ModuleType("tkinter.font")
    font.Font = type("Font", (Widget,), {"metrics": lambda self, *a: 16, "measure": lambda self, t: 8 * len(t)})
    font.nametofont = lambda name: font.Font()
    tk.ttk, tk.filedialog, tk.messagebox, tk.font = ttk, filedialog, messagebox, font
    sys.modules.update({"tkinter": tk, "tkinter.ttk": ttk, "tkinter.font": font,
                        "tkinter.filedialog": filedialog, "tkinter.messagebox": messagebox})
