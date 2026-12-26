#!/usr/bin/env python3
"""send2Navi desktop and shell entry point."""
import argparse
import json
import logging
from pathlib import Path
import sys
from send2navi.app_client import Client
from send2navi.app_model import AUTO, VERSION, data_home
from send2navi.devices import BlueZDevices

def progress(p):
    from send2navi.desktop import progress_text
    print(progress_text(p),file=sys.stderr)

def output(obj):
    print(json.dumps(obj,ensure_ascii=False,indent=2))

def parser():
    p=argparse.ArgumentParser(description='send2Navi · gemeinsamer Bluetooth-Dienst für GUI und Shell')
    p.add_argument('--version',action='version',version=VERSION)
    p.add_argument('--home',type=Path,default=data_home(),help='Alternatives Datenverzeichnis (vor dem Unterbefehl)')
    sub=p.add_subparsers(dest='cmd')
    sub.add_parser('gui',help='Grafische Oberfläche öffnen')
    sub.add_parser('status',help='Verbindungsstatus und aktuelle Aktivität')
    daemon=sub.add_parser('daemon',help='Hintergrunddienst verwalten')
    daemon.add_argument('action',choices=['start','stop','run'])
    dev=sub.add_parser('devices',help='Bluetooth-Adapter und bekannte Garmin-Geräte')
    dev.add_argument('--scan',action='store_true')
    sel=sub.add_parser('select',help='Gekoppeltes Garmin dauerhaft auswählen')
    sel.add_argument('mac')
    sel.add_argument('--adapter',help='Lokale Adapter-MAC (bei mehreren Adaptern)')
    send=sub.add_parser('send',help='Eine oder mehrere Dateien übertragen')
    send.add_argument('files',nargs='+',type=Path)
    send.add_argument('--folder',default=AUTO,help='Zielvorlage, z. B. 0:/GPX; Standard automatisch')
    send.add_argument('--name',help='Anderer Dateiname (nur bei einer Datei)')
    send.add_argument('--overwrite',action='store_true',help='Vorhandenes Ziel nach Sicherung überschreiben')
    send.add_argument('--on-conflict',choices=['ask','abort','rename'],default='ask')
    send.add_argument('--wait',type=float,default=60,help='Max. Wartezeit auf Verbindung in Sekunden')
    ls=sub.add_parser('list',help='Eigene Upload-Liste')
    ls.add_argument('--refresh',action='store_true',help='Vorhandensein am Garmin prüfen')
    rem=sub.add_parser('delete',help='Eigene übertragene Dateien löschen')
    rem.add_argument('paths',nargs='+')
    rem.add_argument('--yes',action='store_true')
    sub.add_parser('xml',help='GarminDevice.xml neu abrufen')
    folders=sub.add_parser('folders',help='Ordner-Vorlagen verwalten')
    folders.add_argument('action',choices=['list','inventory','add','remove','reset'],nargs='?',default='list')
    folders.add_argument('path',nargs='?')
    folders.add_argument('--ext',default='',help='Endungen, z. B. gpx,gpi')
    opts=sub.add_parser('settings',help='Einstellungen lesen/ändern')
    opts.add_argument('--notifications',choices=['on','off'])
    opts.add_argument('--notify-upload',choices=['on','off'])
    opts.add_argument('--duration',type=int)
    opts.add_argument('--autosend',choices=['on','off'])
    opts.add_argument('--auto-folder')
    opts.add_argument('--batch',choices=['on','off'])
    note=sub.add_parser('notify',help='Eigene zeitbegrenzte Testmeldung')
    note.add_argument('message')
    note.add_argument('--title',default='send2Navi')
    return p

def main():
    import os
    if os.geteuid()==0 and not any(a in sys.argv for a in ('-h','--help','--version')):
        raise RuntimeError('send2Navi als normaler Benutzer starten / Run as a regular user.')
    p=parser()
    a=p.parse_args()
    client=Client(a.home.resolve())
    if a.cmd in (None,'gui'):
        from send2navi.app_gui import run
        return run(client)
    if a.cmd=='daemon' and a.action=='run':
        from send2navi.app_service import run
        logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s')
        run(client.home)
        return
    if a.cmd=='devices' or a.cmd=='select':
        radio=BlueZDevices()
        adapters=[ad for ad in radio.adapters() if ad.powered]
        found=[]
        for ad in adapters:
            radio.select(ad.path)
            devices=radio.scan(10,lambda s: print(s,file=sys.stderr)) if getattr(a,'scan',False) else radio.list()
            found.extend((ad,d) for d in devices if d.garmin)
        if a.cmd=='devices':
            output([dict(adapter=ad.address,name=d.name,mac=d.address,paired=d.paired) for ad,d in found])
            return
        matches=[(ad,d) for ad,d in found if d.address==a.mac.upper() and d.paired and
                 (not a.adapter or ad.address==a.adapter.upper())]
        if len(matches)!=1:
            raise ValueError('Kein eindeutiges gekoppeltes Garmin. Über KDE koppeln und devices ausführen.')
        ad,d=matches[0]
        client.ensure()
        output(client.request('device',device={'mac':d.address,'adapter':ad.address,'name':d.name}))
        return
    if a.cmd=='daemon' and a.action=='stop':
        try:
            client.request('stop')
        except FileNotFoundError:
            print('Dienst läuft nicht.')
        except ConnectionRefusedError:
            print('Dienst läuft nicht.')
        else:
            print('Dienst wird beendet.')
        return
    st=client.ensure()
    if a.cmd=='daemon':
        print('Hintergrunddienst läuft.')
    elif a.cmd=='status':
        output({k:st[k] for k in ('state','online','detail','label','xml_ready','progress')})
    elif a.cmd=='settings':
        changes={}
        for key in ('notifications','notify_upload','autosend','batch'):
            v=getattr(a,key)
            if v is not None:
                changes[key]=v=='on'
        for key in ('duration','auto_folder'):
            v=getattr(a,key)
            if v is not None:
                changes[key]=v
        output(client.request('configure',changes=changes) if changes else st['config'])
    elif a.cmd=='folders':
        if a.action=='list':
            output(st['rules'])
        elif a.action=='inventory':
            output(st['inventory'])
        elif a.action in ('add','remove'):
            if not a.path:
                raise ValueError('Ordnerpfad fehlt.')
            output(client.request('rule_'+a.action,path=a.path,extensions=a.ext))
        else:
            output(client.request('rule_reset',path='0:/GPX'))
    elif a.cmd=='list':
        if a.refresh:
            st=client.wait_online()
            result=client.job('refresh',progress,mac=st['profile_mac'])
            if result['errors']:
                print('\n'.join(result['errors']),file=sys.stderr)
        output(client.request('status')['uploads'])
    elif a.cmd=='send':
        if a.name and len(a.files)!=1:
            raise ValueError('--name nur für eine Datei.')
        st=client.wait_online(a.wait)
        for file in a.files:
            source=file.resolve()
            name=a.name or file.name
            overwrite=a.overwrite
            folder=a.folder
            n=1
            base=Path(name)
            while True:
                result=client.job('send',progress,source=str(source),folder=folder,name=name,
                                  overwrite=overwrite,mac=st['profile_mac'])
                if not result.get('collision'):
                    output(result)
                    break
                folder=result['path'].rsplit('/',1)[0]
                policy=a.on_conflict
                if policy=='ask' and sys.stdin.isatty():
                    choice=input(f"{result['path']} existiert. (ü)berschreiben, (u)mbenennen, (a)bbrechen? ").strip().lower()
                    if choice in ('ü','ue','overwrite'):
                        overwrite=True
                        continue
                    if choice=='u':
                        name=input('Neuer Dateiname: ').strip()
                        if name:
                            overwrite=False
                            continue
                    policy='abort'
                if policy=='rename':
                    name=f'{base.stem}_{n}{base.suffix}'
                    n+=1
                    overwrite=False
                    if n<1000:
                        continue
                raise RuntimeError('Zieldatei vorhanden; keine Schreibaktion ausgeführt.')
    elif a.cmd=='delete':
        if not a.yes:
            if not sys.stdin.isatty() or input('Diese Uploads am Garmin löschen? [j/N] ').lower()!='j':
                raise ValueError('Löschen abgebrochen. Für Skripte --yes verwenden.')
        st=client.wait_online()
        output(client.job('delete',progress,paths=a.paths,mac=st['profile_mac']))
    elif a.cmd in ('xml','notify'):
        st=client.wait_online()
        args=dict(title=a.title,message=a.message) if a.cmd=='notify' else {}
        output(client.job(a.cmd,progress,mac=st['profile_mac'],**args))

if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\nClient beendet. Ein bereits gestarteter Schreibjob kann im Hintergrund weiterlaufen.',file=sys.stderr)
        sys.exit(130)
    except Exception as exc:
        print(f'Fehler: {exc}',file=sys.stderr)
        sys.exit(1)
