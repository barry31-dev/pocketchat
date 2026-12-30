"""Exact owned CSV references across reports, revisions, exports and restoration."""
import hashlib
import json
import copy
import io
import importlib.util
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from pathlib import Path

from pocketchat.config import load_config, profile_config
from pocketchat.office import OfficeWorkspace
from pocketchat.office_backup import restore, snapshot, validate
from pocketchat.office_service import dispatch
from pocketchat.office_store import OfficeError
from pocketchat.office_report_revision import target_for
from tests.test_office_analysis_store import SECURE_IO, T01
from tests.test_session import FakeContextAdapter, text_response
from tests._helpers import subprocess_environment


@unittest.skipUnless(SECURE_IO, "requires durable no-follow backup and restore I/O")
class AnalysisReportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.root = self.base / "office"
        self.config = profile_config(load_config(Path("examples/config.json")))
        self.config.update(requires_api_key=False, max_context_chars=1000000)
        self.adapter = FakeContextAdapter([text_response("# Progress\n\nA: 30.30; B: 20.00. [A1]\n\nOwner unassigned. [S2]")])
        self.config["provider_adapter"] = self.adapter
        self.app = OfficeWorkspace(self.root, self.config)
        self.addCleanup(lambda: self.app.close())
        self.cid = self.app.store.create("Report known answer")["id"]
        self.source = self.app.store.add_source(self.cid, "numbers.csv", T01)
        self.material = self.app.store.add_source(self.cid, "progress.md", "Project CEDAR-47 has 12 completed items. Owner unassigned.")
        dispatch(self.app, "/api/analysis-upgrade", "POST", {})
        body = dict(request_id="report-calculation-01", source_id=self.source["id"],
                    selection=dict(source_sha256=self.source["sha256"], columns=[0, 1], row_start=1, row_end=6),
                    types=["text", "decimal"], steps=[dict(op="deduplicate", columns=[0, 1]),
                    dict(op="group", columns=[0], value_column=1)], chart=dict(kind="bar", x=0, y=3, unit="USD"))
        self.analysis = self.call("/analyses", body)

    def call(self, suffix, body=None, cid=None):
        path = "/api/conversations/" + (cid or self.cid) + suffix
        return dispatch(self.app, path, "GET" if body is None else "POST", body)[1]

    def upgrade(self):
        return dispatch(self.app, "/api/analysis-report-upgrade", "POST", {})[1]

    def reference(self, record=None):
        record = record or self.analysis
        return dict(schema_version="pocketchat-report-analysis-ref.v1", analysis_id=record["id"],
                    input_sha256=record["document"]["input_sha256"], output_sha256=record["document"]["output_sha256"])

    def message(self, **changes):
        body = dict(prompt="Report exact totals and retain missing owner.", intent="report",
                    source_ids=[self.material["id"]], revision_id=None, request_id="report-with-analysis-01",
                    consent=True, analysis_refs=[self.reference()])
        body.update(changes)
        return body

    def preview(self, body=None):
        return self.app.preview(self.cid, body or self.message())

    def completed(self, body=None):
        body = body or self.message()
        preview = self.preview(body)
        run = self.app.submit_confirmed(self.cid, body, preview["confirmation"])
        self.app.wait(run["id"], 3)
        run = self.app.status(run["id"])
        self.assertEqual(run["status"], "completed", run)
        return self.app.store.artifact(self.cid, self.app.store.get(self.cid)["artifacts"][0]["id"]), run

    def serve(self):
        from pocketchat.office_web import create_server
        server = create_server(self.app)
        thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01), daemon=True)
        thread.start()
        def stop():
            server.shutdown()
            server.server_close()
            thread.join(3)
        self.addCleanup(stop)

    def cli(self, *args, interactive=None, root=None):
        command = [sys.executable, '-m', 'pocketchat', 'office', '--data-dir', str(root or self.root)]
        if interactive is None:
            command.append('--json')
        return subprocess.run(command + list(args), cwd=self.base,
            env=subprocess_environment({'PATH': os.environ.get('PATH', ''),
                                        'PYTHONPATH': str(Path(__file__).resolve().parents[1])}),
            input=interactive, capture_output=True, text=True, timeout=15)

    def test_explicit_upgrade_preserves_seven_checkpoint_and_restores_eight(self):
        before = snapshot(self.app.store)
        try:
            upgraded = self.upgrade()
        except OfficeError as exc:
            self.fail("The explicit report-reference upgrade is unavailable: %s" % exc)
        self.assertEqual((upgraded["database_version"], upgraded["upgraded"]), (8, True))
        checkpoint = self.root / upgraded["backup"]
        self.assertEqual(checkpoint.read_bytes(), before)
        self.assertEqual(hashlib.sha256(before).hexdigest(), upgraded["sha256"])
        self.assertEqual(validate(before)["database_version"], 7)
        self.assertEqual(self.upgrade(), dict(database_version=8, upgraded=False))
        self.assertEqual(self.call("/analyses/" + self.analysis["id"]), self.analysis)
        raw = snapshot(self.app.store)
        self.assertEqual(json.loads(raw)["schema_version"], "pocketchat-office-backup.v5")
        self.assertEqual(validate(raw)["database_version"], 8)
        restore(raw, self.base / "restored")
        reopened = OfficeWorkspace(self.base / "restored", self.config)
        try:
            self.assertEqual(dispatch(reopened, "/api/conversations/" + self.cid + "/analyses/" + self.analysis["id"], "GET")[1], self.analysis)
        finally:
            reopened.close()
        self.assertEqual(self.adapter.calls, [])

    def test_report_reference_requires_explicit_eight_upgrade(self):
        before = snapshot(self.app.store)
        with self.assertRaises(OfficeError) as caught:
            self.preview()
        self.assertEqual(caught.exception.status, 409)
        self.assertIn("upgrade", str(caught.exception).lower())
        self.assertEqual(snapshot(self.app.store), before)
        self.assertEqual(self.adapter.calls, [])

    def test_two_controlled_revisions_retain_exact_historical_result_and_versions(self):
        self.upgrade()
        first, _ = self.completed()
        original = first["content"]
        document = self.call("/artifacts/" + first["id"] + "/document")
        block = next(block for block in document["blocks"] if block["kind"] == "paragraph")
        target = target_for(self.app.store, self.cid, first["id"], block["id"])
        replacement = "A total 30.30; B total 20.00, scoped to the deduplicated input. [A1]\n"
        self.adapter.responses.append(text_response(replacement))
        second, _ = self.completed(self.message(request_id="report-revision-02", revision_id=first["id"],
                                               analysis_refs=[], report_target=target))
        self.assertEqual(second["content"], original[:block["start"]] + replacement + original[block["end"]:])
        self.adapter.responses.append(text_response("# Final progress\n\nCEDAR-47: 12 completed. Owner unassigned. [S2]\n\nA 30.30 and B 20.00; total 50.30. [A1]\n"))
        body = self.message(request_id="report-revision-03", revision_id=second["id"], source_ids=[])
        body.pop("analysis_refs")
        third, _ = self.completed(body)
        for artifact in (first, second, third):
            current = self.app.store.artifact(self.cid, artifact["id"])
            self.assertEqual(current["analysis_refs"], first["analysis_refs"])
        self.assertEqual(self.app.store.artifact(self.cid, first["id"])["content"], original)
        self.assertEqual(len(self.app.store.get(self.cid)["artifacts"]), 3)
        self.assertEqual(self.call("/analyses/" + self.analysis["id"]), self.analysis)

    def test_saved_report_review_document_and_markdown_bind_exact_table(self):
        self.upgrade()
        artifact, _ = self.completed()
        prefix = "/artifacts/" + artifact["id"]
        document = self.call(prefix + "/document")
        self.assertEqual(document.get("analysis_refs"), artifact["analysis_refs"])
        review = self.call(prefix + "/review")
        self.assertEqual(review["analysis_refs"], artifact["analysis_refs"])
        self.assertEqual(review["analyses"], [dict(reference=artifact["analysis_refs"][0], document=self.analysis["document"])])
        self.assertIn("not automatic fact verification", review["notice"])
        markdown = self.call(prefix + "/md").decode("utf-8")
        for value in (artifact["id"], self.analysis["id"], self.source["sha256"],
                      self.analysis["document"]["input_sha256"], self.analysis["document"]["output_sha256"],
                      "30.30", "15.150000", "20.00", "10.000000", "deduplicate", "row_start"):
            self.assertIn(value, markdown)
        self.assertIn(artifact["content"], markdown)

    @unittest.skipUnless(importlib.util.find_spec("docx"), "optional Word exporter dependency unavailable")
    def test_editable_word_contains_exact_bound_identity_provenance_and_table(self):
        from docx import Document
        self.upgrade()
        artifact, _ = self.completed()
        raw = self.call("/artifacts/" + artifact["id"] + "/docx")
        document = Document(io.BytesIO(raw))
        text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        table_values = [cell.text for table in document.tables for row in table.rows for cell in row.cells]
        self.assertEqual(document.core_properties.identifier, artifact["id"])
        for value in (self.analysis["id"], self.source["sha256"], self.analysis["document"]["input_sha256"],
                      self.analysis["document"]["output_sha256"], "deduplicate", "row_start"):
            self.assertIn(value, text)
        for value in ("30.30", "15.150000", "20.00", "10.000000"):
            self.assertIn(value, table_values)

    def test_bound_report_backup_recomputes_result_and_restores_same_refs(self):
        from pocketchat.office_store import encoded
        self.upgrade()
        artifact, _ = self.completed()
        try:
            raw = snapshot(self.app.store)
        except OfficeError as exc:
            self.fail("A valid bound report cannot be backed up: %s" % exc)
        data = validate(raw)
        self.assertEqual(data["database_version"], 8)
        restore(raw, self.base / "bound-restored")
        reopened = OfficeWorkspace(self.base / "bound-restored", self.config)
        try:
            self.assertEqual(reopened.store.artifact(self.cid, artifact["id"]), artifact)
        finally:
            reopened.close()
        for mode in ("wrong-digest", "drop-normalized", "old-schema"):
            changed = json.loads(raw)
            payload = json.loads(changed["data"]["tables"]["runs"][0]["payload"])
            if mode == "wrong-digest":
                payload["analysis_refs"][0]["output_sha256"] = "0" * 64
            elif mode == "drop-normalized":
                payload["analysis_refs"] = []
            else:
                changed["schema_version"] = "pocketchat-office-backup.v4"
                changed["data"]["database_version"] = 7
            changed["data"]["tables"]["runs"][0]["payload"] = encoded(payload)
            changed["sha256"] = hashlib.sha256(encoded(changed["data"]).encode()).hexdigest()
            with self.subTest(mode=mode), self.assertRaises(OfficeError):
                validate(encoded(changed).encode())
    def test_preview_sends_exact_frozen_result_and_only_explicit_raw_material(self):
        self.upgrade()
        try:
            preview = self.preview()
        except OfficeError as exc:
            self.fail("Owned exact report analysis was refused: %s" % exc)
        self.assertEqual(preview["source_ids"], [self.material["id"]])
        self.assertEqual(preview["explicit_analysis_ids"], [self.analysis["id"]])
        reference = preview["analysis_refs"][0]
        self.assertEqual({key: reference[key] for key in self.reference()}, self.reference())
        self.assertEqual(reference["citation"], "A1")
        self.assertEqual(reference["source"], self.analysis["document"]["input"]["source"])
        for field in ("selection", "types", "steps", "chart"):
            self.assertEqual(reference[field], self.analysis["document"]["input"][field])
        envelope = json.loads(preview["message"].split("\n", 1)[1])
        self.assertEqual(envelope["analysis_results"], [dict(reference=reference, document=self.analysis["document"])])
        self.assertEqual([source["content"] for source in envelope["sources"]],
                         [self.app.store.source(self.cid, self.material["id"])["text"]])
        self.assertEqual(preview["context_manifest"]["pending_context"], preview["message"])
        self.assertEqual(self.adapter.calls, [])

    def test_result_guidance_does_not_consume_unselected_chat_or_report_context(self):
        from pocketchat.office import INSTRUCTIONS
        self.upgrade()
        for protocol in ("chat", "responses"):
            self.app.config["wire_api"] = protocol
            key = "input" if protocol == "responses" else "messages"
            with self.subTest(protocol=protocol, selection="bound report"):
                bound = self.preview()
                self.assertEqual(bound["prepared_payload"][key][0]["content"], INSTRUCTIONS)
                self.assertIn("Saved analysis results", bound["prepared_payload"][key][0]["content"])
            for intent in ("chat", "report"):
                body = dict(prompt="Continue", intent=intent, source_ids=[], revision_id=None,
                            request_id="unselected-" + protocol + "-" + intent, consent=True)
                with self.subTest(protocol=protocol, selection=intent):
                    plain = self.preview(body)
                    self.assertNotIn("Saved analysis results", plain["prepared_payload"][key][0]["content"])
                    self.assertNotIn("analysis_results", plain["message"])
        self.assertEqual(self.adapter.calls, [])

    def test_closed_reference_hash_ownership_and_kind_refusals_have_no_side_effect(self):
        self.upgrade()
        before = snapshot(self.app.store)
        bad = [dict(self.reference(), input_sha256="0" * 64), dict(self.reference(), output_sha256="0" * 64),
               dict(self.reference(), extra="unknown"), dict(self.reference(), analysis_id="missing-result"),
               dict(self.reference(), schema_version="pocketchat-report-analysis-ref.v99")]
        for reference in bad:
            with self.subTest(reference=reference), self.assertRaises(OfficeError):
                self.preview(self.message(analysis_refs=[reference]))
        for fields in (dict(intent="chat"), dict(analysis_refs=[self.reference(), self.reference()]),
                       dict(analysis_refs="latest"), dict(branch_from="branch-run")):
            with self.subTest(fields=fields), self.assertRaises(OfficeError):
                self.preview(self.message(**fields))
        foreign = self.app.store.create("Foreign report")["id"]
        with self.assertRaises(OfficeError) as caught:
            self.app.preview(foreign, self.message(source_ids=[]))
        self.assertEqual(caught.exception.status, 404)
        self.app.store.db.execute("DELETE FROM conversations WHERE id=?", (foreign,))
        self.app.store.db.commit()
        self.assertEqual(snapshot(self.app.store), before)
        self.assertEqual(self.adapter.calls, [])

    def test_combined_source_result_count_and_utf8_bytes_are_bounded(self):
        self.upgrade()
        sources = [self.material["id"]] + [self.app.store.add_source(self.cid, "part%d.txt" % i, "Part") ["id"] for i in range(7)]
        with self.assertRaisesRegex(OfficeError, "eight|Eight"):
            self.preview(self.message(source_ids=sources))
        large = [self.app.store.add_source(self.cid, "large%d.txt" % i, "x" * (12 * 1024))["id"] for i in range(4)]
        with self.assertRaisesRegex(OfficeError, "48 KiB"):
            self.preview(self.message(source_ids=large))
        self.assertEqual(self.app.store.get(self.cid)["runs"], [])
        self.assertEqual(self.adapter.calls, [])

    def test_bound_report_requires_confirmation_and_preserves_completed_receipt(self):
        self.upgrade()
        body = self.message()
        with self.assertRaises(OfficeError) as caught:
            self.app.submit(self.cid, body)
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(self.adapter.calls, [])
        artifact, run = self.completed(body)
        self.assertEqual(run["request"]["analysis_refs"], [self.reference()])
        self.assertEqual(run["request"]["wire"]["analysis_refs"], [self.reference()])
        self.assertEqual(artifact["analysis_refs"], self.preview(self.message(request_id="inspect-again"))["analysis_refs"])
        self.assertEqual(len(self.adapter.calls), 1)
        self.app.store.archive(self.cid, True)
        confirmation = run["request"]["confirmation"]
        again = self.app.submit_confirmed(self.cid, body, confirmation)
        self.assertEqual(again["id"], run["id"])
        self.assertEqual(len(self.adapter.calls), 1)
        changed = copy.deepcopy(body)
        changed["analysis_refs"][0]["output_sha256"] = "0" * 64
        with self.assertRaises(OfficeError) as caught:
            self.app.submit_confirmed(self.cid, changed, confirmation)
        self.assertEqual(caught.exception.status, 409)

    def test_store_rejects_unconfirmed_or_noncanonical_bound_admission(self):
        self.upgrade()
        preview, bundle = self.app._preview_plan(self.cid, self.message())
        canonical = copy.deepcopy(bundle[0])
        canonical.update(confirmation=preview['confirmation'],
                         model_snapshot=dict(model=self.config['model'], provider=self.config['base_url']))
        bad = []
        unconfirmed = copy.deepcopy(canonical)
        unconfirmed.pop('confirmation')
        bad.append(unconfirmed)
        for change in (dict(intent='chat'), dict(analysis_refs=[]), dict(source_ids=[]),
                       dict(history_run_ids=['missing-history']), dict(extra='undeclared')):
            bad.append(dict(copy.deepcopy(canonical), **change))
        changed_wire = copy.deepcopy(canonical)
        changed_wire['wire']['analysis_refs'][0]['output_sha256'] = '0' * 64
        bad.append(changed_wire)
        for index, payload in enumerate(bad):
            with self.subTest(index=index):
                try:
                    run = self.app.store.begin(self.cid, 'bad-store-%02d' % index, payload)
                except OfficeError:
                    pass
                else:
                    self.app.store.finish(run['id'], 'failed', '', 'Synthetic cleanup')
                    self.fail('Store accepted a noncanonical bound report.')
        self.assertEqual(self.app.store.get(self.cid)['runs'], [])
        self.assertEqual(self.adapter.calls, [])

    def test_saved_projection_refuses_payload_context_and_artifact_identity_tampering(self):
        from pocketchat.office_store import encoded
        self.upgrade()
        artifact, run = self.completed()
        original = self.app.store.run(run['id'])['payload']
        for mode in ('wire-digest', 'omit-normalized', 'source-selection', 'prepared-context', 'prepared-message', 'kind'):
            payload = json.loads(original)
            if mode == 'wire-digest':
                payload['wire']['analysis_refs'][0]['input_sha256'] = '0' * 64
            elif mode == 'omit-normalized':
                payload.pop('analysis_refs')
            elif mode == 'source-selection':
                payload['source_ids'] = []
            elif mode == 'kind':
                payload['intent'] = 'chat'
            elif mode == 'prepared-message':
                prepared = payload['prepared_context']
                prepared['messages'][-1]['content'] = 'Unrelated transmitted material'
                prepared['payload']['messages'] = copy.deepcopy(prepared['messages'])
            else:
                payload['prepared_context']['manifest']['pending_context'] = 'Unrelated context'
            self.app.store.db.execute('UPDATE runs SET payload=? WHERE id=?', (encoded(payload), run['id']))
            try:
                with self.subTest(mode=mode), self.assertRaises(OfficeError):
                    self.app.store.artifact(self.cid, artifact['id'])
            finally:
                self.app.store.db.execute('UPDATE runs SET payload=? WHERE id=?', (original, run['id']))
                self.app.store.db.commit()
        for column, value in (('content', 'Wrong saved body'), ('sources', '[]'), ('predecessor', artifact['id'])):
            original_value = self.app.store._row('artifacts', artifact['id'])[column]
            self.app.store.db.execute('UPDATE artifacts SET ' + column + '=? WHERE id=?', (value, artifact['id']))
            try:
                with self.subTest(column=column), self.assertRaises(OfficeError):
                    self.app.store.artifact(self.cid, artifact['id'])
            finally:
                self.app.store.db.execute('UPDATE artifacts SET ' + column + '=? WHERE id=?', (original_value, artifact['id']))
                self.app.store.db.commit()
        self.assertEqual(self.app.store.artifact(self.cid, artifact['id']), artifact)

    def test_historical_result_selection_retains_a1_when_newer_a2_exists(self):
        self.upgrade()
        body = json.loads(self.app.store.db.execute('SELECT request FROM analyses WHERE id=?', (self.analysis['id'],)).fetchone()[0])
        newer = self.call('/analyses', dict(body, request_id='newer-result-02', steps=[], chart=None))
        self.assertNotEqual(newer['document']['output_sha256'], self.analysis['document']['output_sha256'])
        preview = self.preview()
        self.assertEqual([r['analysis_id'] for r in preview['analysis_refs']], [self.analysis['id']])
        self.assertEqual(preview['analysis_refs'][0]['citation'], 'A1')
        self.assertNotIn(newer['id'], preview['message'])
        artifact, _ = self.completed()
        later = self.preview(self.message(revision_id=artifact['id'], request_id='newer-selected-03',
                                          analysis_refs=[self.reference(newer)]))
        self.assertEqual([r['citation'] for r in later['analysis_refs']], ['A1', 'A2'])
        self.assertEqual(later['explicit_analysis_ids'], [newer['id']])

    def test_upgrade_io_and_active_request_refusals_preserve_schema_and_results(self):
        before = snapshot(self.app.store)
        with patch('pocketchat.office_backup._write_at', side_effect=OSError('Synthetic disk error')):
            with self.assertRaises(OfficeError):
                self.upgrade()
        self.assertEqual(snapshot(self.app.store), before)
        run = self.app.store.begin(self.cid, 'active-before-report-upgrade',
                                   dict(prompt='Pending', intent='chat', source_ids=[], revision_id=None))
        with self.assertRaises(OfficeError) as caught:
            self.upgrade()
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(self.app.store.db.execute('PRAGMA user_version').fetchone()[0], 7)
        self.app.store.finish(run['id'], 'cancelled', '', 'Stopped for synthetic test')
        self.assertEqual(self.call('/analyses/' + self.analysis['id']), self.analysis)
        self.assertEqual(self.adapter.calls, [])

    def test_real_cli_preview_confirm_revision_history_export_and_restore(self):
        self.serve()
        process = self.cli('upgrade', '--analysis-reports')
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(json.loads(process.stdout)['result']['database_version'], 8)
        args = ['report', 'create', '--conversation', self.cid, '--source', self.material['id'],
                '--analysis', self.analysis['id'], '--prompt', 'Report exact totals and missing owner.',
                '--request-id', 'real-cli-bound-report']
        preview_process = self.cli(*args)
        self.assertEqual(preview_process.returncode, 0, preview_process.stdout + preview_process.stderr)
        preview = json.loads(preview_process.stdout)['result']
        self.assertFalse(preview['sent'])
        self.assertEqual(preview['analysis_refs'][0]['analysis_id'], self.analysis['id'])
        self.assertEqual(self.adapter.calls, [])
        process = self.cli(*args, '--confirm', preview['confirmation'])
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        first_run = json.loads(process.stdout)['result']
        first = self.app.store.get(self.cid)['artifacts'][0]['id']
        self.adapter.responses.append(text_response('# Revised\n\nA 30.30; B 20.00. [A1]\n'))
        revised = ['report', 'revise', '--conversation', self.cid, '--version', first,
                   '--analysis', self.analysis['id'], '--prompt', 'Use a shorter title only.',
                   '--request-id', 'real-cli-bound-revision']
        process = self.cli(*revised)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        proof = json.loads(process.stdout)['result']['confirmation']
        process = self.cli(*revised, '--confirm', proof)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        for suffix in ('md', 'docx') if importlib.util.find_spec('docx') else ('md',):
            out = self.base / ('historical.' + suffix)
            exported = self.cli('export', '--conversation', self.cid, '--version', first,
                                '--format', suffix, '--out', str(out))
            self.assertEqual(exported.returncode, 0, exported.stdout + exported.stderr)
            self.assertEqual(out.read_bytes(), self.call('/artifacts/' + first + '/' + suffix))
        recovered = self.cli(*args, '--confirm', preview['confirmation'])
        self.assertEqual(recovered.returncode, 0, recovered.stdout + recovered.stderr)
        self.assertEqual(json.loads(recovered.stdout)['result']['id'], first_run['id'])
        backup = self.base / 'cli-backup.json'
        process = self.cli('backup', '--out', str(backup))
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        destination = self.base / 'cli-restored'
        process = self.cli('restore', '--from', str(backup), root=destination)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        inspected = self.cli('report', 'review', '--conversation', self.cid, '--version', first, root=destination)
        self.assertEqual(inspected.returncode, 0, inspected.stdout + inspected.stderr)
        self.assertEqual(json.loads(inspected.stdout)['result']['analyses'][0]['document'], self.analysis['document'])
        self.assertEqual(len(self.adapter.calls), 2)

    def test_interactive_analysis_draft_survives_reopen_and_chat_clears_selection(self):
        self.upgrade()
        self.serve()
        script = '/open ' + self.cid + '\n/report\n/analyses ' + self.analysis['id'] + '\nExact draft\n/quit\n'
        process = self.cli('interactive', interactive=script)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        draft = self.app.store.cli_state()['drafts'][self.cid]
        self.assertEqual(draft.get('analysis_refs'), [self.reference()])
        process = self.cli('interactive', interactive='/draft\n/analyses\n/quit\n')
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertNotIn('Office command refused', process.stdout)
        self.assertIn(self.analysis['id'], process.stdout)
        self.assertIn('Exact draft', process.stdout)
        process = self.cli('interactive', interactive='/chat\n/quit\n')
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertNotIn('analysis_refs', self.app.store.cli_state()['drafts'][self.cid])
        self.assertEqual(self.adapter.calls, [])

    @unittest.skipUnless(importlib.util.find_spec('docx'), 'optional Word exporter dependency unavailable')
    def test_word_heading_keeps_through_blank_separators_to_first_body(self):
        from docx import Document
        from pocketchat.office_docx import render_docx
        raw = render_docx('# Title\n\n\nFirst body.\n\n## Bilingual notes\n\n正文。\n', [])
        document = Document(io.BytesIO(raw))
        paragraphs = document.paragraphs
        for heading_text in ('Title', 'Bilingual notes'):
            index = next(i for i, p in enumerate(paragraphs) if p.text == heading_text)
            index += 1
            self.assertEqual(paragraphs[index].text, '')
            while not paragraphs[index].text:
                self.assertIs(paragraphs[index].paragraph_format.keep_with_next, True)
                index += 1
        ordinary_blank = next(i for i, p in enumerate(paragraphs) if p.text == 'First body.') + 1
        self.assertIsNot(paragraphs[ordinary_blank].paragraph_format.keep_with_next, True)

    def test_report_pending_reference_omission_is_refused_before_completion(self):
        from pocketchat.office_store import encoded
        self.upgrade()
        preview, bundle = self.app._preview_plan(self.cid, self.message())
        payload = copy.deepcopy(bundle[0])
        payload['confirmation'] = preview['confirmation']
        run = self.app.store.begin(self.cid, 'pending-corrupt-reference', payload)
        changed = copy.deepcopy(payload)
        changed.pop('analysis_refs')
        self.app.store.db.execute('UPDATE runs SET payload=? WHERE id=?', (encoded(changed), run['id']))
        self.app.store.db.commit()
        try:
            with self.assertRaises(OfficeError):
                self.app.store.finish(run['id'], 'completed', 'Saved reply', None, context=bundle[1])
            self.assertEqual(self.app.store.get(self.cid)['artifacts'], [])
        finally:
            self.app.store.db.execute('UPDATE runs SET payload=? WHERE id=?', (encoded(payload), run['id']))
            self.app.store.db.commit()
            if self.app.store.run(run['id'])['status'] in ('running', 'stopping'):
                self.app.store.finish(run['id'], 'failed', '', 'Synthetic cleanup')

    def test_failed_cancelled_and_interrupted_bound_receipts_reopen_without_replay(self):
        self.upgrade()
        for status in ('failed', 'cancelled', 'unknown'):
            body = self.message(request_id='lifecycle-' + status)
            preview, bundle = self.app._preview_plan(self.cid, body)
            payload = copy.deepcopy(bundle[0])
            payload['confirmation'] = preview['confirmation']
            run = self.app.store.begin(self.cid, body['request_id'], payload)
            if status != 'unknown':
                self.app.store.finish(run['id'], status, '', 'Synthetic terminal status')
            else:
                self.app.close()
                self.app = OfficeWorkspace(self.root, self.config)
            receipt = self.app.submit_confirmed(self.cid, body, preview['confirmation'])
            self.assertEqual((receipt['id'], receipt['status']), (run['id'], status))
            self.assertEqual(receipt['request']['analysis_refs'], [self.reference()])
            self.assertEqual(self.app.store.get(self.cid)['artifacts'], [])
        self.assertEqual(self.call('/analyses/' + self.analysis['id']), self.analysis)
        self.assertEqual(self.adapter.calls, [])

    def test_stale_analysis_confirmation_refuses_changed_model_or_result_selection(self):
        self.upgrade()
        body = self.message()
        preview = self.preview(body)
        changed = self.message(analysis_refs=[])
        with self.assertRaises(OfficeError) as caught:
            self.app.submit_confirmed(self.cid, changed, preview['confirmation'])
        self.assertTrue(caught.exception.request_not_accepted)
        self.app.model_revision += 1
        with self.assertRaises(OfficeError) as caught:
            self.app.submit_confirmed(self.cid, body, preview['confirmation'])
        self.assertTrue(caught.exception.request_not_accepted)
        self.assertEqual(self.app.store.get(self.cid)['runs'], [])
        self.assertEqual(self.adapter.calls, [])

    def test_both_protocols_refuse_coordinated_prepared_pending_message_tampering(self):
        self.upgrade()
        for protocol in ('chat_completions', 'responses'):
            self.app.config['wire_api'] = protocol
            preview, bundle = self.app._preview_plan(self.cid, self.message())
            prepared = bundle[2]
            payload = copy.deepcopy(bundle[0])
            payload.update(confirmation=preview['confirmation'],
                           model_snapshot=dict(model=self.app.config['model'], provider=self.app.config['base_url']),
                           prepared_context=dict(messages=prepared.messages, payload=prepared.payload, manifest=prepared.manifest))
            changed = payload['prepared_context']
            changed['messages'][-1]['content'] = 'Unrelated transmitted material'
            changed['payload']['input' if protocol == 'responses' else 'messages'] = copy.deepcopy(changed['messages'])
            with self.subTest(protocol=protocol):
                try:
                    run = self.app.store.begin(self.cid, 'tampered-' + protocol, payload)
                except OfficeError:
                    pass
                else:
                    self.app.store.finish(run['id'], 'failed', '', 'Synthetic cleanup')
                    self.fail('Coordinated prepared message tampering was accepted.')
        self.assertEqual(self.adapter.calls, [])
