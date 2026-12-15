"""README animations (tools/make_readme_anims.py): they are valid, safe for GitHub, deterministic, up to date, and
show what the frozen detector actually does on testcases/."""
import os
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.join(ROOT, 'eval'))
import make_readme_anims as m  # noqa: E402
from detector import core  # noqa: E402

NAMES = ('ring_forming.svg', 'pipeline.svg', 'scores.svg')


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = m.build()
        cls.rows, cls.res, cls.labels, cls.fams = m.load()

    def test_committed_files_are_up_to_date_and_build_is_deterministic(self):
        self.assertEqual(sorted(self.files), sorted(NAMES))
        again = m.build()
        for name in NAMES:
            self.assertEqual(self.files[name], again[name], name)
            with open(os.path.join(m.OUT_DIR, name), encoding='utf-8') as f:
                self.assertEqual(f.read(), self.files[name], '%s is stale: run tools/make_readme_anims.py' % name)

    def test_svgs_are_valid_small_and_safe_for_github(self):
        for name, text in self.files.items():
            root = ET.fromstring(text)
            self.assertEqual(root.tag, '{http://www.w3.org/2000/svg}svg', name)
            self.assertIsNotNone(root.find('{http://www.w3.org/2000/svg}title'), name)
            self.assertIsNotNone(root.find('{http://www.w3.org/2000/svg}desc'), name)
            self.assertNotIn('<script', text, name)
            self.assertNotRegex(text, r'href|@import|url\(', name)
            self.assertEqual(re.findall(r'https?://[^"\s]+', text), ['http://www.w3.org/2000/svg'], name)
            self.assertLess(len(text.encode('utf-8')), 60 * 1024, name)
            self.assertIn('prefers-reduced-motion', text, name)
            self.assertIsNone(re.search(r'\b(nan|inf)\b', text), name)          # no broken numbers

    def test_hero_ring_is_a_real_flagged_ring_matching_one_labelled_ring(self):
        g, norm, person, ts, label = m.pick_hero(self.rows, self.res, self.labels)
        svg = self.files['ring_forming.svg']
        ids = {self.rows[i]['application_id'] for i in g['idx']}
        self.assertEqual({a for a, (s, r, _) in zip((x['application_id'] for x in self.rows), self.res) if r == g['id']},
                         ids)                                                   # it is the detector's ring
        self.assertEqual({a for a, l in self.labels.items() if l == label}, ids)    # and exactly one labelled ring
        self.assertIn('ring %s · risk %d%%' % (g['id'], round(100 * g['score'])), svg)
        for i in g['idx']:
            self.assertIn('>%s<' % self.rows[i]['name'][:17], svg)
        for why in g['reasons'][:3]:
            self.assertIn(why[0].upper() + why[1:], svg)
        # every drawn identifier really is shared by 2+ applications of the ring
        for k, _, _ in m.ring_view.KINDS:
            shared = m.ring_view.shared_values(g['idx'], norm, m.ring_view.KINDS)[k]
            self.assertEqual(svg.count('>%s ' % {'Bank account': 'Account'}.get(m.KIND_LABEL[k], m.KIND_LABEL[k])),
                             len(shared), k)

    def test_hero_rule_reports_when_no_ring_qualifies(self):
        with self.assertRaises(ValueError):
            m.pick_hero(self.rows, self.res, {})

    def test_pipeline_counts_match_the_detector(self):
        c = m.pipeline_counts(self.rows, self.res)
        self.assertEqual(c['apps'], 5000)
        self.assertEqual(c['rings'], len({r for _, r, _ in self.res if r}))
        self.assertEqual(c['rules'], len(core.SCORE_RULES) - 1)
        self.assertEqual(c['rules_up'] + c['rules_down'], c['rules'])
        self.assertLess(c['people'], c['apps'])
        self.assertLessEqual(len({r for _, r, _ in self.res if r.startswith('G')}), c['groups'])  # G rings are groups
        svg = self.files['pipeline.svg']
        for v in ('{:,}'.format(c['people']), '{:,}'.format(c['groups']), '%d rules' % c['rules'], '>%d<' % c['rings']):
            self.assertIn(v, svg)

    def test_scores_match_an_independent_run_of_eval_evaluate(self):
        from evaluate import evaluate
        ev = m.evaluation(self.rows, self.res, self.labels, self.fams)
        ours, _, _ = evaluate(os.path.join(ROOT, 'testcases'), quiet=True)                 # runs run.py as a process
        base, _, _ = evaluate(os.path.join(ROOT, 'testcases'), quiet=True,
                              entry=os.path.join(ROOT, 'tools', 'baseline_run.py'))
        self.assertAlmostEqual(ev['ours'][0], ours, places=6)
        self.assertAlmostEqual(ev['baseline'][0], base, places=6)
        svg = self.files['scores.svg']
        self.assertIn('>%.1f<' % ours, svg)
        self.assertIn('>%.1f<' % base, svg)
        self.assertIn('not an official hackathon result', svg)
        self.assertEqual(len(ev['families']), 8)
        for fam, _, _, rec, rr in ev['families']:
            self.assertIn('>%s<' % fam, svg)
        self.assertEqual(svg.count('>held out<'), len(m.HELD_OUT))


class TimelineTest(unittest.TestCase):
    def test_keyframes_hide_then_show_and_loop(self):
        tl = m.Timeline(10.0)
        attrs = tl.fade(2.0, 0.5)
        self.assertEqual(attrs, 'class="a" style="animation:k0 10.00s linear infinite"')
        self.assertEqual(tl.rules[0], '@keyframes k0{0%{opacity:0}20.00%{opacity:0}25.00%{opacity:1}'
                                      '94.00%{opacity:1}100%{opacity:0}}')

    def test_play_once_ends_visible_and_times_are_clamped(self):
        tl = m.Timeline(4.0, loop=False)
        self.assertIn('1 both', tl.grow(3.8, 1.0))
        self.assertIn('100.00%{transform:scaleX(1)}', tl.rules[0])
        self.assertEqual(m.pct(-1, 4), '0.00%')
        self.assertEqual(m.pct(9, 4), '100.00%')


class ReadmeTest(unittest.TestCase):
    def test_readme_shows_each_animation_with_alt_text(self):
        with open(os.path.join(ROOT, 'README.md'), encoding='utf-8') as f:
            text = f.read()
        for name in NAMES:
            tag = re.search(r'<img src="docs/anim/%s"[^>]*>' % re.escape(name), text)
            self.assertIsNotNone(tag, name)
            self.assertRegex(tag.group(), r'alt="[^"]{40,}"')
            self.assertTrue(os.path.isfile(os.path.join(ROOT, 'docs', 'anim', name)))
        self.assertIn('not official hackathon results', text)

    def test_check_mode_passes_on_committed_files(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'make_readme_anims.py'), '--check'],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_check_mode_fails_on_a_stale_file(self):
        import shutil
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for name in NAMES:
                shutil.copy(os.path.join(m.OUT_DIR, name), d)
            with open(os.path.join(d, 'pipeline.svg'), 'a', encoding='utf-8') as f:
                f.write('<!-- edited by hand -->')
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'make_readme_anims.py'), '--check',
                                '--out', d], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn('out of date: pipeline.svg', r.stdout)


if __name__ == '__main__':
    unittest.main()
