from contextlib import contextmanager
import pathlib
import queue
import tempfile
import threading
import unittest

from send2navi.device_control import remove_notification_frame
from send2navi.notification_history import NotificationHistory, ATTEMPT, SENT, REMOVED
from send2navi.session import Cancelled, Session
from send2navi.smart_proto import proto_notification


class Peer:
    def __init__(self):
        self.sent=[]
        self.fail=False
        self.after_send=lambda:None

    @contextmanager
    def watch_notifications(self):
        yield queue.Queue()

    def send(self, role, packet):
        if self.fail:
            raise OSError('Verbindung weg')
        self.sent.append((role,packet))
        self.after_send()


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.peer=Peer()
        self.cancel=threading.Event()
        self.session=Session(self.peer,self.cancel,lambda _:None)
        self.session.notification_uid=100
        self.history=self.session.notification_history

    def send_three(self):
        self.session.smart_notification_proto('Erste','1',0,timeout=0)
        self.session.smart_handshake()
        self.session.smart_notification('Zweite','2',4)
        self.session.smart_notification_proto('Dritte','3',5,timeout=0)

    def test_remove_older_without_latest(self):
        self.send_three()
        self.assertEqual([x.uid for x in self.history.snapshot()],[100,101,102])
        self.assertEqual(self.session.remove_notifications([100,101,100]),2)
        self.assertEqual(self.peer.sent[-2:],[('notification',proto_notification(100,0,event=2)),
                                             ('notification',remove_notification_frame(101,4))])
        self.assertEqual([x.status for x in self.history.snapshot()],[REMOVED,REMOVED,SENT])
        self.session.remove_notifications([102])
        self.assertEqual(self.peer.sent[-1],('notification',proto_notification(102,5,event=2)))
        self.assertTrue(all(x.status==REMOVED for x in self.history.snapshot()))

    def test_unknown_uid_does_not_send_anything(self):
        self.send_three()
        before=list(self.peer.sent)
        with self.assertRaises(ValueError):
            self.session.remove_notifications([100,999])
        self.assertEqual(self.peer.sent,before)

    def test_cancel_stops_batch(self):
        self.send_three()
        self.peer.after_send=self.cancel.set
        before=len(self.peer.sent)
        with self.assertRaises(Cancelled):
            self.session.remove_notifications([100,101,102])
        self.assertEqual(len(self.peer.sent),before+1)
        self.assertEqual([x.status for x in self.history.snapshot()],[REMOVED,SENT,SENT])

    def test_failure_retains_uid_and_status(self):
        self.peer.fail=True
        with self.assertRaises(OSError):
            self.session.smart_notification_proto('T','M',0,timeout=0)
        self.assertEqual(self.history.snapshot()[0].status,ATTEMPT)
        self.peer.fail=False
        self.session.smart_notification_proto('T2','M2',5,timeout=0)
        self.peer.fail=True
        with self.assertRaises(OSError):
            self.session.remove_notifications([101])
        self.assertEqual(self.history.snapshot()[1].status,SENT)

    def test_forget_local_only(self):
        self.send_three()
        before=list(self.peer.sent)
        self.session.forget_notifications([100,102])
        self.assertEqual([x.uid for x in self.history.snapshot()],[101])
        self.assertEqual(self.peer.sent,before)

    def test_persistence_reconnect_and_privacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=pathlib.Path(tmp)/'A0-28-84-B7-73-E4'/'sent_notifications.json'
            history=NotificationHistory(path)
            s=Session(self.peer,self.cancel,lambda _:None,history)
            s.notification_uid=0xffffffff
            s.smart_notification_proto('Privater Titel','Privater Text',6,timeout=0)
            s.smart_notification_proto('Zwei','Zwei',4,timeout=0)
            self.assertNotIn('Privater',path.read_text())
            restored=NotificationHistory(path)
            self.assertEqual([(x.uid,x.category,x.title,x.status) for x in restored.snapshot()],
                             [(0xffffffff,6,'',SENT),(1,4,'',SENT)])
            s=Session(self.peer,self.cancel,lambda _:None,restored)
            s.notification_uid=0xffffffff
            s.smart_notification_proto('Drei','Drei',0,timeout=0)
            self.assertEqual(s.last_notification[0],2)
            s.remove_notifications([0xffffffff,1])
            self.assertEqual(self.peer.sent[-2:],[('notification',proto_notification(0xffffffff,6,event=2)),
                                                ('notification',proto_notification(1,4,event=2))])
            self.assertEqual([x.status for x in NotificationHistory(path).snapshot()],
                             [REMOVED,REMOVED,SENT])
            s.forget_notifications([0xffffffff,1])
            self.assertEqual([x.uid for x in NotificationHistory(path).snapshot()],[2])
            self.assertEqual(NotificationHistory(path.parent.parent/'other'/'sent_notifications.json').snapshot(),())

    def test_corrupt_file_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=pathlib.Path(tmp)/'sent_notifications.json'
            path.write_text('broken')
            warnings=[]
            h=NotificationHistory(path,warnings.append)
            h.add(1,0,'proto','a','b')
            self.assertEqual(path.read_text(),'broken')
            self.assertTrue(warnings)


if __name__=='__main__':
    unittest.main()
