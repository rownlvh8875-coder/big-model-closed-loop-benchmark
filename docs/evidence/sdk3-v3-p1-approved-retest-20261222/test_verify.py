"""Offline safeguards for the approved P1 supplement. No SDK or weights."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
import shutil

import verify


class Checks(unittest.TestCase):
    def test_cannot_substitute_or_expand(self):
        actual = verify.read
        for key, value in [('attempt_limit_each',2), ('max_added_calls',3601), ('automatic_retries',True),
                           ('original_attempts',[]), ('replacements',[])]:
            def read(path):
                data = actual(path)
                if path == verify.HERE/'checkpoint.json':
                    data[key] = value
                return data
            with self.subTest(key=key), patch.object(verify, 'read', read), self.assertRaises(ValueError):
                verify.inspect_checkpoint()

    def test_wrong_repeat(self):
        actual = verify.read
        def read(path):
            data = actual(path)
            if path == verify.HERE/'checkpoint.json':
                data['replacements'][2]['row']['repeat_of'] = None
            return data
        with patch.object(verify, 'read', read), self.assertRaises(ValueError):
            verify.inspect_checkpoint()

    def test_duplicate_completed_run(self):
        with TemporaryDirectory() as d:
            m = '1365126a'
            source = verify.RUNS/m/'t2-upstream_straight_30m-2.json.xz'
            (Path(d)/m).mkdir()
            shutil.copyfile(source, Path(d)/m/source.name)
            with self.assertRaisesRegex(ValueError, 'duplicate or out-of-scope'):
                verify.combine(Path(d))

    def test_incomplete_no_analysis(self):
        with self.assertRaisesRegex(ValueError, 'incomplete or failed repeats'):
            verify.comparison(dict(three_model_comparison='WITHHELD'))


if __name__ == '__main__':
    unittest.main()
