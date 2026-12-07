"""Offline tests in a temporary workspace: python -m unittest discover tests"""
import contextlib, io, json, os, re, shutil, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix='delta_test_'); os.environ['DELTA_HOME'] = TMP
os.environ.pop('FREESOUND_API_KEY', None); os.environ.pop('DELTA_UNATTENDED', None)
sys.path[:0] = [os.path.join(ROOT, 'engine'), os.path.join(ROOT, 'studio'), os.path.join(ROOT, 'scripts')]
import home  # noqa: E402
home.init(log=lambda m: None)
os.makedirs(os.path.join(TMP, '.studio'), exist_ok=True)
with open(os.path.join(TMP, '.studio', 'app.json'), 'w') as _f: json.dump({'notify': False}, _f)
from PIL import Image  # noqa: E402
import cast_pick, checkpoints, flow, images, new, run, sounds, status, text, write  # noqa: E402
from common import Episode  # noqa: E402

SCRIPT = 'Two giants live in the dark.\nNumber one. The Giant Squid.\nIt has eyes like plates.\nNumber two. The Giant Isopod.\nIt looks like a huge woodlouse.\nThe squid and the isopod both love the cold.\n'
CAST = [{'id': 'CR_SQUID', 'name': 'The Giant Squid', 'kind': 'creature', 'form': 'creature', 'description': 'Red squid.'}, {'id': 'PR_MASK', 'name': 'Old Mask', 'kind': 'prop', 'form': 'object', 'description': 'White mask.'}]


def tearDownModule(): shutil.rmtree(TMP, ignore_errors=True)


def quiet(fn, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()) as o: fn(*a, **k)
    return o.getvalue()


def put(ep, stage, *data):
    fs = []
    for k, d in enumerate(data):
        fs.append(os.path.join(TMP, f'{stage}{k}')); open(fs[-1], 'w', encoding='utf-8').write(d if isinstance(d, str) else json.dumps(d))
    return quiet(write.put, ep, stage, fs)


def shots(n=6):
    k = {1: 'grid', 3: 'grid'}
    return {'scenes': [dict(id=f'S{i}_a', line=i, kind=k.get(i, 'scene'), grid={1: 1, 3: 2}.get(i, 0), prompt='' if i in k else 'The Giant Squid holds the Old Mask.', refs=[] if i in k else ['CR_SQUID', 'PR_MASK'], cam='hold') for i in range(n)]}


class TextWork(unittest.TestCase):
    def test_claude_writes_everything(self):
        quiet(new.new, 'ep01', 'sea giants'); p = os.path.join(TMP, 'episodes', 'ep01', 'config.json')
        c = json.load(open(p)); c['script_words'] = 40; json.dump(c, open(p, 'w'))
        self.assertEqual(c['tts_backend'], 'local')
        with mock.patch('subprocess.run', side_effect=AssertionError('a program was started')): self.assertFalse(quiet(run.run, 'ep01') and status.episode_status('ep01')['pending'])
        self.assertEqual(write.next_text(Episode('ep01')), 'idea'); self.assertIn('JSON SCHEMA', quiet(write.brief, 'ep01'))
        put('ep01', 'idea', {'ideas': [{'idea': 'Every Sea Giant', 'why': 'big'}]}); quiet(checkpoints.pick, 'ep01', 'idea', ['1'])
        with self.assertRaises(SystemExit): put('ep01', 'title', {'titles': ['x' * 70]})
        put('ep01', 'title', {'titles': ['Every Sea Giant Explained']}); quiet(checkpoints.pick, 'ep01', 'title', ['1'])
        for bad in ('# Heading\n' + SCRIPT, 'too short'):
            with self.assertRaises(SystemExit): put('ep01', 'script', bad)
        put('ep01', 'script', SCRIPT); quiet(checkpoints.pick, 'ep01', 'script', ['1'])
        put('ep01', 'cast', {'cast': CAST})
        with self.assertRaises(SystemExit): put('ep01', 'scenes', shots(5))  # the last line has no shot
        put('ep01', 'scenes', shots()); ep = Episode('ep01')
        self.assertEqual(ep.get('chapter_names'), {'1': 'The Giant Squid', '2': 'The Giant Isopod'}); self.assertEqual(len(ep.json('scenes.json')), 6)


class Characters(unittest.TestCase):
    def setUp(self):
        self.id = 'cast_' + self._testMethodName; quiet(new.new, self.id, 'x'); ep = self.ep = Episode(self.id); d = cast_pick.cand_dir(ep); os.makedirs(d)
        json.dump(CAST, open(os.path.join(ep.dir, 'cast.json'), 'w')); json.dump([{'id': 'S0', 'kind': 'scene', 'prompt': 'x', 'refs': ['CR_SQUID', 'PR_MASK'], 'line': 0}], open(os.path.join(ep.dir, 'scenes.json'), 'w'))
        self.js = [cast_pick._job(ep, c, v, 'x') for c in CAST for v in (1, 2)]; st = images.load_state(ep)
        for k, j in enumerate(self.js): Image.new('RGB', (300, 300), (k * 40, 0, 0)).save(j['out'] + '.png'); st['titles'][j['id']] = j['id']
        images.save_state(ep, st); cast_pick.record(ep, st, self.js)

    def approved(self, r): return os.path.exists(os.path.join(self.ep.dir, 'refs', 'approved', r + '.png'))

    def test_matching_pictures_pass(self):
        self.assertTrue(cast_pick.check(self.id, log=lambda m: None))

    def test_swapped_pictures_fail(self):
        a, b = self.js[0]['out'] + '.png', self.js[2]['out'] + '.png'; os.rename(a, a + 'x'); os.rename(b, a); os.rename(a + 'x', b)
        self.assertFalse(cast_pick.check(self.id, log=lambda m: None)); quiet(cast_pick.pick, self.id, ['CR_SQUID=1'], anyway=True); self.assertFalse(self.approved('CR_SQUID'))

    def test_renamed_character_fails(self):
        c = json.loads(json.dumps(CAST)); c[0]['name'] = 'The Shark'; json.dump(c, open(os.path.join(self.ep.dir, 'cast.json'), 'w')); self.assertFalse(cast_pick.check(self.id, log=lambda m: None))

    def test_bad_picture_needs_a_second_yes(self):
        cast_pick.check(self.id, ['PR_MASK_v1=bad:"a person"'], log=lambda m: None); quiet(cast_pick.pick, self.id, ['PR_MASK=1']); self.assertFalse(self.approved('PR_MASK'))
        quiet(cast_pick.pick, self.id, ['PR_MASK=1'], anyway=True); self.assertTrue(self.approved('PR_MASK'))

    def test_own_picture(self):
        p = os.path.join(TMP, 'own.png'); Image.new('RGB', (600, 600), 'white').save(p); quiet(cast_pick.upload, self.id, 'PR_MASK', p); self.assertTrue(self.approved('PR_MASK'))
        open(p, 'w').write('no picture')
        with self.assertRaises(SystemExit): quiet(cast_pick.upload, self.id, 'PR_MASK', p)

    def test_an_object_is_drawn_alone(self):
        self.assertIn('Nobody wears it', self.js[2]['prompt']); self.assertNotIn('Nobody wears it', self.js[0]['prompt'])

    def test_notes_make_new_versions(self):
        self.assertEqual([j['id'] for j in cast_pick._cand_jobs(self.ep, 3, ['PR_MASK'], 'cracked')], ['PR_MASK_v3', 'PR_MASK_v4', 'PR_MASK_v5'])


class Sounds(unittest.TestCase):
    def test_only_cc0(self):
        r = {'results': [{'id': 1, 'license': 'http://creativecommons.org/publicdomain/zero/1.0/'}, {'id': 2, 'license': 'https://creativecommons.org/licenses/by/4.0/'}, {'id': 3, 'license': None}]}
        with mock.patch.object(sounds, 'key', return_value='k'), mock.patch.object(sounds, '_get', return_value=r) as g:
            self.assertEqual([x['id'] for x in sounds.search('door')], [1]); self.assertIn('license:"Creative Commons 0"', g.call_args.kwargs['filter'])
        with self.assertRaises(SystemExit): sounds.fetch({'license': 'Attribution'}, 'x')

    def test_off_without_key(self):
        with mock.patch.object(sounds, 'key', return_value=''), self.assertRaises(SystemExit): sounds.search('door')

    def test_own_folder(self):
        d = os.path.join(TMP, 'mine', 'sub'); os.makedirs(d); open(os.path.join(d, 'door_creak.wav'), 'w').close(); sounds.set_folder(os.path.dirname(d), log=lambda m: None)
        self.assertEqual([x[0] for x in sounds.local('creak')], ['door_creak']); sounds.set_folder(os.path.dirname(d), False, log=lambda m: None); self.assertTrue(os.path.exists(os.path.join(d, 'door_creak.wav')))


class FlowLanguage(unittest.TestCase):
    def test_languages(self):
        self.assertEqual(flow.use_language('ar-MA'), 'ar'); self.assertIsNone(flow.use_language('fr')); self.assertEqual(flow.use_language('en-GB'), 'en')
        self.assertEqual(set(flow.LABELS['ar']), set(flow.LABELS['en'])); self.assertEqual(flow.in_english('https://x.y/a?hl=fr&b=1'), 'https://x.y/a?b=1&hl=en')


class Studio(unittest.TestCase):
    def test_media_stays_inside(self):
        import server
        from fastapi import HTTPException
        for p in ('.env', '../x.png', 'episodes/../.env', 'C:/Windows/win.ini', '/etc/passwd'):
            with self.assertRaises(HTTPException): server.media(p)
        self.assertNotIn('keys', server.settings())

    def test_new_episode_has_no_characters(self):
        import server
        quiet(new.new, 'empty', 'x'); self.assertEqual(server.checkpoint('empty', 'characters')['rows'], [])


class Repo(unittest.TestCase):
    def test_no_personal_data(self):
        import release
        self.assertEqual(release.scan(ROOT), []); fs = set(release.files(ROOT))
        for n in os.listdir(os.path.join(ROOT, 'skills')): self.assertIn(f'skills/{n}/SKILL.md', fs)
        self.assertNotIn('.env', fs)

    def test_plugin_files(self):
        json.load(open(os.path.join(ROOT, '.claude-plugin', 'plugin.json'))); s = os.path.join(ROOT, 'skills')
        self.assertEqual(set(os.listdir(s)), {'make-episode', 'pick-idea', 'write-script', 'voice', 'images', 'build', 'thumbnail', 'metadata', 'shorts', 'setup'})
        for n in os.listdir(s):
            t = open(os.path.join(s, n, 'SKILL.md'), encoding='utf-8').read(); self.assertTrue(re.match(rf'---\nname: {n}\ndescription: ".+"\n---\n', t), n)


if __name__ == '__main__': unittest.main()
