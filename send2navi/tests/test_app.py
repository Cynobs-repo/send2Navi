"""Radio-free end-to-end tests using real SPK frames and session/writer."""
from contextlib import contextmanager
import hashlib
from pathlib import Path
import queue
import tempfile
import threading
import time
import unittest
from send2navi import protocol as p
from send2navi.devices import BluetoothAdapter
from send2navi.app_model import parse_xml, infer_folder, file_target, folder_path, XML_PATH
from send2navi.app_service import Service
from send2navi.session import Session
from send2navi.smart_proto import NOTIFICATION

XML=b'''<?xml version="1.0"?>
<Device xmlns="http://www.garmin.com/xmlschemas/GarminDevice/v2">
<MassStorageMode>
<DataType><Name>GPSData</Name>
<File><Location><Path>GPX</Path><FileExtension>GPX</FileExtension></Location><TransferDirection>InputToUnit</TransferDirection></File>
<File><Location><Path>GPX/Archive</Path><FileExtension>GPX</FileExtension></Location><TransferDirection>OutputFromUnit</TransferDirection></File>
</DataType>
<DataType><Name>POI</Name><File><Location><Path>0:/appdata/POI</Path><FileExtension>gpi</FileExtension></Location><TransferDirection>InputOutput</TransferDirection></File></DataType>
<DataType><File><Location><Path>Vehicle</Path><FileName>car.srf</FileName></Location><TransferDirection>InputToUnit</TransferDirection></File></DataType>
<DataType><File><Location><Path>.System/Map</Path><FileExtension>img</FileExtension></Location></File></DataType>
</MassStorageMode></Device>'''
MAC='00:11:22:33:44:55'
ADAPTER='00:11:22:33:44:66'

class Peer:
    def __init__(self,files,events, *args,**kwargs):
        self.files=files
        self.events=events
        self.stop=threading.Event()
        self.handle=None
        self.q=queue.Queue()
        self.watch=None
    def open(self):
        self.events.append(('connect',))
    def close(self):
        self.stop.set()
    def _check(self):
        if self.stop.is_set():
            raise ConnectionError('Peer disconnected')
    @contextmanager
    def watch_notifications(self):
        self.watch=queue.Queue()
        try:
            yield self.watch
        finally:
            self.watch=None
    def receive(self,role,timeout):
        self._check()
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError('no response')
    def send(self,role,frame):
        self._check()
        raw,=p.StreamFrames().feed(frame)
        fs=list(p.fields(raw))
        if role=='notification':
            self.events.append(('packet',frame))
            op,_,body=fs[0]
            fs=list(p.fields(body))
            if op==NOTIFICATION:
                uid=p.field_value(fs,5,0)
                event=p.field_value(fs,1,0)
                self.events.append(('notify',event,uid))
                if event==0 and self.watch is not None:
                    self.watch.put(p.blob(116,p.vint(1,uid)+p.blob(2,p.vint(1,1))+p.blob(2,p.vint(1,3))))
            return
        (_,_,rid),(op,_,body)=fs
        fs=list(p.fields(body))
        v=lambda i,w=0:p.field_value(fs,i,w)
        path=v(1,2).decode() if v(1,2) is not None else None
        def error(msg):
            self.q.put(p.vint(1,rid)+p.blob(2,p.vint(1,1)+p.blob(2,msg.encode())))
        if op==100:
            r=p.blob(1,b'Garmin DriveSmart 66')+p.blob(3,b'fake')
        elif op==p.FILE_INFO:
            if path not in self.files:
                return error('File not found')
            r=p.blob(1,hashlib.md5(self.files[path]).hexdigest().encode())+p.vint(2,1)
        elif op==p.OPEN:
            self.events.append(('open',path,v(2)))
            if v(2)==1 and path not in self.files:
                if path.endswith('denied.gpx'):
                    return error('Permission denied')
                return error('Could not open file for reading')
            self.handle=path
            if v(2)==2:
                self.files[path]=b''
            r=p.vint(1,7)+p.vint(2,v(3) if v(2)==2 else len(self.files[path]))+p.vint(3,1024)
        elif op==p.BLOCK:
            pos=v(2)
            data=v(3,2)
            if data is not None:
                self.files[self.handle]+=data
                r=p.vint(1,7)+p.vint(2,pos)+p.vint(4,len(data))
            else:
                data=self.files[self.handle][pos:pos+v(4)]
                r=p.vint(1,7)+p.vint(2,pos)+p.blob(3,data)+p.vint(4,len(data))
        elif op==p.CLOSE:
            self.handle=None
            r=p.vint(1,7)
        elif op==p.DELETE:
            self.events.append(('delete',path))
            del self.files[path]
            r=b''
        else:
            raise AssertionError(op)
        self.q.put(p.vint(1,rid)+p.blob(op,r))

class Radio:
    def adapters(self):
        return [BluetoothAdapter('/org/bluez/hci0',ADAPTER,'Fake adapter',True)]

class AppTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.home=Path(self.tmp.name)
        self.files={XML_PATH:XML,'0:/GPX':b'', '0:/POI':b''}
        self.events=[]
        self.peers=[]
        def factory(*args,**kw):
            peer=Peer(self.files,self.events,*args,**kw)
            self.peers.append(peer)
            return peer
        self.s=Service(self.home,transport_factory=factory,radio_factory=Radio)
    def tearDown(self):
        self.s.stop.set()
        if self.s.session:
            self.s.session.transport.stop.set()
        self.s.wake.set()
        if self.s.thread.is_alive():
            self.s.thread.join(8)
        self.tmp.cleanup()
    def wait(self,condition,seconds=12):
        start=time.monotonic()
        while not condition():
            if time.monotonic()-start>seconds:
                self.fail(f'Timeout: {self.s.status()}')
            time.sleep(.025)
    def select(self,mac=MAC):
        return self.s.dispatch({'op':'device','device':{'mac':mac,'adapter':ADAPTER,'name':'DriveSmart 66'}})
    def start_service(self,notify=False):
        self.s.dispatch({'op':'configure','changes':{'notifications':notify,'duration':1}})
        self.select()
        self.s.thread.start()
        self.wait(lambda:self.s.status()['online'])
    def job(self,op,**kw):
        ident=self.s.dispatch({'op':op,**kw})['id']
        self.wait(lambda:self.s.dispatch({'op':'job','id':ident})['state'] in ('done','error'))
        r=self.s.dispatch({'op':'job','id':ident})
        self.assertEqual(r['state'],'done',r)
        return r['result']
    def write(self,name,data):
        source=self.home/name
        source.write_bytes(data)
        return str(source)
    def test_xml_and_paths(self):
        path=self.home/'GarminDevice.xml'
        path.write_bytes(XML)
        rules=parse_xml(path)
        self.assertEqual([r['path'] for r in rules],['0:/GPX','0:/POI','0:/Vehicle'])
        self.assertEqual(infer_folder('foo.GPX',rules),'0:/GPX')
        self.assertEqual(infer_folder('foo.srf',rules),'0:/Vehicle')
        self.assertIsNone(infer_folder('foo.img',rules))
        for bad in ['0:/.System/Map','GPX/../Map','0:/GPX//Test','0:/GPX/..']:
            with self.assertRaises(ValueError):
                folder_path(bad)
        with self.assertRaises(ValueError):
            file_target('Garmin','GarminDevice.xml')
        with self.assertRaises(ValueError):
            file_target('GPX','../x.gpx')
    def test_end_to_end_and_reconnect(self):
        self.start_service(notify=True)
        st=self.s.status()
        self.assertTrue(st['config']['ever_connected'])
        self.assertTrue(st['xml_ready'])
        sent=[e for e in self.events if e[0]=='notify']
        self.assertEqual(len(sent),2)
        self.assertEqual(sent[0][1],0)
        self.assertEqual(sent[1],('notify',2,sent[0][2]))
        path='0:/GPX/test.gpx'
        source=self.write('test.gpx',b'GPX'*800)
        result=self.job('send',source=source,folder='Automatisch',mac=MAC)
        self.assertEqual(result['path'],path)
        self.assertEqual(self.files[path],Path(source).read_bytes())
        self.assertEqual(len(self.s.status()['uploads']),1)
        Path(source).write_bytes(b'changed')
        old=self.files[path]
        result=self.job('send',source=source,folder='0:/GPX')
        self.assertTrue(result['collision'])
        self.assertEqual(self.files[path],old)
        self.assertEqual(sum(e==('open',path,2) for e in self.events),1)
        result=self.job('send',source=source,folder='0:/GPX',overwrite=True)
        self.assertEqual(Path(result['backup']).read_bytes(),old)
        self.assertEqual(self.files[path],b'changed')
        result=self.job('send',source=source,folder='0:/GPX',name='renamed.gpx')
        self.assertIn('0:/GPX/renamed.gpx',self.files)
        self.job('delete',paths=['0:/GPX/renamed.gpx'])
        self.assertNotIn('0:/GPX/renamed.gpx',self.files)
        del self.files[path]
        self.assertEqual(self.job('refresh')['missing'],[path])
        self.assertEqual(self.s.status()['uploads'],[])
        # Reconnect and use cached XML without redownloading.
        xml_reads=sum(e==('open',XML_PATH,1) for e in self.events)
        generation=self.s.status()['generation']
        self.peers[-1].stop.set()
        self.wait(lambda:self.s.status()['online'] and self.s.status()['generation']>generation)
        self.assertEqual(sum(e==('open',XML_PATH,1) for e in self.events),xml_reads)
        self.assertGreaterEqual(len(self.peers),2)
    def test_rules_and_modes(self):
        self.start_service()
        self.s.dispatch({'op':'rule_add','path':'GPX/Test','extensions':'txt,foo'})
        rules=self.s.status()['rules']
        self.assertEqual(infer_folder('hi.foo',rules),'0:/GPX/Test')
        self.s.dispatch({'op':'rule_remove','path':'GPX'})
        self.assertIsNone(infer_folder('route.gpx',self.s.status()['rules']))
        self.s.dispatch({'op':'rule_reset','path':'GPX'})
        self.assertEqual(infer_folder('route.gpx',self.s.status()['rules']),'0:/GPX')
        self.s.dispatch({'op':'configure','changes':{'autosend':True}})
        self.assertTrue(self.s.status()['config']['autosend'])
        self.s.dispatch({'op':'configure','changes':{'batch':True}})
        self.assertFalse(self.s.status()['config']['autosend'])
        with self.assertRaises(ValueError):
            self.s.dispatch({'op':'delete','paths':['0:/GPX/untracked.gpx']})
        with self.assertRaises(RuntimeError):
            self.s.dispatch({'op':'send','source':self.write('x.gpx',b'x'),'mac':ADAPTER})
        with self.assertRaises(ValueError):
            self.s.dispatch({'op':'send','source':self.write('x.gpx',b'x'),'folder':'.System'})
    def test_permission_error_preserves_upload_history(self):
        self.start_service()
        src=self.write('ok.gpx',b'x')
        self.job('send',source=src,folder='0:/GPX')
        self.s.profile['uploads']['0:/gpx/denied.gpx']={'path':'0:/GPX/denied.gpx','size':1,'time':1}
        r=self.job('refresh')
        self.assertEqual(len(r['errors']),1)
        self.assertEqual(len(self.s.status()['uploads']),2)
        # A file not known to be absent must not be written.
        ident=self.s.dispatch({'op':'send','source':src,'folder':'0:/GPX','name':'denied.gpx'})['id']
        self.wait(lambda:self.s.dispatch({'op':'job','id':ident})['state']=='error')
        self.assertNotIn('0:/GPX/denied.gpx',self.files)

if __name__=='__main__':
    unittest.main()
