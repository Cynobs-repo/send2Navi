import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
import test_app
from send2navi import i18n
from send2navi.desktop import Checks, progress_text
from send2navi.navigation import read_route, point
from send2navi.remote_control import spl_destination_frame, destination_frame
from send2navi.app_service import Service
from send2navi.planner import Planner

GPX = b'<gpx xmlns="http://www.topografix.com/GPX/1/1"><rte><rtept lat="49" lon="8"/><rtept lat="50" lon="9"/></rte></gpx>'


class ReleaseTests(unittest.TestCase):
    def test_device_jobs(self):
        t = test_app.AppTests()
        t.setUp()
        self.addCleanup(t.tearDown)
        t.start_service()
        self.assertEqual([r['path'] for r in t.s.rules()], ['0:/GPX', '0:/POI', '0:/Vehicle'])
        self.assertEqual(t.s.rules()[2]['source'],'XML · ungeprüft')
        self.assertIn(('open','0:/Vehicle/car.srf',1),t.events)
        self.assertEqual(t.s.status()['uploads'],[])
        self.assertIn(('open','0:/Vehicle',1),t.events)
        self.assertFalse(any(e[0]=='open' and e[2]==2 for e in t.events))
        del t.files['0:/GPX']
        t.files['0:/GPX/Current.gpx']=GPX
        t.files['0:/Vehicle/car.srf']=b'x'
        self.assertEqual(t.job('xml')['folders'],3)
        self.assertEqual(t.s.rules()[2]['source'],'XML')
        self.assertIsNone(t.s.status()['checked'])
        t.job('refresh')
        self.assertTrue(t.s.status()['checked'])
        path=t.write('test.gpx',GPX.replace(b'<rte>',b'<rte>'+b' '*2500))
        result=t.job('route',source=path)
        self.assertRegex(result['name'],r'^RE_BT_\d{8}_\d{6}_[a-f0-9]{8}\.gpx$')
        self.assertEqual(t.files[result['name']],Path(path).read_bytes())
        self.assertFalse(t.s.status()['uploads'])
        for spl,frame in [(True,spl_destination_frame),(False,destination_frame)]:
            t.job('point',lat='49,5',lon='8.1',name='Test',spl=spl)
            self.assertEqual(t.events[-1],('packet',frame(49.5,8.1,'Test')))
        t.s.config(dict(checks='manual',theme='alt',language='en'))
        other=Service(t.home)
        other.load_profile(test_app.MAC)
        self.assertEqual(other.cfg['checks'],'manual')
        self.assertEqual(other.status()['checked'],t.s.status()['checked'])
        self.assertEqual(other.rules(),t.s.rules())

    def test_validation(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'r.gpx'
            for data in [b'',b'<gpx/>',b'<gpx><trk/></gpx>',b'<!DOCTYPE gpx>'+GPX,
                         GPX.replace(b'49',b'NaN'),b'x'*524289]:
                path.write_bytes(data)
                with self.assertRaises(ValueError):
                    read_route(path)
        for a,b in [(91,0),(-91,10),(0,-181),('nan',2),('0','inf')]:
            with self.assertRaises(ValueError):
                point(a,b,'Test')

    def test_modes(self):
        c=Checks()
        self.assertFalse(c.due('manual','A',True,True))
        self.assertFalse(c.due('first','A',False))
        self.assertTrue(c.due('first','A',True))
        c.started('A')
        self.assertFalse(c.due('first','A',True))
        self.assertTrue(c.due('first','B',True))
        self.assertFalse(c.due('tab','A',False,True))
        self.assertTrue(c.due('tab','A',True))
        c.started('A')
        self.assertFalse(c.due('tab','A',True))
        self.assertTrue(c.due('tab','A',True,True))

    def test_language_and_meter(self):
        with patch.dict(os.environ, {'LANG':'de_DE.UTF-8'},clear=True):
            i18n.select('auto')
            self.assertEqual(i18n.tr('Datei'),'Datei')
            os.environ['LC_MESSAGES']='en_GB.UTF-8'
            i18n.select('auto')
            self.assertEqual(i18n.tr('Datei'),'File')
        with tempfile.TemporaryDirectory() as home:
            s=Service(home)
            with patch('send2navi.app_service.time.monotonic',side_effect=[2,4]):
                s.meter('Übertrage',0,8192)
                s.meter('Übertrage',2048,8192)
            self.assertEqual(s.progress['speed'],1024)
            self.assertIn('00:06',progress_text(s.progress))

    def test_navigation_queue(self):
        p=Planner.__new__(Planner)
        p.app=Mock(st={'profile_mac':'A'})
        p.batch=Mock()
        p.batch.get.return_value=True
        p.running=False
        p.render=Mock()
        p.rows=[dict(op='point',mac='A'),dict(op='route',mac='A')]
        p.start()
        p.discard()
        self.assertEqual(len(p.rows),2)
        with patch('send2navi.planner.messagebox.askyesno',return_value=True):
            p.finish(None)
        self.assertEqual(p.app.begin.call_count,2)
        p.finish('disconnect')
        self.assertEqual(len(p.rows),1)
        self.assertFalse(p.running)

    @unittest.skipUnless(os.environ.get('DISPLAY'),'Requires X11 or Xvfb')
    def test_gui(self):
        import tkinter as tk
        from send2navi.app_gui import App
        with tempfile.TemporaryDirectory() as home:
            service=Service(home)
            service.cfg.update(ever_connected=True,language='en')
            root=tk.Tk()
            self.addCleanup(root.destroy)
            root.tk.call('package','require','tkdnd')
            client=Mock(home=Path(home))
            client.ensure.side_effect=service.status
            client.request.side_effect=lambda op,**kw:service.dispatch(dict(op=op,**kw))
            app=App(root,client,True)
            root.update()
            self.assertEqual(app.window_icon.width(), 64)
            self.assertEqual(app.window_icon.height(), 64)
            self.assertTrue(app.dot.winfo_ismapped())
            self.assertLessEqual(app.dot.winfo_rooty()+app.dot.winfo_height(), root.winfo_rooty()+root.winfo_height())
            self.assertFalse(app.batch_frame.winfo_ismapped())
            self.assertEqual(app.tabs.tab(0,'text'),'Send')
            original=root.winfo_height()
            app.batch.set(True)
            app.mode('batch')
            root.update()
            self.assertTrue(app.batch_frame.winfo_ismapped())
            app.batch.set(False)
            app.mode('batch')
            root.update()
            self.assertEqual(original,root.winfo_height())
            app.settings()
            root.update()
