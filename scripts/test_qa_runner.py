#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression checks for the scope flags of the film QA runner (skills/demo-video-builder/scripts/film/qa_film.py):
both forms of --profile, --only, --variant, the built-in length cap row, the single open frame row, the context
keys added in v5.3, the refusal of a span and a project folder with square brackets in its name.

    python scripts/test_qa_runner.py

One small project in a temporary folder: a two-second 1920x1080 film made with ffmpeg, a script, a variant script that
builds on it, a timeline and three stand-in gate modules. No browser and no real gate module runs. Skipped when ffmpeg
or ffprobe is not on the path, or Pillow is not installed (the credit check reads the end screen with it).
"""
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'skills/demo-video-builder/scripts'
FILM = SCRIPTS / 'film'
TOY = ("GATE_NAMES = ['toy row']\n\n\ndef run(ctx):\n"
       "    p = ctx['phases'][0]\n"
       "    return [('toy row', True, '%s %s %s %s %s' % (p['name'], p['text'], p['draft'], ctx['variant'], ctx['spoken'] is ctx['words']))]\n")
POSTER = ("GATE_NAMES = ['open frame']\n\n\ndef run(ctx):\n"
          "    if ctx['cfg'].get('open') == 'poster':\n"
          "        return [('open frame', True, 'stand-in poster row')]\n"
          "    return [('open frame', True, 'not configured - skipped (stand-in)')]\n")
# a gate that runs the variant's script a second time by its path, the way the text gate does for the pace row
AGAIN = ("import importlib.util, os\nGATE_NAMES = ['script again']\n\n\ndef run(ctx):\n"
         "    entry = next(v for v in ctx['cfg']['variants'] if v['lang'] == ctx['variant'])\n"
         "    spec = importlib.util.spec_from_file_location('script_again', os.path.join(ctx['project'], entry['script']))\n"
         "    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)\n"
         "    return [('script again', True, ' '.join(sorted(mod.SCENES)))]\n")
# a variant script that builds on the source script instead of standing alone
VARIANT_SCRIPT = ('from vo_script import SCENES as SOURCE\n'
                  'SCENES = {"film_zz": {"phases": [dict(p, text="Acme est une entreprise fictive.") for p in SOURCE["film"]["phases"]]}}\n'
                  'PLACED = {}\n')


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe') and importlib.util.find_spec('PIL'), 'ffmpeg, ffprobe and Pillow are needed')
class RunnerScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='qa_runner_')
        p = cls.p = Path(cls.tmp)
        for d in ('out/spans', 'gates', 'tools', 'scenes'):
            (p / d).mkdir(parents=True)
        shutil.copy2(FILM / 'qa_film.py', p / 'qa_film.py')
        shutil.copy2(SCRIPTS / 'credit.py', p / 'credit.py')
        for tool in ('lang_clock.py', 'span.py', 'review_sheets.py', 'colour.py', 'storyboard.py'):
            shutil.copy2(FILM / 'tools' / tool, p / 'tools' / tool)
        (p / 'gates/text_gate.py').write_text(TOY, encoding='utf-8')
        (p / 'gates/poster_gate.py').write_text(POSTER, encoding='utf-8')
        (p / 'gates/again_gate.py').write_text(AGAIN, encoding='utf-8')
        (p / 'vo_script.py').write_text('SCENES = {"film": {"phases": [{"name": "a", "voice": "n", "text": "Acme  is a fictional company."}]}}\n',
                                        encoding='utf-8')
        (p / 'vo_script_zz.py').write_text(VARIANT_SCRIPT, encoding='utf-8')
        (p / 'scenes/film.html').write_text('<html><body><script src="timing_film.js"></script></body></html>\n', encoding='utf-8')
        (p / 'out/timeline.json').write_text(json.dumps({'total': 1.0, 'cuts': []}), encoding='utf-8')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=s=1920x1080:r=30:d=2', '-f', 'lavfi', '-i', 'sine=f=440:d=2',
                        '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', str(p / 'out/film.mp4')], check=True)
        shutil.copy2(p / 'out/film.mp4', p / 'out/spans/range.mp4')
        shutil.copy2(p / 'out/film.mp4', p / 'out/film_zz.mp4')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def qa(self, *args, film=None, qa=None):
        """(exit code, printed text) of one run of the runner on the project."""
        (self.p / 'film.json').write_text(json.dumps(dict({'name': 'film', 'output': 'out/film.mp4'}, **(film or {}))), encoding='utf-8')
        (self.p / 'qa.json').write_text(json.dumps(dict({'authored': []}, **(qa or {}))), encoding='utf-8')
        for name in ('qa_report.json', 'qa_report_scoped.json'):
            if (self.p / 'out' / name).exists():
                (self.p / 'out' / name).unlink()
        r = subprocess.run([sys.executable, str(self.p / 'qa_film.py')] + list(args), capture_output=True, text=True, encoding='utf-8',
                           errors='replace', cwd=str(self.p), stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout + r.stderr

    def report(self, name='qa_report.json'):
        return json.loads((self.p / 'out' / name).read_text(encoding='utf-8'))

    def test_only_runs_the_named_rows_and_gives_no_verdict(self):
        code, out = self.qa('--only', 'container,duration,length_cap')
        self.assertEqual(code, 0, out)
        self.assertIn('scoped run - not a release verdict', out)
        self.assertNotIn('ALL GATES PASS', out)
        self.assertIn('length cap         PASS  not configured - skipped', out)
        self.assertNotIn('loudness', out)
        self.assertNotIn('CREDIT', out)
        rep = self.report('qa_report_scoped.json')
        self.assertEqual((rep['profile'], rep['only'], rep['failed']), ('scoped', ['container', 'duration', 'length cap'], []))
        self.assertFalse((self.p / 'out/qa_report.json').exists(), 'a scoped run must not write the report of a verdict')

    def test_only_takes_module_names_and_plugin_row_names(self):
        for names in ('text', 'text_gate', 'toy row', 'Toy_Row'):
            code, out = self.qa('--only=' + names)
            self.assertEqual(code, 0, out)
            self.assertIn('toy row            PASS  a Acme is a fictional company. False None True', out)
            self.assertEqual(self.report('qa_report_scoped.json')['only'], ['text_gate'])
        code, out = self.qa('--only', 'container', 'text')
        self.assertEqual(self.report('qa_report_scoped.json')['only'], ['container', 'text_gate'], out)

    def test_a_failing_scoped_run_exits_one(self):
        code, out = self.qa('--only', 'length cap', film={'max_length_s': 1.5})
        self.assertEqual(code, 1, out)
        self.assertIn('FAILED: length cap  (1 failed)', out)
        self.assertIn('scoped run - not a release verdict', out)

    def test_length_cap(self):
        for cap, passes, words in ((60, True, 'max_length_s 60 s'), (2.5, True, 'max_length_s 2.5 s'), (1.5, False, 's over)'),
                                   ('60', False, 'is not a positive number of seconds'), (True, False, 'is not a positive number of seconds')):
            code, out = self.qa('--only', 'length cap', film={'max_length_s': cap})
            self.assertEqual(code, 0 if passes else 1, (cap, out))
            self.assertIn(words, out)

    def test_usage_errors_exit_two_before_anything_is_measured(self):
        for args in (['--only', 'nothing_here'], ['--only'], ['--only='], ['--profile'], ['--profile=nope'], ['--profile', 'nope']):
            code, out = self.qa(*args)
            self.assertEqual(code, 2, (args, out))
            self.assertNotIn('QA  ', out)

    def test_both_forms_of_the_profile_flag(self):
        for prof in ('picture', 'words'):
            for args in (['--profile', prof], ['--profile=' + prof]):
                code, out = self.qa(*args)
                self.assertIn('profile %s: 1 gate modules (text_gate)' % prof, out, args)
                self.assertIn('toy row            PASS', out)
                self.assertNotIn('scoped run', out)
                self.assertIn('failed)  - profile %s, not the full run' % prof, out)
                self.assertIn('CREDIT', out)
                rep = self.report()
                self.assertEqual(rep['profile'], prof)
                self.assertEqual([g['name'] for g in rep['gates']].count('open frame'), 1)
                self.assertEqual(sorted(rep), ['failed', 'film', 'gates', 'profile'])

    def test_one_open_frame_row(self):
        code, out = self.qa('--only', 'open frame,poster')
        self.assertEqual(out.count('open frame  '), 1, out)
        self.assertIn('open frame         PASS  mean', out)
        code, out = self.qa('--only', 'open frame', film={'genre': 'social'})
        self.assertIn('open frame         PASS  mean', out)
        code, out = self.qa('--only', 'open frame', film={'open': 'poster'})
        self.assertEqual(out.count('open frame  '), 1, out)
        self.assertIn('stand-in poster row', out)
        code, out = self.qa('--profile=words', film={'open': 'poster'})          # the poster gate is not in this profile
        self.assertIn('(gates/poster_gate.py was not in this run)', out)
        self.assertEqual([g['name'] for g in self.report()['gates']].count('open frame'), 1)

    def test_the_full_profile_keeps_its_closing_line(self):
        code, out = self.qa(qa={'gates': []})                                    # no gate module: the built-in rows and CREDIT
        self.assertNotIn('not the full run', out)
        self.assertRegex(out, r'\n(ALL GATES PASS|FAILED: .*)  \(\d+ failed\)\s*$')
        self.assertEqual(self.report()['profile'], 'full')

    def test_variant(self):
        code, out = self.qa('--variant', 'zz', '--only', 'container')
        self.assertEqual(code, 1, out)
        self.assertIn('film.json has no variant "zz"', out)
        code, out = self.qa('--variant=zz', '--only', 'container', film={'variants': [{'lang': 'zz', 'script': 'vo_script_none.py'}]})
        self.assertEqual(code, 1, out)
        self.assertIn('its script vo_script_none.py is missing', out)
        self.assertNotIn('QA  ', out)
        code, out = self.qa('--variant=zz', '--only', 'container', film={'variants': [{'lang': 'zz'}]})     # no script of its own: the scene has to be in vo_script.py
        self.assertEqual(code, 1, out)
        self.assertIn('has no scene "film_zz" in SCENES', out)
        self.assertNotIn('QA  ', out)

    def test_a_timeline_exported_for_another_film_stops_the_run(self):
        variants = [{'lang': 'zz', 'script': 'vo_script_zz.py'}]
        (self.p / 'vo').mkdir(exist_ok=True)
        try:
            for name, args, remedy in (('film', [], 'python build_film.py --skip-render'), ('film_zz', ['--variant', 'zz'], 'python build_film.py --variant zz --skip-render')):
                clock = self.p / 'vo' / (name + '_phases.json')
                clock.write_text(json.dumps({'total': 3.0, 'phases': []}), encoding='utf-8')      # the timeline of the project says 1.0 s
                code, out = self.qa(*args, '--only', 'container', film={'variants': variants})
                clock.unlink()
                self.assertEqual(code, 1, out)
                self.assertIn('out/timeline.json was exported for another film of this project', out)
                self.assertIn('build %s again' % name, out)
                self.assertTrue(out.rstrip().endswith(remedy), out)
                self.assertNotIn('QA  ', out)
            clock = self.p / 'vo/film_phases.json'
            clock.write_text(json.dumps({'total': 3.0, 'phases': []}), encoding='utf-8')
            code, out = self.qa('--only', 'container')                                             # no variants in film.json: nothing is compared
            self.assertEqual(code, 0, out)
        finally:
            shutil.rmtree(self.p / 'vo', ignore_errors=True)

    def test_a_variant_is_checked_with_its_own_script_keys_and_tail(self):
        entry = {'lang': 'zz', 'script': 'vo_script_zz.py', 'max_length_s': 1.5}
        code, out = self.qa('--variant', 'zz', '--only', 'length cap,required lines,text,again', film={'variants': [entry], 'max_length_s': 60},
                            qa={'required_phrases': ['fictional'], 'variants': {'zz': {'required_phrases': ['fictive']}}})
        self.assertIn('QA  ' + str(Path('out/film_zz.mp4')), out)
        self.assertIn('toy row            PASS  a Acme est une entreprise fictive. False zz True', out)
        self.assertIn('required lines     PASS  1 present', out)                 # qa.json "variants" replaces the top-level key
        self.assertIn('max_length_s 1.5 s', out)                                 # the entry's own cap, not the film's
        self.assertIn('script again       PASS  film_zz', out)                   # the script builds on vo_script.py and a gate can run it again
        self.assertEqual(self.report('qa_report_scoped.json')['variant'], 'zz')
        for tail, passes in ((9.0, True), (0.2, False)):                         # a two-second film on a one-second clock
            code, out = self.qa('--variant', 'zz', '--only', 'duration', film={'variants': [dict(entry, tail=tail)]})
            self.assertEqual(code, 0 if passes else 1, out)
            self.assertIn('(+ %.1f s tail)' % tail, out)

    def test_a_span_is_refused(self):
        for args in (['--only', 'container'], ['--profile', 'words']):
            code, out = self.qa(*args, film={'output': 'out/spans/range.mp4'})
            self.assertEqual(code, 1, out)
            self.assertIn('REFUSING: ', out)
            self.assertIn('QA judges the film of one full render.', out)
            self.assertNotIn('container', out)

    def test_a_project_folder_with_square_brackets_runs_its_gate_modules(self):
        # a file pattern reads [ and ] as a set of letters: where the runner lists gates/*.py the folder name is escaped
        twin = Path(self.tmp + ' [take 2]')
        shutil.copytree(self.p, twin)
        try:
            for name in ('poster_gate.py', 'again_gate.py'):
                (twin / 'gates' / name).unlink()
            self.p = twin                                                        # this test only: qa() and report() read self.p
            code, out = self.qa()                                                # the full profile lists the gate modules itself
            self.assertIn('toy row            PASS', out)
            self.assertIn('toy row', [g['name'] for g in self.report()['gates']])
            code, out = self.qa('--only', 'text')                                # and --only finds a module by its name
            self.assertEqual(code, 0, out)
            self.assertIn('toy row            PASS', out)
        finally:
            shutil.rmtree(twin, ignore_errors=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
