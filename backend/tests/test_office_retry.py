import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import slide_exporter as office


class OfficeRetryTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.source = Path(folder) / "sample.ppt"
        self.source.touch()
        self.enterContext(patch.object(office, "find_office", return_value="soffice.com"))
        self.enterContext(patch.object(office.time, "sleep"))
        self.run_office = self.enterContext(patch.object(subprocess, "run"))

    def test_restart_and_crash(self):
        for code in (81, 0xC0000005, 0):
            with self.subTest(code=code), patch.dict(os.environ, {"SAL_USE_VCLPLUGIN": "svp"}):
                self.run_office.reset_mock()
                def convert(args, **kwargs):
                    output = Path(args[args.index("--outdir") + 1]) / "sample.pdf"
                    if self.run_office.call_count == 1:
                        output.write_bytes(b"partial")
                        return subprocess.CompletedProcess(args, code)
                    self.assertFalse(output.exists())
                    Image.new("RGB", (24, 24)).save(output, format="PDF")
                    return subprocess.CompletedProcess(args, 0)

                self.run_office.side_effect = convert
                with self.assertLogs(office.logger, level="WARNING"):
                    result = office.convert_deck(self.source)
                self.assertTrue(result.read_bytes().startswith(b"%PDF"))
                first, second = self.run_office.call_args_list
                self.assertEqual(first.args[0][1] == second.args[0][1], code in (81, 0))
                self.assertEqual(first.kwargs["timeout"], 180)
                if os.name == "nt":
                    self.assertNotIn("SAL_USE_VCLPLUGIN", first.kwargs["env"])

    def test_bounded_failure(self):
        self.run_office.return_value = subprocess.CompletedProcess([], 81)
        with self.assertLogs(office.logger, level="WARNING") as logs, self.assertRaises(office.ServiceError):
            office.convert_deck(self.source)
        self.assertEqual(self.run_office.call_count, 2)
        self.assertIn("exit code 81", logs.output[-1])

    def test_busy_office_returns_conflict(self):
        with patch.object(office.config, "DATA_DIR", self.source.parent), \
                office.FileLock(str(self.source.parent / "office.lock")), \
                self.assertRaises(office.ServiceError) as caught:
            office.convert_deck(self.source)
        self.assertEqual(caught.exception.status, 409)
        self.assertIn("busy", str(caught.exception))
        self.run_office.assert_not_called()

    def test_timeout(self):
        self.run_office.side_effect = subprocess.TimeoutExpired("soffice", 180)
        with self.assertLogs(office.logger, level="ERROR") as logs, self.assertRaises(office.ServiceError) as exc:
            office.convert_deck(self.source)
        self.assertEqual(exc.exception.status, 504)
        self.assertIn("timed out", logs.output[0])
        self.assertEqual(self.run_office.call_count, 2)

    def test_timeout_recovers_with_private_profile(self):
        def convert(args, **kwargs):
            output = Path(args[args.index("--outdir") + 1]) / "sample.pdf"
            if self.run_office.call_count == 1:
                output.write_bytes(b"partial")
                raise subprocess.TimeoutExpired("soffice", 180)
            self.assertFalse(output.exists())
            Image.new("RGB", (24, 24)).save(output, format="PDF")
            return subprocess.CompletedProcess(args, 0)

        self.run_office.side_effect = convert
        with self.assertLogs(office.logger, level="ERROR"):
            self.assertTrue(office.convert_deck(self.source).is_file())
        first, retry = self.run_office.call_args_list
        self.assertNotEqual(first.args[0][1], retry.args[0][1])
