"""GPX route and individual destination queue."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from .i18n import tr
from .navigation import point, read_route
from .desktop import register_drop


class Planner:
    def __init__(self, app, tab, table, btn):
        self.app = app
        self.rows = []
        self.running = False
        self.batch = tk.BooleanVar()
        drop = ttk.Label(tab, text=tr('GPX-Routen hierher ziehen'), anchor='center',
                         relief='ridge', padding=12)
        drop.pack(fill='x')
        drop.bind('<Double-Button-1>', lambda _: self.choose())
        row = ttk.Frame(tab)
        row.pack(fill='x', pady=8)
        btn(row, tr('GPX auswählen …'), self.choose)
        ttk.Checkbutton(row, text=tr('Batch'), variable=self.batch, command=self.toggle).pack(side='right')
        form = ttk.LabelFrame(tab, text=tr('Direktes Ziel · Dezimalgrad'), padding=8)
        form.pack(fill='x')
        self.values = []
        for i, label in enumerate((tr('Breite'), tr('Länge'), tr('Name (optional)'))):
            var = tk.StringVar()
            self.values.append(var)
            form.columnconfigure(i, weight=1)
            ttk.Label(form, text=label).grid(row=0, column=i, sticky='w')
            ttk.Entry(form, textvariable=var, width=15).grid(row=1, column=i, sticky='ew', padx=(0, 7))
        self.method = ttk.Combobox(form, state='readonly', values=('SPL /new-route', 'SetDestination'), width=17)
        self.method.current(0)
        self.method.grid(row=1, column=3)
        self.add = ttk.Button(form, text=tr('Ziel übernehmen'), command=self.add_point)
        self.add.grid(row=1, column=4, padx=(6, 0))
        bar = ttk.Frame(tab)
        bar.pack(fill='x', pady=8)
        self.remove = btn(bar, tr('Entfernen'), self.discard)
        self.send = btn(bar, tr('Senden'), self.start, side='right')
        self.tree = table(tab, [('kind', tr('Typ'), 120), ('item', tr('Route oder Ziel'), 300),
                                ('info', tr('Details'), 250)], 5)
        self.preview = ttk.Label(tab, anchor='w', width=1)
        self.toggle(initial=True)
        if app.dnd:
            for w in (drop, tab, self.tree):
                register_drop(w, self.files)

    def toggle(self, initial=False):
        if self.running or len(self.rows)>1:
            self.batch.set(self.all_items if self.running else True)
        if self.batch.get():
            self.preview.pack_forget()
            self.tree.master.pack(fill='both', expand=True)
        else:
            self.tree.master.pack_forget()
            self.preview.pack(fill='x', pady=8)
        if not initial:
            self.app.schedule_fit()
        self.controls()

    def choose(self):
        if not self.running:
            self.files(filedialog.askopenfilenames(parent=self.app.root, filetypes=[('GPX','*.gpx *.GPX')]))

    def files(self, files):
        if self.running or not files:
            return
        try:
            rows = []
            for name in files:
                source = Path(name).resolve()
                read_route(source)
                rows.append(dict(op='route', source=str(source)))
            self.accept(rows)
        except (ValueError, OSError) as exc:
            self.app.warn(str(exc))

    def add_point(self):
        try:
            self.accept([dict(op='point', spl=self.method.current()==0,
                              **point(*(v.get() for v in self.values)))])
        except ValueError as exc:
            self.app.warn(str(exc))

    def accept(self, rows):
        if self.running:
            return
        if not self.app.st["profile_mac"]:
            self.app.warn(tr("Bitte ein Garmin auswählen."))
            return
        if not self.batch.get() and (self.rows or len(rows)>1):
            if not messagebox.askyesno('send2Navi', tr('Als Batch zur Liste hinzufügen?'), parent=self.app.root):
                return
            self.batch.set(True)
            self.toggle()
        for row in rows:
            row['mac'] = self.app.st['profile_mac']
        self.rows.extend(rows)
        self.render()

    def render(self):
        self.preview.configure(text="")
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.rows):
            if r['op']=='route':
                values = ('GPX', Path(r['source']).name, r['source'])
            else:
                values = ('SPL' if r['spl'] else 'SetDestination', r['name'], f"{r['lat']}, {r['lon']}")
            if i==0:
                self.preview.configure(text=' · '.join(values))
            self.tree.insert('', 'end', iid=str(i), values=values)
        self.controls()

    def controls(self):
        busy = self.running or self.app.job or self.app.st['active'] or self.app.sending
        self.send.configure(text=tr('Liste senden') if self.batch.get() else tr('Senden'),
                            state='normal' if self.rows and self.app.st['online'] and not busy else 'disabled')
        self.add.configure(state='disabled' if self.running else 'normal')
        self.remove.configure(state='disabled' if self.running or not self.rows else 'normal')

    def discard(self):
        if not self.running:
            selection = self.tree.selection() if self.batch.get() else range(len(self.rows))
            for i in sorted(map(int,selection),reverse=True):
                self.rows.pop(i)
            self.render()

    def start(self):
        if not self.rows or self.running:
            return
        self.all_items = self.batch.get()
        self.running = True
        self.next()

    def next(self):
        row = self.rows[0].copy()
        if not row['mac'] or row['mac'] != self.app.st['profile_mac']:
            self.running = False
            self.app.warn(tr('Gerät wählen und Eintrag erneut hinzufügen.'))
            return
        if not self.app.begin(row.pop('op'), **row):
            self.running = False

    def finish(self, error):
        if error:
            self.running = False
            self.app.warn(error)
            return
        self.rows.pop(0)
        self.render()
        self.app.phase.set(tr('Gesendet · Übernahme am Garmin prüfen.'))
        if self.all_items and self.rows:
            if messagebox.askyesno('send2Navi', tr('Anfrage am Garmin bearbeitet? Nächsten Eintrag senden?'), parent=self.app.root):
                self.next()
                return
        self.running = False
