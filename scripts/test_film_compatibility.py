#!/usr/bin/env python3
"""Regression checks for loudness time slots and complete credit-aware muxing, and for the steps of build_film.py
that need no browser: the record of the Draft mark, the exit code of the determinism canary, the caption ink probe.
The last class holds the credit to the last frame of a stamped film."""
import contextlib
import importlib.util
import io
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

FILM = Path(__file__).resolve().parents[1] / 'skills/demo-video-builder/scripts/film'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate = load('film_audio_gate', FILM / 'gates/audio_gate.py')


class MomentaryTests(unittest.TestCase):
    def measure(self, metadata, pcm=None, channels=1, band=None):
        calls = [SimpleNamespace(stdout=metadata, stderr='')]
        if pcm is not None:
            calls += [SimpleNamespace(stdout=json.dumps({'streams': [{'channels': channels}]})),
                      SimpleNamespace(stdout=pcm.astype(np.float32).tobytes())]
        with patch.object(gate.subprocess, 'run', side_effect=calls) as run:
            result = gate.momentary_lufs('fixture.wav', band)
            return result, run.call_args_list

    def test_finite_values_keep_order(self):
        values, calls = self.measure('lavfi.r128.M=-20\nlavfi.r128.M=-25\n')
        self.assertEqual(values.tolist(), [-20, -25])
        self.assertEqual(len(calls), 1)
        self.assertIn('0:a:0', calls[0].args[0])

    def test_negative_infinity_on_silence_keeps_slot(self):
        values, _ = self.measure('lavfi.r128.M=-inf\n', np.zeros(4800))
        self.assertEqual(values.tolist(), [-120])

    def test_negative_infinity_on_non_silence_fails(self):
        with self.assertRaises(RuntimeError):
            self.measure('lavfi.r128.M=-inf\n', np.ones(4800))

    def test_silent_nan_keeps_clock_slot(self):
        values, _ = self.measure('lavfi.r128.M=-20\nlavfi.r128.M=nan\nlavfi.r128.M=-25\n', np.zeros(14400))
        self.assertEqual(values.tolist(), [-20, -120, -25])

    def test_non_silent_nan_fails(self):
        with self.assertRaises(RuntimeError):
            self.measure('lavfi.r128.M=nan\n', np.ones(4800))

    def test_opposite_channels_cannot_cancel_to_silence(self):
        with self.assertRaises(RuntimeError):
            self.measure('lavfi.r128.M=nan\n', np.tile([1, -1], (4800, 1)), channels=2)

    def test_nonfinite_pcm_fails(self):
        with self.assertRaises(RuntimeError):
            self.measure('lavfi.r128.M=nan\n', np.full(4800, np.nan))

    def test_empty_pcm_fails(self):
        with self.assertRaises(RuntimeError):
            self.measure('lavfi.r128.M=nan\n', np.array([]))

    def test_truncated_pcm_window_fails(self):
        with self.assertRaises(RuntimeError):
            self.measure('lavfi.r128.M=nan\nlavfi.r128.M=-20\n', np.zeros(4799))

    def test_silent_partial_final_window_passes(self):
        result, _ = self.measure('lavfi.r128.M=-20\nlavfi.r128.M=-25\nlavfi.r128.M=nan\n', np.zeros(12000))
        self.assertEqual(result.tolist(), [-20, -25, -120])

    def test_non_silent_partial_final_window_fails(self):
        with self.assertRaises(RuntimeError):
            self.measure('lavfi.r128.M=-20\nlavfi.r128.M=-25\nlavfi.r128.M=nan\n', np.ones(12000))

    def test_infinite_measurement_fails_even_on_silence(self):
        with self.assertRaises(RuntimeError):
            self.measure('lavfi.r128.M=inf\n', np.zeros(4800))

    def test_band_is_applied_to_silence_verification(self):
        _, calls = self.measure('lavfi.r128.M=nan\n', np.zeros(4800), band=(250, 3500))
        self.assertIn('acrossover=split=250 3500', ' '.join(calls[-1].args[0]))

    def test_decoder_errors_propagate(self):
        with patch.object(gate.subprocess, 'run', side_effect=subprocess.CalledProcessError(1, 'ffmpeg')):
            with self.assertRaises(subprocess.CalledProcessError):
                gate.momentary_lufs('broken.wav')


class BuilderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'vo').mkdir()
        (self.root / 'vo/film_phases.json').write_text(json.dumps({'total': 0.4}))
        shutil.copy2(FILM / 'build_film.py', self.root / 'build_film.py')
        shutil.copy2(FILM.parent / 'credit.py', self.root / 'credit.py')

    def builder(self, **config):
        (self.root / 'film.json').write_text(json.dumps(config))
        return load('fixture_builder', self.root / 'build_film.py')

    def test_lra_defaults_and_validation(self):
        self.assertEqual(self.builder().LUFS_LRA, 11)
        self.assertEqual(self.builder(loudness_range=20).LUFS_LRA, 20)
        for value in (0, 51, 'nan', 'inf', True, False, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.builder(loudness_range=value)

    def test_mux_credit_default_and_explicit_omission(self):
        for enabled in (True, False):
            builder = self.builder(**({} if enabled else {'creator_credit': False}))
            with patch.object(builder, 'run') as run, patch.object(builder, 'tool_versions', return_value=('test', 'test')), patch.object(builder, 'video_frames', return_value=120):
                builder.mux()
            command = run.call_args.args[0]
            self.assertNotIn('-shortest', command)
            self.assertEqual(float(command[command.index('-t') + 1]), 4)
            self.assertEqual('FDE Demo Builder' in command[command.index('-metadata') + 1], enabled)

    def test_mux_rejects_a_dropped_frame(self):
        builder = self.builder()
        with patch.object(builder, 'run'), patch.object(builder, 'tool_versions', return_value=('test', 'test')), patch.object(builder, 'video_frames', side_effect=[120, 119]):
            with self.assertRaisesRegex(SystemExit, 'frame count'):
                builder.mux()

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg tools not installed')
    def test_live_mux_preserves_all_frames(self):
        self.assert_live_mux(.4)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg tools not installed')
    def test_live_mux_preserves_fractional_clock_frames(self):
        self.assert_live_mux(.417)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg tools not installed')
    def test_live_default_credit_preserves_final_frames(self):
        self.assert_live_mux(.417, credit=True)

    def assert_live_mux(self, total, credit=False):
        (self.root / 'vo/film_phases.json').write_text(json.dumps({'total': total}))
        builder = self.builder(**({} if credit else {'creator_credit': False}))
        duration = total + builder.TAIL
        size = '640x360' if credit else '160x90'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                        f'color=c=green:s={size}:r=30:d={duration}', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', builder.SEG], check=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                        f'sine=frequency=440:sample_rate=48000:duration={duration}', '-ac', '2', builder.MASTER], check=True)
        builder.mux()
        result = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-show_streams',
                                 '-show_format', '-of', 'json', builder.PRE], check=True, capture_output=True, text=True)
        doc = json.loads(result.stdout)
        video = next(s for s in doc['streams'] if s['codec_type'] == 'video')
        self.assertEqual(int(video['nb_read_frames']), math.ceil(duration * 30))
        self.assertAlmostEqual(float(doc['format']['duration']), duration, delta=1 / 30)
        self.assertEqual('FDE Demo Builder' in doc['format']['tags'].get('comment', ''), credit)
        subprocess.run(['ffmpeg', '-v', 'error', '-i', builder.PRE, '-f', 'null', '-'], check=True)
        builder.credit()
        self.assertEqual(builder.video_frames(builder.FILM), math.ceil(duration * 30))


class DraftMarkTests(unittest.TestCase):
    """The build records whether the scene drew the Draft mark, and reads the status as the scene's data carries it."""
    # chr(0xFEFF) is a byte order mark, which JavaScript's trim() removes; chr(0x85) and chr(0x1F) are characters that
    # Python's strip() removes and JavaScript's trim() leaves: the scene draws the mark for them, so the build must say so
    APPROVED = ['approved', 'Approved', '  APPROVED\n', chr(0xFEFF) + 'approved']
    NOT_APPROVED = ['approved' + chr(0x85), 'approved' + chr(0x1F), 'draft', 'Draft ', 'final', '', None, 5, True, ['approved']]
    OLD_TAKES = ('import json, os\n\n\ndef record(project, wall_s, frames, workers, gl=None, gl_renderer=None, film=None, scene=None, shots=None, colour=None):\n'
                 '    rec = {"take": 1, "wall_s": wall_s, "frames": frames, "workers": workers, "scene_md5": "0", "film": film, "colour": colour}\n'
                 '    with open(os.path.join(project, "out", "takes.jsonl"), "a", encoding="utf-8") as fh:\n'
                 '        fh.write(json.dumps(rec) + "\\n")\n    return rec\n\n\ndef keep(project):\n    return None\n')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for folder in ('vo', 'tools', 'out', 'scenes/lib'):
            (self.root / folder).mkdir(parents=True)
        (self.root / 'vo/film_phases.json').write_text(json.dumps({'total': 0.4}))
        shutil.copy2(FILM / 'build_film.py', self.root / 'build_film.py')
        shutil.copy2(FILM / 'tools/takes.py', self.root / 'tools/takes.py')
        (self.root / 'out/seg_film.mp4').write_bytes(b'the first picture')
        self.renders = 0
        sys.modules.pop('takes', None)                      # every test imports the takes.py of its own folder
        self.addCleanup(sys.modules.pop, 'takes', None)

    def builder(self, **config):
        (self.root / 'film.json').write_text(json.dumps(dict({'name': 'film', 'output': 'out/film.mp4'}, **config)), encoding='utf-8')
        return load('fixture_builder', self.root / 'build_film.py')

    def takes(self):
        ledger = self.root / 'out/takes.jsonl'
        return [json.loads(line) for line in ledger.read_text(encoding='utf-8').splitlines()] if ledger.exists() else []

    def receipt(self):
        path = self.root / 'out/seg_film.render.json'
        return json.loads(path.read_text(encoding='utf-8')) if path.exists() else None

    def build(self, render, stops=False, **config):
        """(the take, what was printed) of one build: the plan step, a render that is stood in for or none, the ledger.
        stops=True is a build that stops after its render, as one does whose mix fails: it writes no take (None)."""
        builder = self.builder(**config)
        with patch.object(builder, 'run'), patch.object(builder, 'run_receipt'), patch.object(builder, 'head_fade_check'), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            builder.plan()
            if render:
                self.renders += 1
                (self.root / 'out/seg_film.mp4').write_bytes(b'a picture, rendered again ' + b'.' * self.renders)
                builder.render()
            if not stops:
                builder.take_ledger()
        return (None if stops else self.takes()[-1]), out.getvalue()

    def test_status_is_read_without_regard_to_capitals(self):
        builder = self.builder()
        for status in self.APPROVED:
            self.assertEqual(builder.film_status({'status': status}), 'approved', repr(status))
            self.assertFalse(builder.draws_draft_mark({'labels': {'draft': True}, 'status': status}), repr(status))
        for status in self.NOT_APPROVED:
            self.assertNotEqual(builder.film_status({'status': status}), 'approved', repr(status))
            self.assertTrue(builder.draws_draft_mark({'labels': {'draft': True}, 'status': status}), repr(status))
        self.assertEqual(builder.film_status({}), 'draft')
        for cfg in ({}, {'status': 'draft'}, {'labels': {}}, {'labels': {'draft': False}}, {'labels': {'draft': 'true'}}, {'labels': 'draft'}, {'labels': ['draft']}, []):
            self.assertFalse(builder.draws_draft_mark(cfg), cfg)

    def test_the_build_and_the_delivery_tool_read_the_status_alike(self):
        builder, deliver = self.builder(), load('fixture_deliver', FILM / 'tools/deliver.py')
        self.assertEqual(deliver.JS_TRIM, builder.JS_TRIM)
        for status in self.APPROVED + self.NOT_APPROVED:
            self.assertEqual(deliver.film_status({'status': status}), builder.film_status({'status': status}), repr(status))
        self.assertEqual(deliver.film_status({}), builder.film_status({}))

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_the_build_and_the_scene_data_agree_on_every_spelling(self):
        shutil.copy2(FILM / 'export_timeline.js', self.root / 'export_timeline.js')
        for lib in ('grammar.js', 'timeline.js', 'footage.js'):
            shutil.copy2(FILM / 'lib' / lib, self.root / 'scenes/lib' / lib)
        (self.root / 'scenes/timing_film_data.js').write_text(
            'module.exports = {PHASES: {total: 2, phases: [{name: "a", start: 0.1, dur: 1.5}]}, WORDS: {a: [{t: 0.1, d: 0.2, w: "Acme"}]}};\n')
        (self.root / 'scenes/shots.js').write_text('window.FILM = {};\nwindow.SHOTS = [];\n')
        cases = [{'labels': {'draft': True}, 'status': s} for s in self.APPROVED + self.NOT_APPROVED] + [{'labels': {'draft': True}}, {'status': 'Approved'}, {}]
        for config in cases:
            builder = self.builder(**config)
            subprocess.run(['node', 'export_timeline.js', 'scenes/timing_film_data.js', 'scenes/shots.js'], cwd=self.root, check=True, capture_output=True)
            text = (self.root / 'scenes/film_cfg_data.js').read_text(encoding='utf-8')
            data = json.loads(text[text.index('window.FILM_CFG = ') + len('window.FILM_CFG = '):text.rindex(';')])
            scene_draws = isinstance(data.get('labels'), dict) and data['labels'].get('draft') is True and data.get('status') != 'approved'   # the scene template's test
            self.assertEqual(builder.draws_draft_mark(), scene_draws, config)
            if isinstance(config.get('status'), str):
                self.assertEqual(data['status'], builder.film_status(config) if config['status'] else '', config)
            else:
                self.assertEqual(data.get('status'), config.get('status'), config)      # absent stays absent; a value that is not text is left as it is

    def test_a_render_records_the_mark_and_a_build_without_a_render_keeps_it(self):
        take, said = self.build(True, labels={'draft': True}, status='draft')
        size = (self.root / 'out/seg_film.mp4').stat().st_size
        self.assertIs(take['draft_mark'], True)
        self.assertEqual(take['picture'], {'file': 'out/seg_film.mp4', 'bytes': size})
        self.assertEqual({k: v for k, v in self.receipt().items() if k != 'when'},
                         {'picture': {'file': 'out/seg_film.mp4', 'bytes': size}, 'draft_mark': True, 'after_take': 0})
        self.assertIn('Draft mark: the scene draws it on this picture', said)
        take, said = self.build(False, labels={'draft': True}, status='approved')       # the status edited by hand, then --skip-render
        self.assertIs(take['draft_mark'], True)
        self.assertIn('nothing was rendered, so this take keeps what take 1 recorded for out/seg_film.mp4: the mark is in the picture', said)
        take, said = self.build(True, labels={'draft': True}, status='Approved')        # a new render once the film is approved, in any capitals
        self.assertIs(take['draft_mark'], False)
        self.assertIs(self.receipt()['draft_mark'], False)
        self.assertNotIn('Draft mark', said)
        take, said = self.build(False, labels={'draft': True}, status='draft')          # the status set back with no render: the picture is still clean
        self.assertIs(take['draft_mark'], False)
        self.assertIn('keeps what take 3 recorded for out/seg_film.mp4: no mark in the picture', said)
        (self.root / 'out/seg_film.mp4').write_bytes(b'rendered by hand, outside the build')
        take, said = self.build(False, labels={'draft': True}, status='draft')
        self.assertNotIn('draft_mark', take)
        self.assertIn('no receipt and no take vouch for the Draft mark of out/seg_film.mp4', said)

    def test_a_build_that_stops_after_its_render_leaves_the_receipt(self):
        take, said = self.build(True, stops=True, labels={'draft': True}, status='draft')    # the picture is there, the mix fails: no take
        self.assertIsNone(take)
        self.assertEqual(self.takes(), [])
        self.assertIs(self.receipt()['draft_mark'], True)
        take, said = self.build(False, labels={'draft': True}, status='approved')       # approved by hand, the film finished with --skip-render
        self.assertIs(take['draft_mark'], True)
        self.assertIn('nothing was rendered, so this take keeps what the render of ', said)
        self.assertIn(' recorded for out/seg_film.mp4: the mark is in the picture', said)
        take, said = self.build(True, stops=True, labels={'draft': True}, status='approved')  # rendered again as approved; that build stops too
        self.assertIs(self.receipt()['draft_mark'], False)
        self.assertEqual(self.receipt()['after_take'], 1)   # the receipt says which takes are older than its render
        take, said = self.build(False, labels={'draft': True}, status='approved')
        self.assertIs(take['draft_mark'], False)
        self.assertNotIn('Draft mark', said)

    def test_a_film_with_none_of_the_keys(self):
        take, said = self.build(True)
        self.assertIs(take['draft_mark'], False)
        self.assertIs(self.receipt()['draft_mark'], False)
        self.assertNotIn('Draft mark', said)
        take, said = self.build(False)
        self.assertIs(take['draft_mark'], False)
        self.assertNotIn('Draft mark', said)
        self.assertEqual([k for k in take if k not in ('draft_mark', 'picture')],
                         ['take', 'when', 'scene_md5', 'wall_s', 'frames', 'workers', 'gl', 'gl_renderer', 'film', 'colour', 'gates'])

    def test_a_picture_from_before_the_record_and_an_older_takes_tool(self):
        (self.root / 'out/takes.jsonl').write_text(json.dumps({'take': 1, 'when': '2026-01-01T09:00:00', 'scene_md5': '0', 'wall_s': 60.0, 'frames': 120,
                                                              'workers': 3, 'gl': None, 'gl_renderer': None, 'film': 'out/film.mp4', 'gates': None}) + '\n', encoding='utf-8')
        take, said = self.build(False, labels={'draft': True})
        self.assertEqual(take['take'], 2)
        self.assertNotIn('draft_mark', take)
        self.assertIn('no receipt and no take vouch', said)
        (self.root / 'tools/takes.py').write_text(self.OLD_TAKES, encoding='utf-8')
        sys.modules.pop('takes', None)
        take, said = self.build(True, labels={'draft': True})
        self.assertNotIn('draft_mark', take)
        self.assertNotIn('picture', take)
        self.assertIsNone(self.receipt())                   # an older tools/takes.py keeps no receipt, and the build goes on without one


class CanaryAndCaptionInkTests(unittest.TestCase):
    """Two results the build reads before the render: the exit code of the determinism canary, and the caption luma
    file, which is probed again when a phase that draws burned-in captions has no entry in it. No browser: a one-line
    script stands in for the canary, and two functions for the caption export and the lane probe."""
    SEAM = 'REFUSING: the determinism canary found a seam (out/canary/); render with --skip-canary only if you accept it'
    CRASH = ('REFUSING: the determinism canary could not run: a probe crashed twice (see the lines above). '
             'No seam was found; start the build again.')
    AGAIN = 'caption ink: out/caption_luma.json has no entry for the %s: the lane is probed again before the render'
    PROBED = ['export with luma', 'probe', 'export with luma']

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for folder in ('vo', 'gates', 'out', 'scenes/lib'):
            (self.root / folder).mkdir(parents=True)
        (self.root / 'vo/film_phases.json').write_text(json.dumps({'total': 20.0}))
        shutil.copy2(FILM / 'build_film.py', self.root / 'build_film.py')
        for present in ('gates/overlay_gate.py', 'scenes/lib/captions.js', 'scenes/captions.json'):
            (self.root / present).write_text('')            # the build only looks whether they are there: export() and probe() do their work
        self.luma_file, self.record = self.root / 'out/caption_luma.json', self.root / 'out/caption_probe_film.json'
        # the captions of the film: (phase, fate, in, out). The lane shows every phase that is not dropped, except those in self.hidden
        self.groups = [('hook', 'rail', 0.1, 2.1), ('hook', 'rail', 2.2, 4.0), ('today', 'rail', 5.0, 7.0), ('title', 'drop', 8.0, 10.0),
                       ('answer', 'embed', 11.0, 13.0), ('close', 'rail', 14.0, 15.0)]
        self.hidden, self.config_burn, self.probe_exit, self.calls = set(), True, 0, []

    def builder(self, *args, **config):
        captions = dict({'config': 'scenes/captions.json', 'luma': 'out/caption_luma.json'}, **config.pop('captions', {}))
        (self.root / 'film.json').write_text(json.dumps(dict({'name': 'film', 'captions': captions}, **config)), encoding='utf-8')
        builder = load('fixture_builder', self.root / 'build_film.py')
        builder.ARGS = list(args)
        return builder

    def export(self, command, **kw):
        """Stands in for `node scenes/lib/captions.js`: writes out/caption_groups.json and notes whether the luma file was fed in."""
        self.calls.append('export with luma' if '--luma' in command else 'export')
        groups = [{'id': 'cg-%d' % i, 'phase': phase, 'fate': fate, 'in': t0, 'out': t1} for i, (phase, fate, t0, t1) in enumerate(self.groups)]
        (self.root / 'out/caption_groups.json').write_text(json.dumps({'burn': self.config_burn, 'end': 21.2, 'creditKeepOut': 4.0, 'groups': groups}), encoding='utf-8')

    def probe(self, command, **kw):
        """Stands in for `python gates/overlay_gate.py --probe`: like the gate, it writes out/caption_luma.json with one entry
        for every phase with a caption on screen, and no file when no caption is on screen. A run that fails writes nothing."""
        self.calls.append('probe')
        assert command[1].endswith('overlay_gate.py') and command[2:] == ['--probe', 'scenes/film.html'], command
        doc = json.loads((self.root / 'out/caption_groups.json').read_text(encoding='utf-8'))
        seen = {g['phase']: {'mean': 200.0, 'p95': 220.0} for g in doc['groups'] if g['fate'] != 'drop' and g['phase'] not in self.hidden}
        if seen and doc['burn'] and not self.probe_exit:
            self.luma_file.write_text(json.dumps(seen, indent=1), encoding='utf-8')
        return SimpleNamespace(returncode=self.probe_exit)

    def luma(self, *phases):
        self.luma_file.write_text(json.dumps({phase: {'mean': 61.4, 'p95': 62.4} for phase in phases}, indent=1), encoding='utf-8')

    def entries(self):
        return sorted(json.loads(self.luma_file.read_text(encoding='utf-8')))

    def plan(self, *args, **config):
        """The plan step of one build -> (the commands it ran, the lines it printed about the caption ink)."""
        builder, self.calls, out = self.builder(*args, **config), [], io.StringIO()
        with patch.object(builder, 'run', side_effect=self.export), patch.object(builder.subprocess, 'run', side_effect=self.probe):
            with contextlib.redirect_stdout(out):
                builder.plan()
        return self.calls, [line.strip() for line in out.getvalue().splitlines() if 'caption ink' in line]

    def preflight(self, code, *args, **config):
        """The preflight of a build whose canary ends with `code` -> the message the build stops with, or None."""
        (self.root / 'gates/canary.py').write_text('import sys; sys.exit(%d)' % code)
        builder = self.builder(*args, **config)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                builder.preflight()
        except SystemExit as stop:
            return str(stop)
        return None

    def test_a_canary_that_could_not_run_is_not_reported_as_a_seam(self):
        self.assertIsNone(self.preflight(0))
        self.assertEqual(self.preflight(3), self.CRASH)
        for code in (1, 2, 4, 5, 255):                      # every other code is read as it always was: an older canary never ends with 3
            self.assertEqual(self.preflight(code), self.SEAM, code)
        for args, config in ((('--skip-canary',), {}), ((), {'canary': False})):
            self.assertIsNone(self.preflight(3, *args, **config), (args, config))

    def test_the_canary_of_the_plugin_ends_with_that_code_when_its_probe_crashes_twice(self):
        # gates/canary.py as it is shipped, with a probe that fails at every call in place of the browser: the build reads
        # what it ends with as a crash. The canary prints its own two lines about the crash on the way
        canary = ['import importlib.util, sys',
                  'spec = importlib.util.spec_from_file_location("shipped_canary", %r)' % (FILM / 'gates/canary.py').as_posix(),
                  'canary = importlib.util.module_from_spec(spec)',
                  'spec.loader.exec_module(canary)',
                  'def gone(*args, **kw):',
                  '    raise RuntimeError("probe failed (4): Protocol error (Runtime.callFunctionOn): Target closed")',
                  'canary.probe = gone',
                  'sys.exit(canary.main(sys.argv[1:]))']
        (self.root / 'gates/canary.py').write_text(chr(10).join(canary))
        builder = self.builder()
        with self.assertRaises(SystemExit) as stop:
            with contextlib.redirect_stdout(io.StringIO()):
                builder.preflight()
        self.assertEqual(str(stop.exception), self.CRASH)

    def test_a_luma_file_that_covers_every_drawn_phase_is_left_alone(self):
        self.luma('hook', 'today', 'answer', 'close')       # 'title' is dropped: it draws no caption and needs no entry
        before = (self.luma_file.read_bytes(), self.luma_file.stat().st_mtime_ns)
        for _ in range(2):
            self.assertEqual(self.plan(), (['export with luma'], []))
        self.assertEqual((self.luma_file.read_bytes(), self.luma_file.stat().st_mtime_ns), before)
        self.assertFalse(self.record.exists())

    def test_a_phase_without_an_entry_is_probed_again_and_named(self):
        self.luma('hook', 'answer', 'close')                # 'today' was added after the last probe
        self.assertEqual(self.plan(), (self.PROBED, [self.AGAIN % 'phase today']))
        self.assertEqual(self.entries(), ['answer', 'close', 'hook', 'today'])
        self.assertEqual(self.plan(), (['export with luma'], []))       # the next build finds an entry for every phase
        self.luma('answer')                                 # several phases are named in the order of the film
        self.assertEqual(self.plan(), (self.PROBED, [self.AGAIN % 'phases hook, today, close']))
        self.assertFalse(self.record.exists())

    def test_what_draws_no_burned_in_caption_is_not_probed_for(self):
        self.luma('hook')                                   # three phases that are not dropped have no entry
        before = self.luma_file.read_bytes()
        for args, config in (((), {'captions': {'burn': False}}), (('--skip-render',), {})):
            self.assertEqual(self.plan(*args, **config), (['export with luma'], []), (args, config))
        self.config_burn = False                            # the caption config itself switches the lane off
        self.assertEqual(self.plan(), (['export with luma'], []))
        self.config_burn = True
        self.groups = [(phase, fate if phase == 'hook' else 'drop', t0, t1) for phase, fate, t0, t1 in self.groups]
        self.assertEqual(self.plan(), (['export with luma'], []))       # every phase without an entry is dropped now
        self.assertEqual(self.luma_file.read_bytes(), before)

    def test_a_missing_luma_file_is_probed_as_before(self):
        self.assertEqual(self.plan(), (['export', 'probe', 'export with luma'], []))
        self.assertEqual(self.entries(), ['answer', 'close', 'hook', 'today'])
        self.assertEqual(self.plan(), (['export with luma'], []))
        self.luma_file.unlink()
        self.hidden = {'hook', 'today', 'answer', 'close'}  # a scene that never shows the lane gives no file, and is asked at every build
        for _ in range(2):
            self.assertEqual(self.plan(), (['export', 'probe'], []))
        self.assertFalse(self.luma_file.exists() or self.record.exists())

    def test_a_luma_file_kept_elsewhere_is_read_as_it_is(self):
        # the probe writes out/caption_luma.json and no other file, so it cannot add an entry to a file the author keeps elsewhere
        elsewhere = {'captions': {'luma': 'scenes/luma.json'}}
        own = self.root / 'scenes/luma.json'
        own.write_text(json.dumps({'hook': {'mean': 61.4, 'p95': 62.4}}), encoding='utf-8')     # three phases that draw captions have no entry
        before = own.read_bytes()
        for _ in range(2):
            self.assertEqual(self.plan(**elsewhere), (['export with luma'], []))
        self.assertEqual(own.read_bytes(), before)
        self.assertFalse(self.luma_file.exists() or self.record.exists())
        own.unlink()                                        # as before 5.3: a named file that is not there is asked for at every build
        for _ in range(2):
            self.assertEqual(self.plan(**elsewhere), (['export', 'probe'], []))
        self.assertFalse(own.exists() or self.record.exists())
        for spelling in ('./out/caption_luma.json', 'out//caption_luma.json', str(self.luma_file)):
            self.luma('hook', 'answer', 'close')            # the probe's own file, however film.json spells it: 'today' has no entry
            self.assertEqual(self.plan(captions={'luma': spelling})[0], self.PROBED, spelling)
            self.assertEqual(self.entries(), ['answer', 'close', 'hook', 'today'], spelling)

    def test_a_phase_the_probe_cannot_measure_is_asked_for_once(self):
        self.hidden = {'close'}                             # the lane shows no caption of 'close': it lies in the credit window, say
        calls, lines = self.plan()                          # the first build of a film: no luma file yet
        self.assertEqual(calls, ['export', 'probe', 'export with luma'])
        self.assertEqual(len(lines), 1)
        self.assertIn('no entry for close after the probe', lines[0])
        self.assertEqual(json.loads(self.record.read_text(encoding='utf-8'))['no_lane'], {'close': [14.5]})
        for _ in range(2):                                  # the same captions at the same times: the probe is not asked again
            self.assertEqual(self.plan(), (['export with luma'], []))
        self.luma('hook', 'today', 'answer')                # a QA run writes the file again, still without the phase
        self.assertEqual(self.plan(), (['export with luma'], []))
        self.groups[-1] = ('close', 'rail', 14.0, 16.0)     # its captions have moved: one more probe, then none
        calls, lines = self.plan()
        self.assertEqual((calls, len(lines)), (self.PROBED, 2))
        self.assertEqual(lines[0], self.AGAIN % 'phase close')
        self.assertEqual(json.loads(self.record.read_text(encoding='utf-8'))['no_lane'], {'close': [15.0]})
        self.assertEqual(self.plan(), (['export with luma'], []))
        self.record.unlink()                                # a film built before the record existed: asked once, then noted
        self.assertEqual(self.plan()[0], self.PROBED)
        self.assertEqual(self.plan(), (['export with luma'], []))
        self.hidden, self.groups[-1] = set(), ('close', 'rail', 13.5, 15.0)     # the phase comes on screen
        self.assertEqual(self.plan(), (self.PROBED, [self.AGAIN % 'phase close']))
        self.assertEqual(self.entries(), ['answer', 'close', 'hook', 'today'])
        self.assertFalse(self.record.exists())              # every phase has its entry: nothing is left to remember
        self.assertEqual(self.plan(), (['export with luma'], []))

    def test_a_probe_that_fails_is_asked_again_at_the_next_build(self):
        self.luma('hook', 'answer', 'close')
        self.probe_exit = 1                                 # the probe stops before it has measured anything
        for _ in range(2):
            self.assertEqual(self.plan(), (self.PROBED, [self.AGAIN % 'phase today']))
            self.assertEqual(self.entries(), ['answer', 'close', 'hook'])
            self.assertFalse(self.record.exists())
        self.probe_exit = 0
        self.assertEqual(self.plan(), (self.PROBED, [self.AGAIN % 'phase today']))
        self.assertEqual(self.plan(), (['export with luma'], []))

    def test_a_phase_name_the_output_cannot_write_does_not_stop_the_build(self):
        name = ''.join(map(chr, (0x30AF, 0x30ED, 0x30FC, 0x30BA)))       # four katakana letters, which code page 1252 does not have
        self.groups.append((name, 'rail', 16.0, 17.0))
        self.luma('hook', 'today', 'answer', 'close')
        builder, raw = self.builder(), io.BytesIO()
        piped = io.TextIOWrapper(raw, encoding='cp1252')    # what the build writes to when its output is a pipe on a Western console
        with patch.object(builder, 'run', side_effect=self.export), patch.object(builder.subprocess, 'run', side_effect=self.probe):
            with contextlib.redirect_stdout(piped):
                builder.plan()
        piped.flush()
        lines = [line.strip() for line in raw.getvalue().decode('cp1252').splitlines() if 'caption ink' in line]
        self.assertEqual(lines, [self.AGAIN % ('phase ' + ''.join('%su%04x' % (chr(92), ord(letter)) for letter in name))])
        self.assertEqual(self.calls, self.PROBED)
        self.assertEqual(self.entries(), sorted(['answer', 'close', 'hook', 'today', name]))

    def test_the_narration_check_reads_the_status_as_the_build_does(self):
        builder, lint = self.builder(), load('fixture_narration_lint', FILM.parent / 'narration_lint.py')
        self.assertEqual(lint._JS_TRIM, builder.JS_TRIM)
        row = {'scene': 'film', 'phase': 'p1', 'voice': 'narrator', 'text': 'The crew drives out to the station.', 'caption': None,
               'draft': True, 'silent': None, 'kind': 'scene'}
        # chr(0xFEFF) is a byte order mark, which JavaScript's trim() removes; chr(0x85) and chr(0x1F) are characters that
        # Python's strip() removes and JavaScript's trim() leaves
        for status in ('approved', 'Approved', '  APPROVED ', chr(0xFEFF) + 'approved', 'approved' + chr(0x85), chr(0x1F) + 'approved', 'draft', 'final', '', None):
            found = lint.lint([row], {'status': status})
            level = [finding['level'] for finding in found['fails'] + found['warns'] if finding['rule'] == 'draft']
            self.assertEqual(level, ['fail' if builder.film_status({'status': status}) == 'approved' else 'warn'], repr(status))


class CreditLastFrameTests(unittest.TestCase):
    """The credit stays on a stamped film to its last frame. Measured at 30 frames a second on 24 lengths in a row (88 to
    111 frames) with the looped credit picture cut to the film's own length: the 12 lengths whose frame count leaves 0, 4
    or 5 when divided by 6 came out with a bare last frame and the other 12 kept the credit; LOST and KEPT are one of each."""
    CREDIT = FILM.parent / 'credit.py'                      # the stamp this class holds
    SIZE = (640, 360)
    LOST, KEPT = 95, 92                                     # frames: 3.17 s and 3.07 s
    # The measure: the mean difference of the stored luma inside the credit's box between a frame of the stamped film and
    # the same frame of its source. On these flat clips it was 17.2 to 17.5 levels on a frame with the credit (16.3 to
    # 16.4 at 1920x1080; 10.0 with a light font and 24.8 with a bold one in place of the regular font) and 0.00 on a
    # frame without it. A frame above CLEAR carries the credit; one below QUIET has none.
    CLEAR, QUIET = 5.0, 2.0

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.credit = load('fixture_credit', self.CREDIT)

    def luma(self, film, box):
        """Every frame of a film, cut to the box: the luma as the file stores it, one row of numbers a frame."""
        x, y, w, h = box
        raw = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(film), '-vf', f'extractplanes=y,crop={w}:{h}:{x}:{y}',
                              '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], check=True, capture_output=True).stdout
        return np.frombuffer(raw, np.uint8).reshape(-1, w * h).astype(np.int16)

    def assert_credit_to_the_last_frame(self, frames):
        width, height = self.SIZE
        source, film = self.root / 'source.mp4', self.root / 'film.mp4'
        # a flat dark film with the colour tags of a finished one, so that the stamp changes nothing outside the credit
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'color=c=0x16181c:s={width}x{height}:r=30', '-frames:v', str(frames),
                        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
                        '-color_range', 'tv', str(source)], check=True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.credit.stamp(str(source), str(film))
        box = self.credit.box(width, height)
        before, after = self.luma(source, box), self.luma(film, box)
        self.assertEqual((len(before), len(after)), (frames, frames), 'the stamp keeps every frame of the film and adds none')
        change = np.abs(after - before).mean(axis=1).tolist()       # a number a frame: how far its box is from the source's
        self.assertLess(change[0], self.QUIET, 'the first frame is changed inside the box of the credit')
        self.assertGreater(change[frames - 1 - 15], self.CLEAR, 'no credit on the frame half a second before the end')
        self.assertGreater(change[frames - 1], self.CLEAR, f'no credit on the last frame (frame {frames - 1} of {frames})')

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg tools not installed')
    def test_a_length_whose_last_frame_came_out_bare(self):
        self.assert_credit_to_the_last_frame(self.LOST)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg tools not installed')
    def test_a_length_whose_last_frame_kept_the_credit(self):
        self.assert_credit_to_the_last_frame(self.KEPT)


if __name__ == '__main__':
    if '--require-ffmpeg' in sys.argv:
        sys.argv.remove('--require-ffmpeg')
        if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
            raise SystemExit('FFmpeg and ffprobe are required; refusing to skip the live mux test.')
    unittest.main()
