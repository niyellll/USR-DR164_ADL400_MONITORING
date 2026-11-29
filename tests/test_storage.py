import os
from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gpro_dr164 import storage
from gpro_dr164.collector import poll_once


class DbSafety(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dbfile = Path(self.temp.name) / 'separate_usr.sqlite3'
        self.patch = patch.dict(os.environ, {'GPRO_USR_DB':str(self.dbfile)})
        self.patch.start()
        self.addCleanup(self.patch.stop)
        storage.initialize()

    def configured(self):
        storage.add_gateway('Panel A','192.168.1.80',8899)
        storage.add_meter('Panel A',39,'Tenant A','Lt 1','ADL400',1500.0)
        return storage.get_meter('Panel A',39)

    def test_legacy_filename_refused_without_changes(self):
        legacy = Path(self.temp.name) / 'monitoring.db'
        legacy.write_bytes(b'LEGACY-BILLING-HISTORY')
        before = legacy.read_bytes()
        with patch.dict(os.environ, {'GPRO_USR_DB': str(legacy)}):
            with self.assertRaises(RuntimeError):
                storage.initialize()
        self.assertEqual(legacy.read_bytes(), before)

    def test_unrelated_sqlite_refused_without_changes(self):
        other = Path(self.temp.name)/'foreign.sqlite3'
        with closing(sqlite3.connect(other)) as con:
            con.execute('CREATE TABLE readings(old_data TEXT)')
            con.execute("INSERT INTO readings VALUES('HISTORY_KEEP')")
            con.commit()
        with patch.dict(os.environ, {'GPRO_USR_DB': str(other)}):
            with self.assertRaises(RuntimeError):
                storage.initialize()
        with closing(sqlite3.connect(other)) as con:
            self.assertEqual(con.execute('SELECT * FROM readings').fetchone()[0],'HISTORY_KEEP')

    def test_unverified_meter_never_stored(self):
        m=self.configured()
        with self.assertRaisesRegex(RuntimeError,'belum'):
            storage.add_reading(m['id'], {'kwh':123.4}, {'kwh':{'registers':[0,12340]}}, 'energy')
        self.assertFalse(storage.list_readings())
        ok,fail,skip = poll_once()
        self.assertEqual((ok,fail,skip),(0,0,1))
        self.assertFalse(storage.list_readings())

    def test_append_only_and_decrease_rejected(self):
        m=self.configured()
        storage.confirm_verification(m['id'],100.0,100.0)
        storage.add_reading(m['id'], {'kwh':100.0}, {'kwh':{'registers':[0,10000]}}, 'energy')
        storage.add_reading(m['id'], {'kwh':100.1}, {'kwh':{'registers':[0,10010]}}, 'energy')
        self.assertEqual(len(storage.list_readings()),2)
        with self.assertRaisesRegex(RuntimeError, 'turun'):
            storage.add_reading(m['id'], {'kwh':99.0}, {},'energy')
        with storage.connect() as con:
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute('DELETE FROM readings')
        self.assertEqual(len(storage.list_readings()),2)

    def test_gateway_ip_change_keeps_meter_and_reading_history(self):
        m=self.configured()
        storage.confirm_verification(m['id'],100.0,100.0)
        storage.add_reading(m['id'], {'kwh':100.0}, {'kwh':{'registers':[0,10000]}}, 'energy')
        storage.update_gateway('Panel A','192.168.1.81',8899)
        new=storage.get_meter('Panel A',39)
        self.assertEqual(new['id'], m['id'])
        self.assertEqual(new['host'], '192.168.1.81')
        self.assertEqual(len(storage.list_readings(m['id'])),1)

    def test_backup_works_and_retains_readings(self):
        m=self.configured()
        storage.confirm_verification(m['id'],100.0,100.0)
        storage.add_reading(m['id'], {'kwh':100.0}, {'kwh':{'registers':[0,10000]}}, 'energy')
        backup = storage.backup()
        self.assertTrue(backup.exists())
        with closing(sqlite3.connect(backup)) as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM readings').fetchone()[0],1)
            self.assertEqual(con.execute("SELECT value FROM app_meta WHERE key='signature'").fetchone()[0],storage.SIGNATURE)


if __name__ == '__main__': unittest.main()

class CollectorSafety(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, {'GPRO_USR_DB': str(Path(self.temp.name) / 'isolated.sqlite3')})
        env.start()
        self.addCleanup(env.stop)
        storage.initialize()
        storage.add_gateway('Panel A','192.168.1.80',8899)
        storage.add_meter('Panel A',39,'Tenant A','L1','ADL400')
        self.m=storage.get_meter('Panel A',39)

    def test_verified_real_only_is_persisted(self):
        storage.confirm_verification(self.m['id'],50.0,50.0)
        class Client:
            def __init__(self,*a,**k): pass
            def __enter__(self): return self
            def __exit__(self,*a): pass
            def read_holding(self,slave,address,count):
                self.params=(slave,address,count)
                return [0, 5000]
        with patch('gpro_dr164.collector.ModbusTCP', Client):
            ok, fail, skip = poll_once('energy')
        self.assertEqual((ok,fail,skip), (1,0,0))
        rows=storage.list_readings()
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['source'],'USR-DR164')
        self.assertEqual(rows[0]['kwh'],50.0)
        self.assertIsNone(rows[0]['kw'])

    def test_failed_network_cannot_invent_samples(self):
        storage.confirm_verification(self.m['id'],50.0,50.0)
        class Broken:
            def __init__(self,*a,**k): raise OSError('network unreachable')
        with patch('gpro_dr164.collector.ModbusTCP', Broken):
            ok,fail,skip=poll_once()
        self.assertEqual((ok,fail,skip), (0,1,0))
        self.assertFalse(storage.list_readings())
        self.assertEqual(storage.latest_events()[0]['ok'],0)
