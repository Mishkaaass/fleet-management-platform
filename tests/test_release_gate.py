import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from scripts.release_gate import source_identity,verify_receipt,verified_run,GATES,check_index_bytes,collect_sboms,profile_content

class ReleaseGateTests(unittest.TestCase):
    def test_source_identity_changes_and_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'docs').mkdir();(root/'docs/publication-files.txt').write_text('a.py\ndocs/publication-files.txt\n')
            a=root/'a.py';a.write_text('a');before=source_identity(root);a.write_text('b')
            self.assertNotEqual(before,source_identity(root))
            a.unlink();a.symlink_to('/etc/passwd')
            with self.assertRaises(ValueError):source_identity(root)

    def test_receipt_requires_exact_four_node_postgres_direct_review(self):
        r={'source_sha256':'abc','backend':'postgresql','nodes':4,'direct_browser':True,'full_fleet':True,'passed':True}
        verify_receipt(r,'abc')
        for k,v in [('backend','sqlite'),('nodes',2),('direct_browser',False),('full_fleet',False),('passed',False),('source_sha256','changed')]:
            with self.subTest(k=k),self.assertRaises(RuntimeError):verify_receipt({**r,k:v},'abc')

    def test_ci_exact_commit_all_jobs_must_pass(self):
        run={'headSha':'abc','status':'completed','conclusion':'success','databaseId':42}
        jobs=[{'name':n,'status':'completed','conclusion':'success'} for n in sorted(GATES)]
        self.assertEqual(verified_run([run],jobs,'abc'),42)
        for changed in [{**run,'headSha':'old'},{**run,'conclusion':'failure'},{**run,'status':'in_progress'}]:
            with self.assertRaises(RuntimeError):verified_run([changed],jobs,'abc')
        with self.assertRaises(RuntimeError):verified_run([run],jobs[:-1],'abc')
        with self.assertRaises(RuntimeError):verified_run([run],[{**jobs[0],'conclusion':'skipped'},*jobs[1:]],'abc')

    def test_index_must_match_reviewed_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'docs').mkdir();(root/'docs/publication-files.txt').write_text('a.py\ndocs/publication-files.txt\n')
            a=root/'a.py';a.write_text('a')
            subprocess.run(['git','init','-q','-b','main'],cwd=root,check=True)
            subprocess.run(['git','add','a.py','docs/publication-files.txt'],cwd=root,check=True)
            check_index_bytes(root)
            a.write_text('b')
            with self.assertRaises(RuntimeError):check_index_bytes(root)

    def test_release_assets_are_limited_to_verified_scan_groups(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);downloaded=base/'download';out=base/'assets';out.mkdir()
            group=downloaded/'fleet-cluster-123456abcdef';group.mkdir(parents=True)
            (group/'scanned-images.json').write_text(json.dumps({r:{'image_id':'sha256:'+'a'*64} for r in ('fleet','postgres')}))
            for role in ('fleet','postgres'):
                (group/(role+'-sbom.json')).write_text(json.dumps({'bomFormat':'CycloneDX','components':[]}))
            (group/'container-tail.log').write_text('private log must never become a release asset')
            assets=collect_sboms(downloaded,out)
            self.assertEqual(len(assets),3)
            self.assertFalse(any('log' in Path(a).name for a in assets))
            (group/'postgres-sbom.json').write_text('{}')
            with self.assertRaisesRegex(RuntimeError,'CycloneDX'):collect_sboms(downloaded,out)
            (group/'postgres-sbom.json').unlink()
            with self.assertRaisesRegex(RuntimeError,'missing'):collect_sboms(downloaded,out)

    def test_profile_update_is_narrow_and_idempotent(self):
        original='# Owner\n\n## Selected engineering projects\n\n| Area | Project | What to explore |\n| --- | --- | --- |\n| Other | Project | Original content |\n\n## Engineering evidence\n\n- Other evidence.\n'
        edited=profile_content(original,42)
        self.assertIn('| Other | Project | Original content |',edited)
        self.assertIn('- Other evidence.',edited)
        self.assertEqual(edited,profile_content(edited,42))
        with self.assertRaises(RuntimeError):profile_content('Unexpected profile',42)
        with self.assertRaises(RuntimeError):profile_content(edited,43)

    def test_publication_secret_guard(self):
        path=Path(__file__).resolve().parents[1]/'scripts/check-publication.py'
        spec=importlib.util.spec_from_file_location('publication_guard',path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        for sample in (b'gh' + b'p_' + b'A'*36, b'AK' + b'IA' + b'A'*16, b'http://127.0.0.1:18788/#'+b'a'*43, b'-----BEGIN '+b'PRIVATE KEY-----'):
            self.assertTrue(module.contains_secret(sample))
        self.assertFalse(module.contains_secret(b'sha256:' + b'a'*64))
