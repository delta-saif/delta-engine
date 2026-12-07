"""delta new epXX "topic": a new episode folder with a config made from the channel profile. Then "delta run epXX" starts at checkpoint 1 (idea)."""
import json, os
from common import EPISODES
import channel

VOICE_KEYS = ['model', 'voice', 'language', 'style', 'chunks', 'max_chunks', 'chunk_words', 'gap_s', 'align_model', 'local_voice', 'local_speed']


def template(ch=None):
    """Episode config defaults, all from the channel profile."""
    P = channel.load(ch); V = P.get('voice', {}); I = P.get('images', {}); L = P.get('library', {})
    return {
        'script': 'script.txt', 'vo': 'vo/vo_full.wav', 'words': 'vo/words.json', 'starts': 'vo/starts.json', 'tail': 4.0,
        'script_words': P.get('script', {}).get('words', 2400),
        'voice': {k: V[k] for k in VOICE_KEYS if k in V},
        'tts_backend': P.get('tts_backend', 'local'),
        'voice_candidates': V.get('candidates', []),
        'local_voice_candidates': V.get('local_candidates', []),
        'media_dirs': L.get('media_dirs', []),
        'sfx_dirs': L.get('sfx_dirs', ['lib:sfx']), 'grid_json': L.get('grid_json', 'images/ui/grid.json'), 'grid_zoom': L.get('grid_zoom', 2.6),
        'capcut': dict(P.get('capcut', {})),
        'images': {k: I[k] for k in ('backend', 'flow_mode', 'flow_agent', 'flow_model', 'part_items', 'part_refs') if k in I},
        'captions': dict(P.get('captions', {})),
    }


def flow_project(ep_id, ch=None):
    return f'{channel.get("images.flow_project_prefix", "Delta", ch)} {ep_id.upper()}'


def new(ep_id, topic, log=print, ch=None, idea=None):
    d = os.path.join(EPISODES, ep_id)
    if os.path.exists(os.path.join(d, 'config.json')):
        raise SystemExit(f'{ep_id} already exists: {d} (nothing changed)')
    os.makedirs(d, exist_ok=True)
    cfg = {'id': ep_id, 'topic': topic, 'title': topic}
    cfg.update(json.loads(json.dumps(template(ch))))
    cfg['channel'] = channel.active_id(ch)
    cfg['images']['flow_project'] = flow_project(ep_id, ch)
    if idea:  # made from a radar outlier: the idea checkpoint is already decided
        cfg['idea'] = idea
    json.dump(cfg, open(os.path.join(d, 'config.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    if idea:
        import time
        json.dump({'idea': {'choice': 0, 'value': idea, 'label': idea, 'source': 'radar', 'at': time.strftime('%Y-%m-%d %H:%M')}},
                  open(os.path.join(d, 'decisions.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    log(f'new episode {ep_id}: {d}\nNext: delta run {ep_id}   (stops at each checkpoint; set capcut.target in config.json before install)')
