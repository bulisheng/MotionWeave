"""Default game discovery. Existing explicit CLI names and old projects remain readable."""
from copy import deepcopy
from artroom.game_design import prepare_catalog

HIDDEN={'mw_board_patch','mw_repurpose','mw_board_art','mw_actor_pose','mw_variant','mw_kickoff'}
EXCLUDE={'board','illustration','interface','illustrator','headline','description','button','layout','visual','app','web','brand','poster','icon','focus','letter','key','grove'}

def game_registry(tools):
    items={key:deepcopy(v) for key,v in tools.items() if key not in HIDDEN}
    descriptions={
        'mw_create':'Start a character or map from a preset.',
        'mw_generate':'Generate a map or character with an explicitly chosen model.',
        'mw_attach':'Place a supplied PNG on a map as a layer or reusable prop.',
        'mw_art_sample':'Save a sample character (post, keeper, muhe) or map (town, windmill).',
        'mw_art_handoff':'Create an internal review packet. Keep notes private.',
        'mw_export':'Export a project or native engine package. Levels include the selected actor and map.',
        'mw_preview':'Render a local PNG, using normalized phase for an animation or level.',
        'mw_focus':'Ask an open game studio to show a project. Poll mw_receipt. Levels support open, play, seek and pause.'}
    for key,item in items.items():
        if key in descriptions:item['description']=descriptions[key]
        fields=item['inputSchema']['properties']
        if key=='mw_art_sample':fields['preset']['enum']=['post','keeper','muhe','town','windmill']
        fields.pop('view',None)
        for name in ('role','kind','scope','action','preset'):
            if name in fields and 'enum' in fields[name]:
                fields[name]['enum']=[v for v in fields[name]['enum'] if v not in EXCLUDE]
        if key in ('mw_brief','mw_brief_update'):
            opts=fields["changes"]['properties']
            opts['product']['enum']=['game']
            for role in ('interface','illustrator'):opts['notes']['properties'].pop(role,None)
    return items

def response(tool,value):
    if tool=='mw_roles':return prepare_catalog(value)
    if tool=='mw_status':
        return {k:v for k,v in value.items() if k not in ('palettes','boards','boardPresets')}
    if tool=='mw_list':
        return dict(value,projects=[s for s in value["projects"] if s["kind"]!="board" and (s["kind"]!="direction" or s.get("product")=="game")])
    return value
