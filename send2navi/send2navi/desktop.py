"""Desktop integrations and presentation policy."""
from tkinter import ttk
from .i18n import tr, diagnostic


def theme(root, choice):
    style = ttk.Style(root)
    style.theme_use(choice if choice in style.theme_names() else 'clam')
    style.configure('Treeview', rowheight=max(23, int(root.winfo_fpixels('16p'))))
    style.configure('TNotebook.Tab', padding=(12, 5))
    style.configure('TButton', padding=(7, 4))
    return sorted(style.theme_names())


def register_drop(widget, receive):
    # Tcl substitutes %D as one quoted list. Never evaluate file names.
    widget.tk.call('tkdnd::drop_target', 'register', widget._w, ('DND_Files',))
    def drop(data):
        receive(widget.tk.splitlist(data))
        return 'copy'
    widget.tk.call('bind', widget._w, '<<Drop>>', widget.register(drop) + ' %D')


def progress_text(p):
    title = diagnostic(p['phase'])
    n, total = p['done'], p['total']
    if not total:
        return title
    if not p.get('speed'):
        return f'{title} · {n:,} / {total:,}'
    seconds = round(p['eta'])
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    duration = (f'{h}:' if h else '') + f'{m:02}:{s:02}'
    return (f"{title} · {n/total:.0%} · {n/1024:.1f} / {total/1024:.1f} KiB"
            f" · {p['speed']/1024:.1f} KiB/s · {tr('Restzeit')} {duration}")


class Checks:
    def __init__(self):
        self.seen = set()
        self.pending = False

    def due(self, mode, mac, online, opened=False):
        if opened and mode == 'tab':
            self.pending = True
        if not online or not mac:
            return False
        return self.pending or (mode == 'first' and mac not in self.seen)

    def started(self, mac):
        self.seen.add(mac)
        self.pending = False
