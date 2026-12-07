"""Delta engine: from a video idea to a CapCut project.   delta <command> <episode> [options]

START
  init    [FOLDER]           make the workspace (episodes, channel, library, .env). Default: ~/Delta      home: print where it is
  doctor  [--quick]          check every tool, model and key, and say how to fix what is missing
  login                      open Chrome on Google Flow to sign in once
  studio  [--browser]        Delta Studio: see everything, make your picks
EPISODE
  new     epXX "topic" [--idea "idea"]
  status  [epXX]             state of the 10 stages
  run     epXX [--until STAGE] [--stage STAGE] [--new-voice]   continue; stops when Claude must write or the user must pick
          epXX --unattended  claude -p writes the texts, still stops at every pick      --auto: also takes the first option
TEXT WORK (Claude writes it in the chat)
  brief   epXX [STAGE]       what to write now, with the channel rules. Stages: idea title script cast scenes meta
  put     epXX STAGE FILE... check the answer and save it
PICKS
  pick    epXX NAME N        idea, title, script, voice, thumbnail
  pick    epXX characters ID=N ... [--anyway]
CHARACTERS
  cast    epXX [--only IDS] [--notes "what to change"]   3 versions of each (--notes: 3 new ones)
  check   epXX [ID_v1=ok ID_v2=bad:"why"]   ids, names and files must match; write down what each picture shows
  upload  epXX ID FILE       the user's own picture becomes the approved ref
MAKE
  voice   epXX [--local] [--only N] [--partial]      align epXX      sample gemini|local VOICE
  images  epXX [--only IDS] [--limit N]
  sounds  epXX | --search "door creak"               library [add|remove FOLDER]
  build   epXX               CapCut draft in episodes/epXX/build     preview epXX t1 t2 ...   stills of it
  install epXX               copy the draft into the CapCut project (CapCut closed; the old draft is backed up)
  thumb   epXX               meta epXX
RESEARCH
  radar   [--shots N]        videos that did 3x better than their channel      shots VIDEO|LINK [--out DIR]
TEST TOOLS
  stub epXX     vocheck file.wav     compare A.json B.json
"""
import os, sys
os.environ.setdefault('HYPERFRAMES_NO_TELEMETRY', '1')  # usage reports off for everything the engine starts
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass


def main(argv):
    if len(argv) < 2 or argv[1] in ('-h', '--help', 'help'):
        print(__doc__); return
    cmd, args = argv[1], argv[2:]
    if '--unattended' in args or '--auto' in args: os.environ['DELTA_UNATTENDED'] = '1'
    args = [a for a in args if a != '--unattended']
    import home
    if cmd not in ('init', 'home', 'doctor') and not home.ready(): print(f'no workspace yet ({home.HOME}): run "delta init" first'); sys.exit(1)
    if cmd == 'build':
        from build import build; build(args[0])
    elif cmd == 'install':
        from install import install; install(args[0], args[1] if len(args) > 1 else None, force='--force' in args)
    elif cmd == 'voice':
        if '--partial' in args or '--merge' in args:
            from voice import merge; merge(args[0], partial='--partial' in args)
        else:
            from voice import voice; voice(args[0], only=int(args[args.index('--only') + 1]) if '--only' in args else None, local='--local' in args)
    elif cmd == 'align':
        from align import align; align(args[0])
    elif cmd == 'scenes':
        from scenes import scenes; scenes(args[0], force='--force' in args)
    elif cmd in ('refs', 'images'):
        from images import run
        only = args[args.index('--only') + 1].split(',') if '--only' in args else None
        limit = int(args[args.index('--limit') + 1]) if '--limit' in args else None
        run(args[0], cmd, only=only, limit=limit)
    elif cmd == 'cast':
        from cast_pick import candidates
        candidates(args[0], versions=int(args[args.index('--versions') + 1]) if '--versions' in args else 3,
                   only=args[args.index('--only') + 1].split(',') if '--only' in args else None, reuse_only='--reuse-only' in args,
                   notes=args[args.index('--notes') + 1] if '--notes' in args else '')
    elif cmd == 'check':
        from cast_pick import check; sys.exit(0 if check(args[0], args[1:]) else 1)
    elif cmd == 'upload':
        from cast_pick import upload; upload(args[0], args[1], args[2])
    elif cmd == 'pick':
        from checkpoints import pick; pick(args[0], args[1], args[2:])
    elif cmd == 'run':
        from run import run
        ok = run(args[0], auto='--auto' in args, until=args[args.index('--until') + 1] if '--until' in args else None, new_voice='--new-voice' in args,
                 only=args[args.index('--stage') + 1] if '--stage' in args else None)
        sys.exit(0 if ok else 2)
    elif cmd == 'new':
        idea = args[args.index('--idea') + 1] if '--idea' in args else None
        rest = [a for i, a in enumerate(args[1:], 1) if a != '--idea' and (i == 0 or args[i - 1] != '--idea')]
        from new import new; new(args[0], ' '.join(rest), idea=idea)
    elif cmd == 'doctor':
        from doctor import doctor; sys.exit(0 if doctor(quick='--quick' in args, out=args[args.index('--json') + 1] if '--json' in args else None) else 1)
    elif cmd == 'init':
        home.init(args[0] if args else None)
    elif cmd == 'home':
        print(home.HOME)
    elif cmd == 'brief':
        from write import brief; brief(args[0], args[1] if len(args) > 1 else None)
    elif cmd == 'put':
        from write import put; put(args[0], args[1], args[2:])
    elif cmd == 'sounds':
        import sounds
        if args[0] == '--search': sounds.show_search(' '.join(args[1:]))
        else: sounds.get_all(args[0])
    elif cmd == 'library':
        import sounds
        if len(args) > 1 and args[0] in ('add', 'remove'): sounds.set_folder(args[1], args[0] == 'add')
        else: print('\n'.join(sounds.folders()) or 'no folders of your own yet. Add one: delta library add FOLDER')
    elif cmd == 'meta':
        from meta import main as meta; meta(args[0])
    elif cmd == 'sample':
        from voice import sample; print(sample(args[0], args[1]))
    elif cmd == 'status':
        from status import show; show(args[0] if args else None)
    elif cmd == 'studio':
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'studio'))
        from app import main as studio; studio(browser='--browser' in args, port=int(args[args.index('--port') + 1]) if '--port' in args else 8765)
    elif cmd == 'radar':
        k = args.index('--shots') if '--shots' in args else len(args); top = int(args[k + 1]) if k < len(args) else 0; pos = args[:k] + args[k + 2:]
        from radar import radar; radar(channels=pos[0] if pos else None, out=pos[1] if len(pos) > 1 else None, shots=top)
    elif cmd == 'shots':
        from shots import main as shots; shots(args[0], args[args.index('--out') + 1] if '--out' in args else None)
    elif cmd == 'thumb':
        from thumb import variants; from common import Episode; variants(Episode(args[0]))
    elif cmd == 'vocheck':
        if args[0] == '--bigtest':
            from vocheck import bigtest; a, b = args[2].split('-'); bigtest(args[1], int(a), int(b))
        else:
            from vocheck import check; check(args[0], window=float(args[args.index('--window') + 1]) if '--window' in args else 45)
    elif cmd == 'login':
        from browser import login; login()
    elif cmd == 'stub':
        from stub import stub; stub(args[0])
    elif cmd == 'preview':
        from preview import preview; preview(args[0], [float(x) for x in args[1:]])
    elif cmd == 'compare':
        from compare import compare; compare(args[0], args[1])
    else:
        print(f'unknown command {cmd}\n' + __doc__); sys.exit(1)


if __name__ == '__main__':
    main(sys.argv)
