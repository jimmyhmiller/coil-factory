import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('migration',Path(__file__).parents[1]/'scripts/migrate_recovery_policy.py')
migration=importlib.util.module_from_spec(spec)
spec.loader.exec_module(migration)


class RecoveryMigrationTests(unittest.TestCase):
    def test_preview_then_append_only_idempotent_ownership(self):
        with tempfile.TemporaryDirectory() as raw:
            path=Path(raw)/'runs/legacy/events.jsonl'
            path.parent.mkdir(parents=True)
            original=''.join(json.dumps(r)+'\n' for r in [
                {'kind':'run.created','site':'dedicated'},
                {'kind':'run.lost','reason':'interrupted'}])
            path.write_text(original)
            self.assertEqual(migration.migrate(raw,'dedicated','controller'),['legacy'])
            self.assertEqual(path.read_text(),original)
            self.assertEqual(migration.migrate(raw,'dedicated','controller',True),['legacy'])
            self.assertTrue(path.read_text().startswith(original))
            self.assertEqual(migration.migrate(raw,'dedicated','controller',True),[])

    def test_shared_site_ownership_uses_explicit_tag_not_age_or_recipe(self):
        with tempfile.TemporaryDirectory() as raw:
            for name,brief in [('owned','flow/example/run/step/1/tag'),('manual','Build a thing')]:
                path=Path(raw)/'runs'/name/'events.jsonl'
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps({'kind':'run.created','site':'shared','brief':brief})+'\n')
            self.assertEqual(migration.migrate(raw,None,'controller',True,'flow/'),['owned'])
            self.assertEqual(len((Path(raw)/'runs/manual/events.jsonl').read_text().splitlines()),1)
