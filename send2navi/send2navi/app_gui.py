"""Desktop client."""
from datetime import datetime
from . import i18n
from .i18n import tr, diagnostic
from .desktop import theme, register_drop, progress_text, Checks
from .planner import Planner
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from .app_model import AUTO, VERSION, infer_folder, filename, file_target
from .devices import BlueZDevices

TITLE='send2Navi'

def table(parent,cols,height=5):
    frame=ttk.Frame(parent)
    frame.pack(fill='both',expand=True)
    t=ttk.Treeview(frame,columns=[c[0] for c in cols],show='headings',height=height)
    s=ttk.Scrollbar(frame,orient='vertical',command=t.yview)
    t.configure(yscrollcommand=s.set)
    s.pack(side='right',fill='y')
    t.pack(side='left',fill='both',expand=True)
    for k,label,w in cols:
        t.heading(k,text=label)
        t.column(k,width=w,minwidth=60,stretch=k not in ('size','state'))
    return t

def btn(parent,label,command,side='left',**kw):
    b=ttk.Button(parent,text=label,command=command,**kw)
    b.pack(side=side,padx=(0,6))
    return b

class App:
    def __init__(self,root,client,dnd):
        self.root,self.client,self.dnd=root,client,dnd
        self.st=client.ensure()
        i18n.select(self.st['config']['language'])
        self.themes=theme(root,self.st['config']['theme'])
        self.checks=Checks()
        self.empty_hint=set()
        self.batch_visible=None
        self.compact_size=None
        self.auto_size=None
        self.layout_job=None
        self.pending=[]
        self.job=None
        self.sending=False
        self.auto_pending=False
        self.modal=False
        self.last_uploads=None
        self.last_profile=None
        self.last_rules=None
        self.conn=None
        self.suppress_mode=False
        root.title(f'{TITLE} {VERSION}')
        # A local asset also works when launching directly from source.
        self.window_icon = tk.PhotoImage(master=root, file=str(Path(__file__).parent / 'assets' / 'send2navi.png'))
        root.iconphoto(True, self.window_icon)
        root.withdraw()
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.menubar()
        self.build()
        self.paint()
        self.fit()
        root.deiconify()
        self.root.after(350,self.poll)
        if not self.st['config']['ever_connected']:
            self.root.after(100,self.connection)

    def schedule_fit(self):
        if self.layout_job is not None:
            self.root.after_cancel(self.layout_job)
        self.layout_job=self.root.after_idle(self.fit)

    def fit(self):
        self.layout_job=None
        root=self.root
        current=(root.winfo_width(),root.winfo_height())
        expanded=self.batch.get() or self.planner.batch.get()
        if expanded and self.compact_size is None:
            self.compact_size=current
        root.update_idletasks()
        width=min(root.winfo_screenwidth()-32,max(840,root.winfo_reqwidth()+12))
        height=min(root.winfo_screenheight()-96,max(540,root.winfo_reqheight()+16))
        root.minsize(min(760,width),min(height,540))
        if not expanded and self.compact_size is not None:
            # Undo only dimensions grown by the app. Preserve manual changes.
            if self.auto_size:
                current=tuple(old if actual==auto else actual for old,actual,auto in
                              zip(self.compact_size,current,self.auto_size))
            self.compact_size=None
        size=(max(width,current[0]),max(height,current[1]))
        self.auto_size=size if expanded else None
        if root.wm_attributes('-zoomed') not in (1, '1'):
            root.geometry(f'{size[0]}x{size[1]}')

    def settings(self):
        win,body=self.dialog(tr('Einstellungen'))
        cfg=self.st['config']
        langs={'auto':tr('Systemsprache'), **{k:v['name'] for k,v in i18n.CATALOGS.items()}}
        checks={'first':tr('Beim ersten Kontakt pro Programmstart'),
                'tab':tr('Bei jedem Öffnen des Reiters'), 'manual':tr('Nur manuell')}
        def option(title,values,key):
            ttk.Label(body,text=title).pack(anchor='w')
            box=ttk.Combobox(body,values=list(values.values()),state='readonly',width=43)
            box.pack(fill='x',pady=(3,12))
            box.current(list(values).index(key) if key in values else 0)
            return lambda:list(values)[box.current()]
        language=option(tr('Sprache'),langs,cfg['language'])
        style=option(tr('Design'),{x:x for x in self.themes},cfg['theme'])
        mode=option(tr('Übertragene Dateien prüfen'),checks,cfg['checks'])
        ttk.Label(body,text=tr('Sprachwechsel beim nächsten Öffnen des Fensters.')).pack(pady=5)
        def save():
            result=self.call('configure',changes=dict(language=language(),theme=style(),checks=mode()))
            if result is not None:
                if cfg['checks']!=result['checks']:
                    self.checks.pending=False
                self.st['config']=result
                theme(self.root,result['theme'])
                win.destroy()
                self.fit()
        btn(body,tr('Speichern'),save,side='right')
        win.grab_set()

    def call(self,op,**kw):
        try:
            return self.client.request(op,**kw)
        except Exception as exc:
            self.warn(str(exc))
            return None

    def warn(self,s):
        messagebox.showwarning(TITLE,diagnostic(s),parent=self.root)

    def menu(self,bar,label,items):
        m=tk.Menu(bar,tearoff=False)
        for text,cmd in items:
            if text is None:
                m.add_separator()
            else:
                m.add_command(label=text,command=cmd)
        bar.add_cascade(label=label,menu=m)

    def menubar(self):
        bar=tk.Menu(self.root)
        self.menu(bar,tr('Datei'),[(tr('Datei auswählen …'),self.choose),(tr('Übertragene Dateien'),lambda:self.tabs.select(self.sent_tab)),
                              (None,None),(tr('Fenster schließen'),self.close),(tr('Dienst beenden und schließen'),self.stop)])
        self.menu(bar,tr('Verbindung'),[(tr('Bluetooth-Gerät auswählen …'),self.connection),
                                   (tr('GarminDevice.xml neu laden'),lambda:self.begin('xml')),
                                   (tr('Verbindungsprotokoll …'),self.log_view)])
        self.menu(bar,tr('Optionen'),[(tr('Einstellungen …'),self.settings),(None,None),(tr('Zielordner-Vorlagen …'),self.rules_dialog),(tr('Autosend …'),self.autosend_dialog),
                                 (tr('Garmin-Meldungen …'),self.notification_dialog)])
        self.root.config(menu=bar)
        self.root.bind('<Control-o>',lambda _:self.planner.choose() if self.tabs.select()==str(self.nav_tab) else self.choose())

    def build(self):
        outer=ttk.Frame(self.root,padding=10)
        outer.pack(fill='both',expand=True)
        self.tabs=ttk.Notebook(outer)
        self.nav_tab=ttk.Frame(self.tabs,padding=12)
        self.send_tab=ttk.Frame(self.tabs,padding=12)
        self.sent_tab=ttk.Frame(self.tabs,padding=12)
        self.tabs.add(self.send_tab,text=tr('Senden'))
        self.tabs.add(self.nav_tab,text=tr('Routen & Ziele'))
        self.planner=Planner(self,self.nav_tab,table,btn)
        self.tabs.add(self.sent_tab,text=tr('Übertragene Dateien'))
        self.tabs.bind('<<NotebookTabChanged>>',self.tab_change)
        top=self.send_tab
        self.source=tk.StringVar()
        self.name=tk.StringVar()
        self.folder=tk.StringVar(value=tr(AUTO))
        self.batch=tk.BooleanVar()
        self.autosend=tk.BooleanVar()
        self.drop=ttk.Label(top,text=tr('Datei hierher ziehen\noder über „Auswählen …“ öffnen'),anchor='center',
                            justify='center',relief='ridge',padding=(8,16))
        self.drop.pack(fill='x',pady=(0,8))
        if self.dnd:
            for w in (self.drop,top):
                register_drop(w,lambda paths:self.accept_files(paths,True))
        else:
            self.drop.configure(text=tr('Drag & Drop nicht verfügbar · Datei über „Auswählen …“ öffnen'))
        self.drop.bind('<Double-Button-1>',lambda _:self.choose())
        form=ttk.Frame(top)
        form.pack(fill='x')
        form.columnconfigure(1,weight=1)
        ttk.Label(form,text=tr('Datei:')).grid(row=0,column=0,sticky='w',pady=3)
        ttk.Entry(form,textvariable=self.source,state='readonly').grid(row=0,column=1,sticky='ew',padx=8)
        ttk.Button(form,text=tr('Auswählen …'),command=self.choose).grid(row=0,column=2,sticky='ew')
        ttk.Label(form,text=tr('Zielordner:')).grid(row=1,column=0,sticky='w',pady=3)
        self.combo=ttk.Combobox(form,textvariable=self.folder,state='readonly')
        self.combo.grid(row=1,column=1,sticky='ew',padx=8)
        ttk.Button(form,text=tr('Vorlagen …'),command=self.rules_dialog).grid(row=1,column=2,sticky='ew')
        ttk.Label(form,text=tr('Dateiname:')).grid(row=2,column=0,sticky='w',pady=3)
        ttk.Entry(form,textvariable=self.name).grid(row=2,column=1,sticky='ew',padx=8)
        controls=ttk.Frame(top)
        controls.pack(fill='x',pady=(8,10))
        ttk.Checkbutton(controls,text='Batch',variable=self.batch,command=lambda:self.mode('batch')).pack(side='left',padx=(0,12))
        ttk.Checkbutton(controls,text='Autosend',variable=self.autosend,command=lambda:self.mode('autosend')).pack(side='left')
        self.send_button=btn(controls,tr('Senden'),self.send_current,side='right')
        self.add_button=btn(controls,tr('Zur Liste'),self.add_current,side='right')
        self.batch_frame=ttk.Frame(top)
        qhead=ttk.Frame(self.batch_frame)
        qhead.pack(fill='x',pady=(0,4))
        self.queue_label=ttk.Label(qhead,text=tr('Warteliste (0)'))
        self.queue_label.pack(side='left')
        self.clear_button=btn(qhead,tr('Entfernen'),self.remove_pending,side='right')
        self.batch_button=btn(qhead,tr('Liste senden'),self.send_batch,side='right')
        self.qtree=table(self.batch_frame,[('file',tr('Datei'),230),('target',tr('Ziel'),320),('state','Status',100)],height=4)
        head=ttk.Frame(self.sent_tab)
        head.pack(fill='x',pady=(0,8))
        self.refresh_btn=btn(head,tr('Prüfen'),self.refresh)
        self.delete_btn=btn(head,tr('Markierte löschen …'),self.delete_selected)
        self.sent_hint=ttk.Label(head,text=tr('Nur eigene Uploads'))
        self.sent_hint.pack(side='right')
        self.last_check=ttk.Label(self.sent_tab)
        self.last_check.pack(anchor='w',pady=(0,6))
        self.uploads=table(self.sent_tab,[('path',tr('Datei auf dem Garmin'),325),('size','Bytes',100),('time',tr('Übertragen'),150),('checked',tr('Geprüft'),150)],height=9)
        self.uploads.bind('<Delete>',lambda _:self.delete_selected())
        self.phase=tk.StringVar(value=tr('Bereit'))
        self.progress=ttk.Progressbar(outer,mode='determinate')


        footer=ttk.Frame(outer)
        footer.pack(side='bottom',fill='x',pady=(6,0))
        ttk.Label(outer,textvariable=self.phase,anchor='w',width=1).pack(side='bottom',fill='x')
        self.progress.pack(side='bottom',fill='x',pady=(8,2))
        self.tabs.pack(fill='both',expand=True)
        self.dot=tk.Label(footer,text='●',fg='#9b353e')
        self.dot.pack(side='left')
        self.status=tk.StringVar()
        ttk.Label(footer,textvariable=self.status,width=1).pack(side='left',fill='x',expand=True,padx=6)
        ttk.Button(footer,text=tr('Verbindung …'),command=self.connection).pack(side='right')

    def mode(self,key):
        if self.suppress_mode:
            return
        value=getattr(self,key).get()
        if self.pending and not self.sending and key=='batch':
            self.auto_pending=False
        elif self.sending or self.pending:
            self.paint()
            self.warn(tr('Bitte zuerst die Warteliste abarbeiten oder leeren.'))
            return
        if key=='autosend' and value:
            self.paint()  # do not enable until settings are saved
            self.autosend_dialog(enable=True)
            return
        result=self.call('configure',changes={key:bool(value)})
        if result is not None:
            self.st['config']=result
            if key=='batch' or key=='autosend':
                self.auto_pending=False
        self.paint()

    def choose(self):
        if self.sending:
            return
        if self.batch.get():
            files=filedialog.askopenfilenames(parent=self.root)
        else:
            name=filedialog.askopenfilename(parent=self.root)
            files=(name,) if name else ()
        if files:
            self.accept_files(files,False)

    def load_file(self,path):
        self.source.set(str(path))
        self.name.set(path.name)
        self.folder.set(infer_folder(path.name,self.st['rules']) or tr(AUTO))

    def item(self,path,folder,name):
        filename(name)
        if folder in (AUTO,tr(AUTO)):
            folder=infer_folder(name,self.st['rules'])
            if not folder:
                raise ValueError(name+tr(': kein eindeutiger Zielordner. Bitte Vorlage auswählen.'))
        if folder.casefold() not in {r['path'].casefold() for r in self.st['rules']}:
            raise ValueError(tr('Zielordner nicht in den Vorlagen.'))
        file_target(folder,name)
        if not path.is_file():
            raise ValueError(tr('Keine lesbare Datei: ')+str(path))
        return {'source':str(path.resolve()),'folder':folder,'name':name,
                'mac':self.st['profile_mac'],'state':'Wartet'}

    def accept_files(self,files,dropped):
        paths=[Path(p) for p in files]
        invalid=[p for p in paths if not p.is_file()]
        if invalid:
            self.warn(tr('Nur Dateien werden unterstützt: ')+', '.join(map(str,invalid)))
            return
        if self.autosend.get() and dropped:
            if self.pending and (any(not r.get('auto') or r['state'] in ('Fehler','Abgebrochen') for r in self.pending)
                                 or (not self.auto_pending and not self.sending)):
                self.warn(tr('Die Warteliste enthält manuell vorgemerkte oder gestoppte Dateien. Bitte zuerst bewusst senden oder entfernen.'))
                return
            new=[]
            try:
                for p in paths:
                    new.append({**self.item(p,self.st['config']['auto_folder'],p.name),'auto':True})
            except ValueError as exc:
                self.warn(str(exc)+tr('\nKeine Datei automatisch vorgemerkt.'))
                self.load_file(paths[0])
                return
            self.pending.extend(new)
            if not self.sending:
                self.auto_pending=True
            self.paint_queue()
            self.try_auto()
            return
        if self.sending:
            self.warn(tr('Bitte laufenden Sendestapel abwarten.'))
            return
        if len(paths)>1:
            if not self.batch.get():
                if not messagebox.askyesno(TITLE,tr('Mehrere Dateien als Batch übernehmen?'),parent=self.root):
                    return
                result=self.call('configure',changes={'batch':True})
                if result is None:
                    return
                self.st['config']=result
                self.paint()
            new=[]
            try:
                for p in paths:
                    new.append(self.item(p,AUTO,p.name))
            except ValueError as exc:
                self.warn(str(exc)+tr('\nBitte diese Dateien einzeln zur Liste hinzufügen.'))
                self.load_file(paths[0])
                return
            self.pending.extend(new)
            self.paint_queue()
        else:
            self.load_file(paths[0])

    def current_item(self):
        if not self.source.get():
            raise ValueError(tr('Bitte zuerst eine Datei auswählen.'))
        return self.item(Path(self.source.get()),self.folder.get(),self.name.get())

    def add_current(self):
        if self.sending:
            return
        try:
            item=self.current_item()
        except ValueError as exc:
            self.warn(str(exc))
            return
        self.pending.append(item)
        self.source.set('')
        self.name.set('')
        self.paint_queue()

    def send_current(self):
        if self.batch.get():
            self.add_current()
            return
        if self.job or self.sending or self.modal or not self.st['online']:
            self.warn(tr('Garmin nicht bereit.'))
            return
        try:
            item=self.current_item()
        except ValueError as exc:
            self.warn(str(exc))
            return
        self.start_item(item,False)

    def send_batch(self):
        if self.sending or self.job or self.modal or not self.pending:
            return
        if not self.st['online']:
            self.warn(tr('Garmin noch nicht verbunden.'))
            return
        self.auto_pending=False
        self.sending=True
        self.next_item()

    def try_auto(self):
        if not self.planner.running and self.auto_pending and self.autosend.get() and self.st['online'] and not self.sending and not self.job and not self.st['active'] and not self.modal and all(r.get('auto') and r['state']=='Wartet' for r in self.pending):
            self.send_batch()

    def next_item(self):
        if not self.pending:
            self.sending=False
            self.phase.set(tr('Stapel abgeschlossen'))
            self.paint_queue()
            return
        if not self.st['online']:
            self.sending=False
            self.warn(tr('Verbindung verloren. Nicht gesendete Dateien bleiben in der Liste.'))
            self.paint_queue()
            return
        self.start_item(self.pending[0],True)

    def start_item(self,item,queued,overwrite=False):
        if not item['mac'] or item['mac']!=self.st['profile_mac']:
            self.warn(tr('Gerät gewechselt. Bitte Datei für das aktuelle Garmin erneut hinzufügen.'))
            self.sending=False
            return
        if queued:
            item['state']='Sende …'
            self.paint_queue()
        args={k:item[k] for k in ('source','folder','name','mac')}
        if not self.begin('send',context=(item,queued),overwrite=overwrite,**args):
            item['state']='Fehler'
            self.sending=False
            self.paint_queue()

    def collision(self,path):
        win=tk.Toplevel(self.root)
        win.title(tr('Datei schon vorhanden'))
        win.transient(self.root)
        win.resizable(False,False)
        body=ttk.Frame(win,padding=16)
        body.pack(fill='both',expand=True)
        ttk.Label(body,text=tr('Diese Datei ist am Garmin bereits vorhanden:'),wraplength=460).pack(anchor='w')
        ttk.Label(body,text=path,wraplength=460).pack(anchor='w',pady=10)
        ttk.Label(body,text=tr('Beim Überschreiben wird das Original vorher lokal gesichert.'),wraplength=460).pack(anchor='w',pady=(0,12))
        action=['cancel']
        def accept(v):
            action[0]=v
            win.destroy()
        buttons=ttk.Frame(body)
        buttons.pack(fill='x')
        btn(buttons,tr('Überschreiben'),lambda:accept('overwrite'))
        btn(buttons,tr('Umbenennen …'),lambda:accept('rename'))
        btn(buttons,tr('Abbrechen'),lambda:accept('cancel'),side='right')
        win.protocol('WM_DELETE_WINDOW',lambda:accept('cancel'))
        win.grab_set()
        self.root.wait_window(win)
        return action[0]

    def finish_item(self,context,result,error=None):
        item,queued=context
        if error:
            item['state']='Fehler'
            self.sending=False
            self.paint_queue()
            self.warn(error)
            return
        if result.get('collision'):
            self.modal=True
            try:
                action=self.collision(result['path'])
                if action=='rename':
                    name=simpledialog.askstring(TITLE,tr('Neuer Dateiname:'),initialvalue=item['name'],parent=self.root)
                    if name:
                        try:
                            file_target(item['folder'],name)
                        except ValueError as exc:
                            self.warn(str(exc))
                        else:
                            item['name']=name
                            if not queued:
                                self.name.set(name)
                            self.start_item(item,queued)
                            return
                elif action=='overwrite':
                    self.start_item(item,queued,True)
                    return
                item['state']='Abgebrochen'
                self.sending=False
                self.paint_queue()
            finally:
                self.modal=False
            return
        self.phase.set(tr('Bestätigt: ')+result['path'])
        if queued:
            if self.pending and self.pending[0] is item:
                self.pending.pop(0)
            self.paint_queue()
            self.next_item()
        else:
            self.source.set('')
            self.name.set('')

    def remove_pending(self):
        if self.sending:
            return
        indexes=sorted([int(i) for i in self.qtree.selection()],reverse=True)
        for i in indexes:
            self.pending.pop(i)
        if not self.pending:
            self.auto_pending=False
        self.paint_queue()

    def paint_queue(self):
        self.qtree.delete(*self.qtree.get_children())
        for i,row in enumerate(self.pending):
            self.qtree.insert('','end',iid=str(i),values=(Path(row['source']).name,row['folder']+'/'+row['name'],tr(row['state'])))
        self.queue_label.configure(text=tr('Warteliste')+f' ({len(self.pending)})'+(tr(' · Autosend wartet auf Verbindung') if self.auto_pending else ''))
        self.batch_button.configure(state='normal' if self.pending and not self.sending and not self.job and self.st['online'] else 'disabled')
        self.clear_button.configure(state='disabled' if self.sending else 'normal')

    def begin(self,op,context=None,**args):
        if self.job or self.st['active'] or not self.st['online']:
            self.warn(tr('Garmin nicht bereit oder ein anderer Vorgang läuft.'))
            return False
        args.setdefault('mac',self.st['profile_mac'])
        r=self.call(op,**args)
        if r is None:
            return False
        self.job=(r['id'],op,context)
        # Immediately reflect own request, before next poll.
        self.st['active']=r['id']
        self.paint_controls()
        return True

    def tab_change(self,_=None):
        if self.tabs.select()==str(self.sent_tab):
            self.checks.due(self.st['config']['checks'],self.st['profile_mac'],self.st['online'],True)

    def refresh(self):
        if not self.st['online']:
            self.warn(tr('Keine Verbindung. Lokale Liste bleibt unverändert.'))
            return
        self.checks.pending=True

    def delete_selected(self):
        paths=list(self.uploads.selection())
        if not paths:
            return
        if messagebox.askyesno(TITLE,tr('{} markierte Datei(en) nach lokaler Sicherung auf dem Garmin löschen?').format(len(paths)),parent=self.root):
            self.begin('delete',paths=paths)

    def paint_controls(self):
        self.planner.controls()
        if self.batch_visible!=self.batch.get():
            self.batch_visible=self.batch.get()
            if self.batch_visible:
                self.batch_frame.pack(fill='both',expand=True)
                self.send_button.pack_forget()
                self.add_button.pack(side='right')
            else:
                self.batch_frame.pack_forget()
                self.add_button.pack_forget()
                self.send_button.pack(side='right')
            if self.root.winfo_ismapped():
                self.schedule_fit()
        busy=bool(self.job or self.st['active'] or self.sending)
        ready=self.st['online'] and not busy
        self.send_button.configure(text=tr('Senden'),state='normal' if ready and not self.batch.get() else 'disabled')
        self.add_button.configure(state='normal' if not busy else 'disabled')
        self.refresh_btn.configure(state='normal' if ready else 'disabled')
        self.delete_btn.configure(state='normal' if ready else 'disabled')
        self.batch_button.configure(state='normal' if ready and self.pending else 'disabled')
        self.clear_button.configure(state='disabled' if self.sending else 'normal')

    def paint(self):
        st=self.st
        self.suppress_mode=True
        self.batch.set(st['config']['batch'])
        self.autosend.set(st['config']['autosend'])
        self.suppress_mode=False
        online=st['online']
        self.dot.configure(fg='#25834d' if online else '#c28728' if st['state'] in ('connecting','initializing') else '#a63b44')
        status=diagnostic(st['detail'])
        if online and st['label']:
            status=st['label']+tr(' · ')+status
        if len(status)>83:
            status=status[:80]+' …'
        if self.pending and not self.batch.get():
            status=tr('Warteliste')+f' ({len(self.pending)}) · '+status
        self.status.set(status)
        self.sent_hint.configure(text=tr('Nur eigene Uploads') if online else tr('Lokal gespeichert · offline'))
        def stamp(t):
            return datetime.fromtimestamp(t).strftime('%d.%m.%Y %H:%M:%S') if t else tr('Noch nie')
        self.last_check.configure(text=tr('Letzte vollständige Prüfung: ')+stamp(st.get('checked')))
        p=st['progress']
        if not p['phase'] and getattr(self,'last_phase',False):
            self.phase.set(tr('Bereit'))
        self.last_phase=bool(p['phase'])
        if p['phase']:
            self.phase.set(progress_text(p))
        self.progress.configure(maximum=max(1,p['total']),value=p['done'] if p['total'] else 0)
        if st['rules']!=self.last_rules or self.last_profile!=st['profile_mac']:
            values=[tr(AUTO)]+[r['path'] for r in st['rules']]
            self.combo.configure(values=values)
            if self.folder.get() not in values:
                self.folder.set(tr(AUTO))
            if self.folder.get()==tr(AUTO) and self.name.get():
                self.folder.set(infer_folder(self.name.get(),st['rules']) or tr(AUTO))
            self.last_rules=st['rules']
        if st['uploads']!=self.last_uploads or self.last_profile!=st['profile_mac']:
            selected=self.uploads.selection()
            self.uploads.delete(*self.uploads.get_children())
            for row in sorted(st['uploads'],key=lambda x:x['path'].casefold()):
                path=row['path']
                self.uploads.insert('','end',iid=path,values=(path,f"{row.get('device_size',row['size']):,}",stamp(row['time']),stamp(row.get('checked'))))
            for path in selected:
                if self.uploads.exists(path):
                    self.uploads.selection_add(path)
            self.last_uploads=st['uploads']
        self.last_profile=st['profile_mac']
        self.paint_controls()
        if online and st['xml_ready'] and not st['rules'] and st['profile_mac'] not in self.empty_hint:
            self.empty_hint.add(st['profile_mac'])
            self.phase.set(tr('Keine Ordner bestätigt. Unter Optionen eine eigene Zielordner-Vorlage anlegen.'))

    def poll(self):
        try:
            self.st=self.client.request('status')
            self.paint()
            if self.job:
                ident,op,context=self.job
                r=self.client.request('job',id=ident)
                if r['state'] in ('done','error'):
                    self.last_phase=False
                    self.job=None
                    self.st['active']=None
                    error=r.get('error')
                    result=r.get('result',{})
                    if op=='send':
                        self.finish_item(context,result,error)
                    elif op in ('point','route'):
                        self.planner.finish(error)
                    elif error:
                        self.warn(error)
                    else:
                        self.phase.set(tr('Vorgang abgeschlossen'))
                        if op=='refresh':
                            self.phase.set(tr('{} fehlen oder unlesbar · {} Fehler').format(len(result['missing']),len(result['errors'])))
                            if result['errors']:
                                self.warn('\n'.join(result['errors']))
            mac=self.st['profile_mac']
            if not (self.job or self.sending or self.modal or self.st['active'] or self.planner.running):
                if self.checks.due(self.st['config']['checks'],mac,self.st['online']):
                    if self.begin('refresh'):
                        self.checks.started(mac)
            self.try_auto()
        except Exception as exc:
            self.dot.configure(fg='#a63b44')
            self.status.set(tr('Hintergrunddienst nicht erreichbar'))
            self.phase.set(diagnostic(str(exc)))
            self.st['online']=False
            self.paint_controls()
        finally:
            self.root.after(400,self.poll)

    def dialog(self,title):
        win=tk.Toplevel(self.root)
        win.title(title)
        win.transient(self.root)
        body=ttk.Frame(win,padding=14)
        body.pack(fill='both',expand=True)
        return win,body

    def connection(self):
        if self.conn is not None and self.conn.winfo_exists():
            self.conn.lift()
            return
        self.conn=ConnectionDialog(self).win

    def rules_dialog(self):
        win,body=self.dialog(tr('Zielordner-Vorlagen'))
        win.minsize(740,450)
        ttk.Label(body,text=tr('Upload-Ziele aus GarminDevice.xml und eigene Vorlagen')).pack(anchor='w',pady=(0,6))
        tree=table(body,[('path',tr('Zielordner'),250),('ext',tr('Dateiendungen'),160),('source',tr('Herkunft'),115)])
        path=tk.StringVar()
        ext=tk.StringVar()
        def render(rows):
            tree.delete(*tree.get_children())
            for r in rows:
                tree.insert('','end',iid=r['path'],values=(r['path'],', '.join(r['extensions']),tr(r['source'])))
        def select(_=None):
            if tree.selection():
                r=tree.item(tree.selection()[0],'values')
                path.set(r[0]); ext.set(r[1])
        tree.bind('<<TreeviewSelect>>',select)
        form=ttk.Frame(body)
        form.pack(fill='x',pady=(8,4))
        form.columnconfigure(1,weight=1)
        ttk.Label(form,text=tr('Ordner')).grid(row=0,column=0,sticky='w')
        ttk.Entry(form,textvariable=path).grid(row=0,column=1,sticky='ew',padx=6)
        ttk.Label(form,text=tr('Endungen')).grid(row=1,column=0,sticky='w')
        ttk.Entry(form,textvariable=ext).grid(row=1,column=1,sticky='ew',padx=6,pady=4)
        def change(op):
            if op=='rule_reset' and not messagebox.askyesno(TITLE,tr('Eigene und ausgeblendete Vorlagen zurücksetzen?'),parent=win):
                return
            r=self.call(op,path=path.get() if op!='rule_reset' else '0:/GPX',extensions=ext.get())
            if r is not None:
                render(r)
        actions=ttk.Frame(body)
        actions.pack(fill='x')
        btn(actions,tr('Speichern'),lambda:change('rule_add'))
        btn(actions,tr('Entfernen'),lambda:change('rule_remove'))
        btn(actions,tr('XML-Standard'),lambda:change('rule_reset'))
        btn(actions,tr('Schließen'),win.destroy,side='right')
        def compare_storage():
            from .folders import compare
            mac=self.st['profile_mac']
            paths=[r['path'] for r in self.st['rules'] if r['source'].startswith('XML')]
            folder=filedialog.askdirectory(parent=win,title=tr('Speicherwurzel mit Garmin und GPX wählen.'))
            if not folder:
                return
            try:
                missing=compare(folder,paths)
            except (OSError,ValueError) as exc:
                self.warn(str(exc))
                return
            if not missing:
                messagebox.showinfo(TITLE,tr('Alle XML-Ordner gefunden.'),parent=win)
                return
            question=tr('Im gewählten Speicher fehlen diese Ordner. Lokal ausblenden?')+'\n\n'+'\n'.join(missing)
            if messagebox.askyesno(TITLE,question,parent=win):
                rows=self.call('hide_folders',paths=missing,mac=mac)
                if rows is not None:
                    render(rows)
        btn(body,tr('Mit Gerätespeicher oder Backup abgleichen …'),compare_storage)
        render(self.st['rules'])

    def autosend_dialog(self,enable=False):
        if self.pending or self.sending:
            self.warn(tr('Bitte zuerst die Warteliste abarbeiten oder leeren.'))
            return
        win,body=self.dialog('Autosend')
        enabled=tk.BooleanVar(value=enable or self.st['config']['autosend'])
        dest=tk.StringVar(value=tr(self.st['config']['auto_folder']))
        ttk.Checkbutton(body,text=tr('Beim Ablegen per Drag & Drop automatisch senden'),variable=enabled).pack(anchor='w')
        ttk.Label(body,text=tr('Zielordner')).pack(anchor='w',pady=(12,3))
        ttk.Combobox(body,textvariable=dest,values=[tr(AUTO)]+[r['path'] for r in self.st['rules']],state='readonly',width=42).pack(fill='x')
        ttk.Label(body,text=tr('Offline vorgemerkte Dateien bleiben bis zur Verbindung in der Warteliste.\nBei Namenskonflikten wird nachgefragt.'),wraplength=370).pack(anchor='w',pady=10)
        def save():
            r=self.call('configure',changes={'autosend':enabled.get(),'auto_folder':AUTO if dest.get()==tr(AUTO) else dest.get()})
            if r is not None:
                self.st['config']=r
                if not enabled.get():
                    self.auto_pending=False
                win.destroy()
                self.paint()
        btn(body,tr('Speichern'),save,side='right')

    def notification_dialog(self):
        win,body=self.dialog(tr('Garmin-Meldungen'))
        enabled=tk.BooleanVar(value=self.st['config']['notifications'])
        uploads=tk.BooleanVar(value=self.st['config']['notify_upload'])
        duration=tk.IntVar(value=self.st['config']['duration'])
        ttk.Checkbutton(body,text=tr('Meldungen ans Garmin senden'),variable=enabled).pack(anchor='w',pady=3)
        ttk.Checkbutton(body,text=tr('Auch bei erfolgreichem Upload melden'),variable=uploads).pack(anchor='w',pady=3)
        row=ttk.Frame(body)
        row.pack(fill='x',pady=10)
        ttk.Label(row,text=tr('Anzeigedauer (Sekunden)')).pack(side='left')
        ttk.Spinbox(row,from_=1,to=60,textvariable=duration,width=5).pack(side='right')
        def save(test=False):
            try:
                seconds=duration.get()
            except tk.TclError:
                self.warn(tr('Bitte Sekunden als ganze Zahl eingeben.'))
                return
            r=self.call('configure',changes={'notifications':enabled.get(),'duration':seconds,'notify_upload':uploads.get()})
            if r is not None:
                self.st['config']=r
                if test:
                    self.begin('notify',message=tr('Testmeldung'))
                else:
                    win.destroy()
        btn(body,tr('Testmeldung'),lambda:save(True))
        btn(body,tr('Speichern'),save,side='right')

    def log_view(self):
        win,body=self.dialog(tr('Verbindungsprotokoll'))
        win.geometry('680x340')
        t=tk.Text(body,wrap='word',height=12)
        t.pack(fill='both',expand=True)
        def update():
            if not win.winfo_exists():
                return
            t.configure(state='normal')
            t.delete('1.0','end')
            t.insert('1.0','\n'.join(self.st['logs']))
            t.see('end')
            t.configure(state='disabled')
            win.after(1000,update)
        update()
        ttk.Label(body,text=str(self.client.home/'daemon.log')).pack(anchor='w')

    def close(self):
        if (self.pending or self.planner.rows) and not messagebox.askyesno(TITLE,tr('Offene Warteliste wird verworfen. Ein laufender Einzeljob im Dienst kann weiterlaufen. Fenster schließen?'),parent=self.root):
            return
        self.root.destroy()

    def stop(self):
        if self.job or self.st['active'] or self.sending:
            self.warn(tr('Bitte laufende Übertragung abwarten.'))
            return
        if (self.pending or self.planner.rows) and not messagebox.askyesno(TITLE,tr('Warteliste verwerfen und Dienst beenden?'),parent=self.root):
            return
        if self.call('stop'):
            self.root.destroy()

class ConnectionDialog:
    def __init__(self,app):
        self.app=app
        self.win,body=app.dialog(tr('Bluetooth-Verbindung'))
        self.win.minsize(690,460)
        self.radio=BlueZDevices()
        self.adapters=[]
        self.devices=[]
        self.events=queue.Queue()
        self.busy=False
        self.status=tk.StringVar(value=tr('Bluetooth-Adapter laden …'))
        ttk.Label(body,text='Adapter').pack(anchor='w')
        top=ttk.Frame(body)
        top.pack(fill='x',pady=(2,8))
        self.combo=ttk.Combobox(top,state='readonly')
        self.combo.pack(side='left',fill='x',expand=True,padx=(0,6))
        self.combo.bind('<<ComboboxSelected>>',lambda _:self.load_devices())
        self.update_btn=btn(top,tr('Aktualisieren'),self.load)
        self.scan_btn=btn(top,tr('Suchen'),lambda:self.load_devices(True))
        self.tree=table(body,[('name',tr('Gerät'),220),('mac',tr('Bluetooth-Adresse'),160),('paired',tr('Gekoppelt'),90),('bt',tr('BT aktiv'),80)])
        controls=ttk.Frame(body)
        controls.pack(fill='x',pady=8)
        self.pair_btn=btn(controls,tr('Koppeln'),self.pair)
        self.use_btn=btn(controls,tr('Dieses Garmin verwenden'),self.use,side='right')
        ttk.Label(body,textvariable=self.status,wraplength=560).pack(anchor='w')
        ttk.Label(body,text=tr('Bei neuer Kopplung den Kopplungsmodus am Navi aktivieren. PIN ggf. im KDE-Dialog bestätigen. Danach verbindet sich send2Navi selbstständig.'),wraplength=570).pack(anchor='w',pady=(8,0))
        self.win.after(100,self.poll)
        self.load()

    def start(self,job,done):
        if self.busy:
            return
        self.busy=True
        for b in (self.update_btn,self.scan_btn,self.pair_btn,self.use_btn):
            b.configure(state='disabled')
        self.combo.configure(state='disabled')
        def work():
            try:
                self.events.put((done,job(),None))
            except Exception as exc:
                self.events.put((done,None,str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def poll(self):
        if not self.win.winfo_exists():
            return
        try:
            done,result,error=self.events.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy=False
            for b in (self.update_btn,self.scan_btn,self.pair_btn,self.use_btn):
                b.configure(state='normal')
            self.combo.configure(state='readonly')
            if error:
                self.status.set(diagnostic(error))
            else:
                done(result)
        if self.win.winfo_exists():
            self.win.after(120,self.poll)

    def load(self):
        self.status.set(tr('Bluetooth-Adapter lesen …'))
        def done(adapters):
            self.adapters=[a for a in adapters if a.powered]
            self.combo.configure(values=[a.label for a in self.adapters])
            if not self.adapters:
                self.status.set(tr('Kein aktiver Adapter. Bitte Bluetooth einschalten.'))
                return
            saved=(self.app.st['config']['device'] or {}).get('adapter')
            index=next((i for i,a in enumerate(self.adapters) if a.address==saved),0)
            self.combo.current(index)
            self.load_devices()
        self.start(self.radio.adapters,done)

    def load_devices(self,scan=False):
        index=self.combo.current()
        if index<0:
            return
        self.radio.select(self.adapters[index].path)
        self.status.set(tr('Suche Geräte …') if scan else tr('Lese bekannte Geräte …'))
        self.start((lambda:self.radio.scan(12)) if scan else self.radio.list,self.listed)

    def listed(self,devices):
        self.devices=devices
        self.tree.delete(*self.tree.get_children())
        for d in devices:
            if d.garmin:
                self.tree.insert('','end',iid=d.address,values=(d.name,d.address,tr('Ja') if d.paired else tr('Nein'),tr('Ja') if d.connected else tr('Nein')))
        ids=self.tree.get_children()
        if ids:
            saved=(self.app.st['config']['device'] or {}).get('mac')
            self.tree.selection_set(saved if saved in ids else ids[0])
        self.status.set(tr('{} Garmin-Gerät(e)').format(len(ids)) if ids else tr('Kein Garmin gefunden. Gerät einschalten und suchen.'))

    def choice(self):
        sel=self.tree.selection()
        d=next((d for d in self.devices if sel and d.address==sel[0]),None)
        if not d:
            self.status.set(tr('Bitte ein Garmin auswählen.'))
        return d

    def pair(self):
        d=self.choice()
        if not d:
            return
        self.status.set(tr('Kopplung läuft · PIN am Garmin/KDE beachten …'))
        def paired(devices):
            self.listed(devices)
            if self.tree.exists(d.address):
                self.tree.selection_set(d.address)
                self.use()
        self.start(lambda:self.radio.pair(d.address),paired)

    def use(self):
        d=self.choice()
        if not d:
            return
        if not d.paired:
            self.pair()
            return
        a=self.adapters[self.combo.current()]
        result=self.app.call('device',device={'mac':d.address,'adapter':a.address,'name':d.name})
        if result is not None:
            self.win.destroy()

def run(client):
    root=tk.Tk(className="Send2Navi")
    try:
        root.tk.call('package','require','tkdnd')
        dnd=True
    except tk.TclError:
        dnd=False
    try:
        App(root,client,dnd)
    except Exception as exc:
        messagebox.showerror(TITLE,str(exc),parent=root)
        root.destroy()
        raise
    root.mainloop()
