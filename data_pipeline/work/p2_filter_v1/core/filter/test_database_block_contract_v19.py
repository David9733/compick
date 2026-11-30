"""Missing-data stage contract: no DB connections, deletion, creation or writes.

CSV/filter semantics live in the extraction regression tests. Actual legacy DB
persistence/roundtrip is deliberately unverified while its writer is blocked.
These tests never open a database or manufacture a valid database fixture.
"""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

import storage_v16
from employee_validation_v12 import repair_database

ROOT = Path(__file__).resolve().parent
DB_SUFFIXES = {'.db', '.sqlite', '.sqlite3', '.duckdb'}


def database_files(folder):
    return [p for p in folder.rglob('*') if p.is_file() and p.suffix.lower() in DB_SUFFIXES]


class DatabaseBlockContract(unittest.TestCase):
    def test_financial_and_employee_CLI_db_requests_never_create_files(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            for script in ('build_db.py', 'build_nonfin.py'):
                for suffix in sorted(DB_SUFFIXES):
                    with self.subTest(script=script, suffix=suffix):
                        target = base / (script + suffix)
                        out = base / 'no_output'
                        run = subprocess.run([sys.executable, str(ROOT / script), '--raw', str(base / 'absent_raw'),
                                              '--out', str(out), '--db', str(target)], capture_output=True, text=True)
                        self.assertEqual(run.returncode, 2)
                        self.assertIn('DB_CREATION_BLOCKED', run.stderr)
                        self.assertFalse(target.exists())
                        self.assertFalse(out.exists())
                        self.assertEqual(database_files(base), [])

    def test_CLI_existing_target_bytes_and_output_are_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            protected = base / 'existing_target.bin'
            protected.write_bytes(b'preexisting bytes must survive blocked DB command')
            before = protected.read_bytes()
            for script in ('build_db.py', 'build_nonfin.py'):
                with self.subTest(script=script):
                    out = base / 'not_created'
                    run = subprocess.run([sys.executable, str(ROOT / script), '--out', str(out),
                                          '--db', str(protected)], capture_output=True, text=True)
                    self.assertEqual(run.returncode, 2)
                    self.assertIn('DB_CREATION_BLOCKED', run.stderr)
                    self.assertEqual(protected.read_bytes(), before)
                    self.assertFalse(out.exists())
                    self.assertEqual(database_files(base), [])

    def test_storage_direct_calls_block_before_connections_or_unlink(self):
        self.assertEqual(Path(storage_v16.__file__).resolve(), ROOT / 'storage_v16.py')
        duck_connect = Mock(side_effect=AssertionError('DuckDB connection forbidden'))
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            protected = base / 'protected.bin'
            protected.write_bytes(b'preserve exact bytes')
            with patch.object(sqlite3, 'connect') as sqlite_connect, \
                 patch.dict(sys.modules, {'duckdb': types.SimpleNamespace(connect=duck_connect)}), \
                 patch.object(Path, 'unlink') as unlink:
                for replace in (False, True):
                    for target in [protected, *[base / ('never_created' + s) for s in sorted(DB_SUFFIXES)]]:
                        with self.subTest(replace=replace, target=target.name):
                            with self.assertRaisesRegex(RuntimeError, 'DB_CREATION_BLOCKED'):
                                storage_v16.write_csv_tables(target, {'data': base / 'missing.csv'}, replace_database=replace)
                sqlite_connect.assert_not_called()
                duck_connect.assert_not_called()
                unlink.assert_not_called()
            self.assertEqual(protected.read_bytes(), b'preserve exact bytes')
            self.assertEqual(database_files(base), [])

    def test_public_write_database_true_blocks_before_input_or_output_access(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            out = base / 'inputs'
            spec = importlib.util.spec_from_file_location('database_contract_inputs_v19', ROOT.parent / 'build_inputs_v15.py')
            module = importlib.util.module_from_spec(spec)
            with patch.object(sys, 'path', [str(ROOT.parent), *sys.path]), patch.object(sqlite3, 'connect') as connect:
                spec.loader.exec_module(module)
                with self.assertRaisesRegex(ValueError, 'DB_CREATION_BLOCKED'):
                    module.build_inputs(base / 'missing_raw', base / 'missing_cash.csv', out, write_database=True)
                connect.assert_not_called()
            self.assertFalse(out.exists())
            self.assertEqual(list(base.iterdir()), [])

    def test_legacy_repair_blocks_before_reading_or_replacing_existing_target(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            target = base / 'existing_target.bin'
            target.write_bytes(b'keep this existing target')
            with patch.object(sqlite3, 'connect') as connect, patch.object(Path, 'unlink') as unlink:
                with self.assertRaisesRegex(RuntimeError, 'DB_CREATION_BLOCKED'):
                    repair_database(base / 'nonexistent_input', target, base / 'nonexistent_raw')
                connect.assert_not_called(); unlink.assert_not_called()
            self.assertEqual(target.read_bytes(), b'keep this existing target')
            self.assertEqual(database_files(base), [])


if __name__ == '__main__':
    unittest.main()
