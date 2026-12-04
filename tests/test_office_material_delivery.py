"""Saved text remains readable across CLI processes and workspace recovery."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests._helpers import subprocess_environment

ROOT = Path(__file__).resolve().parents[1]
SECURE_IO = hasattr(os, 'O_NOFOLLOW') and os.open in os.supports_dir_fd


@unittest.skipUnless(SECURE_IO, 'requires no-follow descriptor I/O')
class MaterialDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.workspace = self.base / 'workspace'

    def cli(self, *args, workspace=None, expected_code=0):
        env = subprocess_environment({'PATH': os.environ.get('PATH', ''),
                                      'PYTHONPATH': str(ROOT)})
        proc = subprocess.run([sys.executable, '-m', 'pocketchat', 'office',
                               '--data-dir', str(workspace or self.workspace),
                               '--json', *args], cwd=self.base, env=env,
                              capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, expected_code, proc.stderr + proc.stdout)
        self.assertEqual(proc.stderr, '')
        envelope = json.loads(proc.stdout)
        self.assertEqual(envelope['schema_version'], 'pocketchat-office-cli.v1')
        return envelope

    def test_saved_material_readback_survives_original_removal_reimport_and_restore(self):
        cid = self.cli('conversations', 'create', '--title', 'Saved material')['result']['id']
        original = 'Original text: 原文 <script>literal</script>'
        file = self.base / 'material.md'
        file.write_text(original, encoding='utf-8')
        source = self.cli('materials', 'add', '--conversation', cid,
                          '--file', str(file))['result']
        file.unlink()
        read = ('materials', 'show', '--conversation', cid, '--source', source['id'])
        saved = self.cli(*read)['result']
        self.assertEqual(saved, dict(id=source['id'], conversation_id=cid,
                                    name='material.md', citation='S1', text=original,
                                    sha256=hashlib.sha256(original.encode()).hexdigest(),
                                    bytes=len(original.encode())))
        file.write_text('Changed imported text', encoding='utf-8')
        newer = self.cli('materials', 'add', '--conversation', cid,
                         '--file', str(file))['result']
        file.unlink()
        self.assertNotEqual(source['id'], newer['id'])
        self.assertEqual(self.cli(*read)['result'], saved)
        second = self.cli('materials', 'show', '--conversation', cid,
                          '--source', newer['id'])['result']
        self.assertEqual(second['text'], 'Changed imported text')
        self.assertEqual(second['citation'], 'S2')
        self.cli('conversations', 'archive', '--conversation', cid)
        self.assertEqual(self.cli(*read)['result'], saved)
        foreign = self.cli('conversations', 'create', '--title', 'Foreign')['result']['id']
        refused = self.cli('materials', 'show', '--conversation', foreign,
                           '--source', source['id'], expected_code=2)
        self.assertFalse(refused['ok'])
        self.assertNotIn(original, json.dumps(refused))
        self.assertNotIn(str(self.base), json.dumps(refused))
        backup = self.base / 'backup.json'
        self.cli('backup', '--out', str(backup))
        restored = self.base / 'restored'
        self.cli('restore', '--from', str(backup), workspace=restored)
        self.assertEqual(self.cli(*read, workspace=restored)['result'], saved)
        self.assertEqual(self.cli('materials', 'show', '--conversation', cid,
                                  '--source', newer['id'], workspace=restored)['result'], second)
        conversation = self.cli('conversations', 'show', '--conversation', cid,
                                 workspace=restored)['result']
        self.assertTrue(conversation['archived'])
        self.assertEqual(conversation['runs'], [])
