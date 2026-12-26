import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from nl_postcode_validation_claim_audit.audit import NEGATIVE_ID, POSITIVE_ID, audit_path, main

ROOT = Path(__file__).resolve().parents[1]

def write(root, name, text):
    path = Path(root) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')

class AuditTests(unittest.TestCase):
    def test_self_audit(self):
        self.assertEqual(audit_path(ROOT)[0], [])

    def test_subjects_and_fences(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, 'README.md', 'Validates postcode.\nValidates postal code.\nValidates Dutch postcode.\nValidates Netherlands postcodes.\nValidates Dutch postal code.\nValidates Netherlands postal codes.\nValidates nl.postcode.\nValidates stdnum.nl.postcode.\n```\nValidates Dutch postcode\n```\n')
            findings, _ = audit_path(tmp)
            self.assertEqual([f['line'] for f in findings], [3, 4, 5, 6, 7, 8])
            self.assertTrue(all(f['id'] == POSITIVE_ID for f in findings))

    def test_evidence_calls_and_severity(self):
        examples = ['from stdnum.nl import postcode\npostcode.validate("x")', 'import stdnum.nl.postcode as v\nv.is_valid("x")', 'from stdnum.nl.postcode import validate as check\ncheck("x")', 'from stdnum import nl as m\nm.postcode.validate("x")', 'import stdnum.nl.postcode\nstdnum.nl.postcode.is_valid("x")']
        for source in examples:
            with self.subTest(source=source), tempfile.TemporaryDirectory() as tmp:
                write(tmp, 'README.md', 'No Dutch postcode validation is provided.\n')
                write(tmp, 'tests/test_x.py', source)
                findings, _ = audit_path(tmp)
                self.assertEqual([(f['id'], f['severity']) for f in findings], [(NEGATIVE_ID, 'medium')])
                write(tmp, 'app.py', source)
                self.assertEqual(audit_path(tmp)[0][0]['severity'], 'high')

    def test_non_evidence(self):
        sources = ['from stdnum.nl.postcode import validate', 'from stdnum.nl import postcode\npostcode.compact("x")', 'from stdnum.nl import postcode\npostcode.checksum("x")', 'def validate_nl_postcode(x): return True']
        sources += [f'from stdnum.{module} import validate\nvalidate("x")' for module in ('nl.onderwijsnummer', 'nl.btw', 'nl.brin', 'luhn')]
        for source in sources:
            with self.subTest(source=source), tempfile.TemporaryDirectory() as tmp:
                write(tmp, 'README.md', 'Validates Dutch postcodes.\n')
                write(tmp, 'app.py', source)
                self.assertEqual([f['id'] for f in audit_path(tmp)[0]], [POSITIVE_ID])

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, 'README.md', 'Dutch postcode validation is supported.\n')
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(['audit', tmp, '--json', '--verbose']), 1)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload['findings'][0]['id'], POSITIVE_ID)
            self.assertIn('scanned', payload)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(['audit', tmp, '--ignore', POSITIVE_ID]), 0)
                with self.assertRaises(SystemExit) as ctx:
                    main(['--version'])
                self.assertEqual(ctx.exception.code, 0)
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main(['audit', str(Path(tmp) / 'missing')]), 2)
                self.assertEqual(main([]), 2)

class StdnumFactsTests(unittest.TestCase):
    def test_live_facts(self):
        try:
            from stdnum.nl import postcode as module
            from stdnum.exceptions import InvalidFormat, InvalidComponent
        except ImportError:
            self.skipTest('python-stdnum not installed')
        self.assertFalse(hasattr(module, '__all__'))
        for name in ('compact', 'validate', 'is_valid'):
            self.assertTrue(callable(getattr(module, name)))
        for name in ('format', 'checksum', 'calc_check_digit', 'calc_check_digits', 'info', 'split', 'mask', 'get_type', 'convert', 'to_postcode'):
            self.assertFalse(hasattr(module, name), name)
        for value, expected in [('2601 DC', '2601 DC'), ('NL-2611ET', '2611 ET'), ('2611 et', '2611 ET'), ('nl2611et', '2611 ET'), ('NL 2611 ET', '2611 ET'), ('2-6-1-1-E-T', '2611 ET'), ('1000 AA', '1000 AA'), ('9999 ZZ', '9999 ZZ'), ('２６１１ ET', '2611 ET')]:
            self.assertEqual(module.validate(value), expected)
            self.assertTrue(module.is_valid(value))
        for value, expected in [(' NL-2611 et ', '2611ET'), ('NLNL2611ET', 'NL2611ET'), ('2611_ET', '2611_ET'), ('2611\tET', '2611\tET'), ('２６１１et', '2611ET'), ('2611ＥＴ', '2611ＥＴ')]:
            self.assertEqual(module.compact(value), expected)
        for error, values in [(InvalidComponent, ('2611 SA', '2611 SD', '2611 SS', '2611 sa')), (InvalidFormat, ('0611 ET', '261 ET', '26111 ET', '2611 E', '2611 ETT', '2611 E1', '261A ET', '', 'abc', '2611_ET', '2611\tET', '2611ＥＴ', 'NLNL2611ET'))]:
            for value in values:
                with self.subTest(value=value), self.assertRaises(error):
                    module.validate(value)
                self.assertFalse(module.is_valid(value))

if __name__ == '__main__':
    unittest.main()
