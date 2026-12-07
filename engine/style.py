"""Channel look, appended by the engine to every image prompt. The texts live in the channel profile ("image_style", "aspect");
"{BASE}" in a kind's text stands for the base style."""
import channel

# a reference picture shows ONE subject; what "one subject" means depends on it (a mask must stay a mask, not a person wearing it)
_END = ' Square 1:1. The whole subject is visible, centred, shown once (not a sheet, not several views). The background is PURE WHITE (this rule wins over every other background rule): no room, no scenery, no frame.'
REF = {'ref_person': '{BASE} ONE human figure, full body, standing, front three-quarter view.' + _END,
       'ref_creature': '{BASE} ONE creature, full body, front three-quarter view.' + _END,
       'ref_object': '{BASE} ONE object only. Nobody wears it, holds it or stands near it. No person, no body, no head, no hands, no creature. A container is EMPTY unless its description says what is inside.' + _END,
       'ref_face': '{BASE} ONE head or face only, as described: no body, no neck, no shoulders, no clothes.' + _END}
_S = {**REF, **channel.get('image_style', {})}
BASE = _S.get('base', '')
STYLE = {k: v.replace('{BASE}', BASE) for k, v in _S.items() if k != 'base'}
ASPECT = channel.get('aspect', {'scene': '16:9', 'bg': '16:9', 'doc': '16:9', 'cutout': '1:1', 'ref': '1:1'})


def ref_style(form):
    return 'ref_' + form if 'ref_' + form in STYLE else 'ref_creature'


def full_prompt(kind, prompt):
    return prompt.strip().rstrip('.') + '. ' + STYLE[kind]
