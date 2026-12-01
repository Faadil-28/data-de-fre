import unittest
from unittest.mock import MagicMock, patch

from scripts import load_bank_marketing as loader


class BankLoaderTests(unittest.TestCase):
    def setUp(self):
        self.connection = MagicMock()
        self.cursor = self.connection.cursor.return_value.__enter__.return_value
        self.enter_patch("get_connection", return_value=self.connection)
        self.enter_patch("validate_source_file", return_value=4)
        dotenv = patch("dotenv.load_dotenv")
        dotenv.start()
        self.addCleanup(dotenv.stop)

    def enter_patch(self, name, **options):
        mock = patch.object(loader, name, **options)
        mock.start()
        self.addCleanup(mock.stop)

    def statements(self):
        return [" ".join(call.args[0].split()) for call in self.cursor.execute.call_args_list]

    def test_publish_only_after_verifying_staged_count(self):
        self.cursor.fetchone.return_value = (4,)
        loader.load_dataset()
        statements = self.statements()
        self.assertIn("BANK_MARKETING_INCOMING", statements[-2])
        self.assertTrue(statements[-2].startswith("SELECT COUNT(*)"))
        self.assertTrue(statements[-1].startswith("INSERT OVERWRITE INTO"))

    def test_mismatch_preserves_previous_rows(self):
        self.cursor.fetchone.return_value = (3,)
        with self.assertRaisesRegex(RuntimeError, "expected 4"):
            loader.load_dataset()
        self.assertFalse(any(s.startswith(("INSERT OVERWRITE", "TRUNCATE")) for s in self.statements()))
        self.connection.close.assert_called_once()

    def test_copy_failure_preserves_previous_rows(self):
        def execute(sql):
            if sql.lstrip().startswith("COPY INTO"):
                raise RuntimeError("copy failed")

        self.cursor.execute.side_effect = execute
        with self.assertRaisesRegex(RuntimeError, "copy failed"):
            loader.load_dataset()
        self.assertFalse(any(s.startswith(("INSERT OVERWRITE", "TRUNCATE")) for s in self.statements()))
        self.connection.close.assert_called_once()
