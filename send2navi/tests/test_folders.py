from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock
from tempfile import TemporaryDirectory
from send2navi.app_gui import App
from send2navi.app_service import Service
from send2navi.folders import compare, check
from send2navi.protocol import DeviceError
from test_app import XML, MAC


class Fixes(TestCase):
    def test_old_cache_and_backup(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            service=Service(root)
            service.load_profile(MAC)
            service.profile['verified']=['0:/GPX','0:/POI']
            service.save_profile()
            (service.profile_home()/'GarminDevice.xml').write_bytes(XML)
            service.load_profile(MAC)
            paths=[r['path'] for r in service.rules()]
            self.assertEqual(len(paths),3)
            with self.assertRaises(ValueError):
                compare(root,paths)
            for name in ['garmin','GPX','vehicle']:
                (root/name).mkdir()
            absent=compare(root,paths)
            self.assertEqual(absent,['0:/POI'])
            service.dispatch(dict(op='hide_folders',mac=MAC,paths=absent))
            service.load_profile(MAC)
            self.assertEqual(len(service.rules()),2)
            service.dispatch(dict(op='rule_reset',path='GPX'))
            self.assertEqual(len(service.rules()),3)

    def test_directory_errors(self):
        session=Mock()
        for message,expected in [('File not found','unknown'),('Permission denied','unknown'),
                                 ('Directory not found','missing'),('Is a directory','confirmed')]:
            session.file_size.side_effect=DeviceError(message)
            self.assertEqual(check(session,'0:/POI',{},print),expected)

    def test_batch_restore(self):
        app=App.__new__(App)
        app.root=r=Mock()
        app.batch=Mock()
        app.planner=Mock()
        app.compact_size=app.auto_size=None
        r.winfo_screenwidth.return_value=1440
        r.winfo_screenheight.return_value=900
        r.winfo_reqwidth.return_value=800
        r.winfo_width.return_value=900
        r.wm_attributes.return_value=0
        for send,nav,height,need,expected in [
                (True,False,560,630,646),(True,True,646,630,646),
                (False,True,646,600,646),(False,False,646,470,560),
                (False,True,560,600,616),(False,False,670,470,670)]:
            app.batch.get.return_value=send
            app.planner.batch.get.return_value=nav
            r.winfo_height.return_value=height
            r.winfo_reqheight.return_value=need
            app.fit()
            r.geometry.assert_called_with(f'900x{expected}')
