from collections.abc import Callable, Mapping
from copy import deepcopy
import json
import re
import threading
import unicodedata
import uuid

from openai.types.chat import ChatCompletionMessageFunctionToolCall
from openai.types.chat.chat_completion_message_function_tool_call import Function
from pydantic import BaseModel

from ..ActionManager import ActionManager
from ..EventManager import EventManager
from ..UI import send_message
from ..Logger import log
from ..Projections import get_state_dict, ProjectedStates
from typing import Any, Optional

event_manager: Optional[EventManager] = None
plugin_manager = None
_section_requests: dict[str, tuple[threading.Event, dict]] = {}
_section_lock = threading.Lock()
_section_timeout = 5
get_config: Callable[[], Mapping[str, Any] | None] = lambda: None


def _section_prefills():
    phrases = {}
    for index, fr, en in ((1, 'premi\u00e8re', 'first'), (2, 'deuxi\u00e8me', 'second'),
                          (3, 'troisi\u00e8me', 'third'), (4, 'quatri\u00e8me', 'fourth'),
                          (5, 'cinqui\u00e8me', 'fifth')):
        for expanded, verbs in ((True, ('d\u00e9ploie', 'ouvre')), (False, ('replie', 'rabats', 'ferme'))):
            for verb in verbs:
                for phrase in (f'{verb} la section {index}', f'{verb} la {index}e section', f'{verb} la {fr} section'):
                    for variant in (phrase, ''.join(char for char in unicodedata.normalize('NFKD', phrase)
                                                   if not unicodedata.combining(char))):
                        phrases[variant] = {'expanded': expanded, 'index': index}
        for expanded, verb in ((True, 'expand'), (True, 'open'), (False, 'collapse'), (False, 'close')):
            for phrase in (f'{verb} section {index}', f'{verb} the {en} section'):
                phrases[phrase] = {'expanded': expanded, 'index': index}
    return phrases

SHOW_UI_PREFILLS = {
    **{f"show {tab}": {"tab": tab} for tab in (
        "chat", "status", "navigation", "storage", "tasks", "logbook", "search", "actions",
    )},
    **{
        f"show {submenu.replace('-', ' ')}": {"tab": tab, "submenu": submenu}
        for tab, submenus in {
            "navigation": ("location", "list", "route"),
            "storage": ("colonisation", "cargo", "carriers", "materials", "raw material",
                        "manufactured material", "encoded material", "locker", "engineers",
                        "blueprints", "modules", "ships"),
            "tasks": ("missions", "quests", "community-goals"),
        }.items()
        for submenu in submenus
    },
}


def _navigation_labels(manager, target: str, label: str) -> dict[str, str]:
    guid = target.split(':', 2)[1]
    prefix = f'plugin.{guid}.'
    if not label.startswith(prefix):
        return {'en': label, 'fr': label}
    labels = {}
    for language, translations in manager.plugin_ui[guid]['translations'].items():
        value = translations
        for segment in label.removeprefix(prefix).split('.'):
            value = value.get(segment) if isinstance(value, dict) else None
        if isinstance(value, str) and value:
            labels[language] = value
    return labels


def _navigation_key(action_manager, name):
    return action_manager.clean_user_input(''.join(
        char for char in unicodedata.normalize('NFKD', name) if not unicodedata.combining(char)
    ))


def _plugin_navigation_prefills(action_manager, targets, labels, section_labels):
    candidates: dict[str, dict[str, str] | None] = {}
    phrases: dict[str, dict[str, str]] = {}
    reserved = {_navigation_key(action_manager, name) for name in (
        *SHOW_UI_PREFILLS,
        *(args.get('submenu', args['tab']) for args in SHOW_UI_PREFILLS.values()),
    )}

    def add(names, arguments, qualified=False):
        for language, name in names.items():
            language = language.split('-')[0].split('_')[0]
            prefixes = (
                (*(
                    f"{verb} {article}"
                    for verb in ('affiche', 'affiche-moi', 'affiche moi', 'montre', 'montre-moi', 'montre moi',
                                 'ouvre', 'ouvre-moi', 'ouvre moi')
                    for article in ('', 'le ', 'la ', 'les ', "l'")
                ), "affiche l'onglet ", "affiche le sous-onglet ")
                if language == 'fr' else ("show ", "show the ", "show me ", "show me the ",
                                          "open ", "open the ", "show the subtab ")
                if language == 'en' else ()
            )
            for variant in (name, ''.join(char for char in unicodedata.normalize('NFKD', name)
                                          if not unicodedata.combining(char))):
                for prefix in prefixes:
                    phrase = prefix + variant
                    key = _navigation_key(action_manager, phrase)
                    if key not in candidates:
                        candidates[key] = arguments
                    elif candidates[key] != arguments:
                        candidates[key] = None
                    if qualified or len(targets) == 1:
                        phrases[phrase] = arguments

    for target, view in targets.items():
        add(labels[target], {'tab': target})
        for alias in view.get('voice_aliases', []):
            add({'en': alias, 'fr': alias}, {'tab': target})
        for section in view['sections']:
            arguments = {'tab': target, 'submenu': section['key']}
            names = [section_labels[target, section['key']],
                     *({'en': alias, 'fr': alias} for alias in section.get('voice_aliases', []))]
            for localized in names:
                add({language: name for language, name in localized.items()
                     if _navigation_key(action_manager, name) not in reserved}, arguments)
                for language, name in localized.items():
                    view_name = labels[target].get(language)
                    if view_name:
                        for joiner in (' des ', ' du module ') if language.startswith('fr') else (' in ', ' of '):
                            add({language: name + joiner + view_name}, arguments, qualified=True)
    return {phrase: arguments for phrase, arguments in phrases.items()
            if _navigation_key(action_manager, phrase) not in reserved
            and candidates[_navigation_key(action_manager, phrase)] == arguments}


VR_PANEL_SLOTS = ('top-left', 'top', 'top-right', 'left', 'center', 'right', 'bottom-left', 'bottom', 'bottom-right')
_SLOT_PHRASES = sorted({
    **{phrase: slot for vertical, v_fr, v_en in (('top', 'en haut', 'top'), ('bottom', 'en bas', 'bottom'))
       for horizontal, h_fr, h_en in (('left', 'a gauche', 'left'), ('right', 'a droite', 'right'))
       for slot in (f'{vertical}-{horizontal}',)
       for phrase in (f'{v_fr} {h_fr}', f'{h_fr} {v_fr}', f'{v_en} {h_en}', f'in the {v_en} {h_en}',
                      f'to the {v_en} {h_en}', f'at the {v_en} {h_en}')},
    **dict.fromkeys(('a gauche', 'sur la gauche', 'to the left', 'on the left', 'left'), 'left'),
    **dict.fromkeys(('a droite', 'sur la droite', 'to the right', 'on the right', 'right'), 'right'),
    **dict.fromkeys(('en haut', 'at the top', 'on top', 'to the top', 'top'), 'top'),
    **dict.fromkeys(('en bas', 'at the bottom', 'to the bottom', 'bottom'), 'bottom'),
    **dict.fromkeys(('au centre', 'au milieu', 'en face', 'devant', 'in the center', 'in the centre',
                     'in the middle', 'center', 'centre', 'middle'), 'center'),
}.items(), key=lambda item: -len(item[0]))
_PLACE_VERBS = ('place', 'mets', 'met', 'mettre', 'deplace', 'bouge', 'positionne', 'range', 'move', 'put')
_SHOW_VERBS = ('affiche', 'montre', 'ouvre', 'show', 'open', 'display')
_CLOSE_VERBS = ('ferme', 'masque', 'cache', 'enleve', 'retire', 'close', 'hide', 'remove')
_WINDOW_WORDS = ('la fenetre', 'fenetre', 'le panneau', 'panneau', "l onglet", 'onglet', 'le sous onglet',
                 'the window', 'window', 'the panel', 'panel', 'the tab', 'tab')
_LINKS = ('de la', 'des', 'du', 'de', 'd', 'of the', 'of')
_ARTICLES = ('les', 'le', 'la', 'l', 'mes', 'mon', 'ma', 'the', 'my')
_CLOSE_ALL = {'', 'tout', 'tous les panneaux', 'toutes les fenetres', 'les fenetres', 'les panneaux', 'gui', 'la gui',
              'all', 'everything', 'all panels', 'all windows'}
_BUILTIN_PANEL_NAMES = {
    'chat': ('chat',), 'discussion': ('chat',), 'conversation': ('chat',),
    'statut': ('status',), 'etat': ('status',), 'status': ('status',),
    'navigation': ('navigation',), 'route': ('navigation', 'route'),
    'stockage': ('storage',), 'storage': ('storage',), 'cargaison': ('storage', 'cargo'),
    'materiaux': ('storage', 'materials'), 'materials': ('storage', 'materials'),
    'ingenieurs': ('storage', 'engineers'), 'engineers': ('storage', 'engineers'), 'modules': ('storage', 'modules'),
    'vaisseaux': ('storage', 'ships'), 'ships': ('storage', 'ships'),
    'taches': ('tasks',), 'tasks': ('tasks',), 'missions': ('tasks', 'missions'), 'quetes': ('tasks', 'quests'),
    'station': ('station',), 'journal': ('logbook',), 'journal de bord': ('logbook',), 'logbook': ('logbook',),
    'recherche': ('search',), 'search': ('search',), 'actions': ('actions',),
}


def _plain(text: str) -> str:
    text = ''.join(char for char in unicodedata.normalize('NFKD', text.casefold()) if not unicodedata.combining(char))
    text = re.sub(r"['\u2019\-]", ' ', text)
    text = re.sub(r'[^\w\s:]', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def _strip_prefixes(text: str, prefixes) -> str:
    for prefix in sorted(prefixes, key=len, reverse=True):
        if text == prefix:
            return ''
        if text.startswith(prefix + ' '):
            return text[len(prefix) + 1:]
    return text


def _panel_subject(text: str) -> str:
    text = _strip_prefixes(text, ('moi',))
    window = _strip_prefixes(text, _WINDOW_WORDS)
    if window != text:
        text = _strip_prefixes(window, _LINKS)
    return _strip_prefixes(text, _ARTICLES)


def _vr_panel_names() -> dict[str, set[tuple[str, ...]]]:
    names: dict[str, set[tuple[str, ...]]] = {name: {target} for name, target in _BUILTIN_PANEL_NAMES.items()}

    def add(name, target):
        key = _strip_prefixes(_plain(name), _ARTICLES)
        if key:
            names.setdefault(key, set()).add(target)

    if plugin_manager is not None:
        for target, view in plugin_manager.get_ui_targets().items():
            for name in (*_navigation_labels(plugin_manager, target, view['label']).values(), *view.get('voice_aliases', [])):
                add(name, (target,))
            for section in view['sections']:
                for name in (*_navigation_labels(plugin_manager, target, section['label']).values(),
                             *section.get('voice_aliases', [])):
                    add(name, (target, section['key']))
    return names


# Words that speech recognition commonly substitutes for panel names; only tried when the heard name matches nothing.
_MISHEARD_PANEL_WORDS = {'plombs': 'plans', 'plomb': 'plans', 'plan': 'plans'}


def _resolve_panel(subject: str) -> tuple[str, ...] | None:
    names = _vr_panel_names()
    targets = names.get(subject)
    if not targets:
        targets = names.get(' '.join(_MISHEARD_PANEL_WORDS.get(word, word) for word in subject.split()))
    if not targets:
        return None
    if len({target[0] for target in targets}) != 1:
        return None
    return next(iter(targets)) if len(targets) == 1 else (next(iter(targets))[0],)


def vr_panels_layout_active() -> bool:
    config = get_config() or {}
    return config.get('overlay_mode') == 'vr-full' and config.get('overlay_vr_full_layout') == 'panels'


def parse_vr_panel_command(user_input: str) -> tuple[str, dict] | None:
    """Recognise 'place the chat on the left', 'show the progress at the top right' or 'close the chat'."""
    text = _plain(user_input)
    verb = next((verb for verb in (*_PLACE_VERBS, *_SHOW_VERBS, *_CLOSE_VERBS)
                 if text == verb or text.startswith(verb + ' ')), None)
    if verb is None:
        return None
    rest = text[len(verb):].strip()
    if verb in _CLOSE_VERBS:
        subject = _panel_subject(rest)
        if subject in _CLOSE_ALL or rest in _CLOSE_ALL:
            return 'setUIVisibility', {'visible': False}
        target = _resolve_panel(subject)
        return ('closeUIPanel', {'tab': target[0]}) if target else None
    slot = None
    for phrase, candidate in _SLOT_PHRASES:
        if rest.endswith(' ' + phrase):
            rest, slot = rest[:-len(phrase) - 1].strip(), candidate
            break
    if slot is None and verb in _PLACE_VERBS:
        return None
    target = _resolve_panel(_panel_subject(rest))
    if target is None:
        return None
    arguments = {'tab': target[0], **({'submenu': target[1]} if len(target) > 1 else {}),
                 **({'slot': slot} if slot else {})}
    return 'showUI', arguments


def predict_vr_panel_action(
    user_input: str, tools: list,
) -> list[ChatCompletionMessageFunctionToolCall] | None:
    """Handle panel display and placement locally, without waiting for the LLM, in the VR panels layout."""
    if not vr_panels_layout_active():
        return None
    command = parse_vr_panel_command(user_input)
    if command is None or not any(tool['function']['name'] == command[0] for tool in tools):
        return None
    log('debug', 'Direct VR panel request:', user_input, command)
    return [ChatCompletionMessageFunctionToolCall(
        type='function', id=str(uuid.uuid4()),
        function=Function(name=command[0], arguments=json.dumps(command[1])),
    )]


def predict_plugin_ui_action(
    user_input: str, action_manager: ActionManager, tools: list,
) -> list[ChatCompletionMessageFunctionToolCall] | None:
    if plugin_manager is None or not any(tool['function']['name'] == 'showUI' for tool in tools):
        return None
    targets = plugin_manager.get_ui_targets()
    labels = {target: _navigation_labels(plugin_manager, target, view['label']) for target, view in targets.items()}
    section_labels = {(target, section['key']): _navigation_labels(plugin_manager, target, section['label'])
                      for target, view in targets.items() for section in view['sections']}
    key = _navigation_key(action_manager, user_input)
    for phrase, arguments in _plugin_navigation_prefills(action_manager, targets, labels, section_labels).items():
        if _navigation_key(action_manager, phrase) == key:
            log('debug', 'Explicit plugin display request:', user_input, arguments)
            return [ChatCompletionMessageFunctionToolCall(
                type='function', id=str(uuid.uuid4()),
                function=Function(name='showUI', arguments=json.dumps(arguments)),
            )]
    return None


def configure_plugin_ui(manager, action_manager):
    global plugin_manager
    plugin_manager = manager
    manager.ui_action_manager = action_manager
    targets = manager.get_ui_targets()
    _configure_section_names(manager, action_manager, targets)
    function = action_manager.actions['showUI']['tool']['function']
    parameters = deepcopy(function['parameters'])
    properties = parameters['properties']
    properties['tab']['enum'] = [
        'chat', 'status', 'navigation', 'storage', 'station', 'tasks', 'logbook', 'search', 'actions', *targets,
    ]
    properties['submenu']['enum'] = sorted({
        'location', 'list', 'route', 'colonisation', 'cargo', 'carriers', 'materials',
        'raw material', 'manufactured material', 'encoded material', 'locker', 'engineers',
        'blueprints', 'modules', 'ships', 'missions', 'quests', 'community-goals',
        *(section['key'] for view in targets.values() for section in view['sections']),
    })
    labels = {target: _navigation_labels(manager, target, view['label']) for target, view in targets.items()}
    section_labels = {(target, section['key']): _navigation_labels(manager, target, section['label'])
                      for target, view in targets.items() for section in view['sections']}
    plugin_names = {plugin.plugin_manifest.guid: plugin.plugin_manifest.name for plugin in manager.plugin_list.values()}
    descriptions = '; '.join(
        f"{target}: {' / '.join(dict.fromkeys(labels[target].values())) or view['label']}. "
        f"Owner plugin: {plugin_names[target.split(':', 2)[1]]}. "
        f"{view.get('description', '')} Voice aliases: {', '.join(view.get('voice_aliases', []))}. Submenus: " + ', '.join(
            f"{section['key']} = {' / '.join(dict.fromkeys(section_labels[target, section['key']].values())) or section['label']}"
            f" (voice aliases: {', '.join(section.get('voice_aliases', []))})"
            for section in view['sections'])
        for target, view in targets.items()
    )
    properties['tab']['description'] = (
        'Built-in application panels and registered plugin views. ' + descriptions
    )
    properties['submenu']['description'] = (
        'Select a subtab using its key, paired with the owning tab. '
        'The plugin labels and their keys are listed in the tab description. '
        'For a display request use showUI, not a plugin operation that calculates or modifies data.'
    )
    for name in ('placeUIPanel', 'closeUIPanel'):
        action = action_manager.actions.get(name)
        if action is not None:
            action['tool']['function']['parameters']['properties']['tab']['enum'] = properties['tab']['enum']
    if parameters == function['parameters']:
        return
    action_manager.registerAction(
        'showUI', function['description'], parameters, show_ui, 'ui',
        cache_prefill={**SHOW_UI_PREFILLS, **_plugin_navigation_prefills(action_manager, targets, labels, section_labels)},
    )


def _configure_section_names(manager, action_manager, targets):
    action = action_manager.actions.get('setUISectionExpanded')
    if action is None:
        return
    names = []
    for target, view in targets.items():
        guid = target.split(':', 2)[1]
        grids = {grid['key']: grid for grid in manager.plugin_settings_configs.get(guid, {}).get('grids', [])}
        for section in view['sections']:
            labels: dict[str, str] = {}

            def collect(node):
                if isinstance(node, list):
                    for child in node:
                        collect(child)
                elif isinstance(node, dict):
                    if node.get('collapsible'):
                        labels[node['key']] = node.get('label', node['key'])
                    for row in node.get('items', []):
                        if row.get('group'):
                            labels[row['group']] = row['group']
                        if node.get('details_collapsible') and row.get('details'):
                            labels[row['key']] = row.get('title_key', row.get('title', row['key']))
                    for key in ('fields', 'content', 'children', 'details'):
                        collect(node.get(key, []))

            collect(section.get('content', []))
            for key in section.get('grids', []):
                collect(grids.get(key, {}))
            if labels:
                names.append(f"{target} / {section['key']}: " + ', '.join(
                    f"{key} = {' / '.join(dict.fromkeys(_navigation_labels(manager, target, label).values())) or label}"
                    for key, label in labels.items()))
    function = action['tool']['function']
    parameters = deepcopy(function['parameters'])
    parameters['properties']['name']['description'] = (
        'Section name or key, not a tab. Match the user meaning across languages using these available sections: '
        + '; '.join(names)
    )
    if parameters != function['parameters']:
        action_manager.registerAction('setUISectionExpanded', function['description'], parameters,
                                      set_ui_section_expanded, 'ui', cache_prefill=_section_prefills())


def handle_ui_section_result(message: dict) -> None:
    request_id = message.get('request_id')
    if not isinstance(request_id, str):
        raise ValueError('Missing UI section request ID.')
    with _section_lock:
        pending = _section_requests.get(request_id)
        if pending is None:
            log('warn', 'Ignoring an outdated UI section result.')
            return
        pending[1].update(message)
        pending[0].set()


def set_ui_section_expanded(obj, projected_states):
    obj = obj or {}
    expanded, name, index = obj.get('expanded'), obj.get('name'), obj.get('index')
    if not isinstance(expanded, bool):
        raise ValueError('expanded must be a boolean.')
    if (name is None) == (index is None):
        raise ValueError('Specify exactly one section name or one-based index.')
    if name is not None and (not isinstance(name, str) or not name.strip()):
        raise ValueError('The section name must be nonempty.')
    if index is not None and (isinstance(index, bool) or not isinstance(index, int) or index < 1):
        raise ValueError('Section indices start at 1 and must be integers.')
    request_id = uuid.uuid4().hex
    event = threading.Event()
    result = {}
    with _section_lock:
        _section_requests[request_id] = (event, result)
    try:
        send_message({'type': 'ui', 'section': {
            'request_id': request_id, 'expanded': expanded,
            **({'name': name.strip()} if name is not None else {'index': index}),
        }})
        if not event.wait(_section_timeout):
            raise TimeoutError('The UI did not confirm the section change. No success can be confirmed.')
        if result.get('success') is not True:
            raise ValueError(result.get('error', 'The UI could not find or change the requested section.'))
        if result.get('expanded') is not expanded or not isinstance(result.get('label'), str):
            raise ValueError('Invalid UI section acknowledgement.')
        return f"Section {result['label']} is now {'expanded' if expanded else 'collapsed'}."
    finally:
        with _section_lock:
            _section_requests.pop(request_id, None)

# Checking status projection to exit game actions early if not applicable
def checkStatus(projected_states: ProjectedStates, blocked_status_dict: dict[str, bool]):
    current_status = get_state_dict(projected_states, 'CurrentStatus')

    if current_status:
        # Convert BaseModel to dict for flag checking
        status_dict = current_status.model_dump() if hasattr(current_status, 'model_dump') else current_status
        for blocked_status, expected_value in blocked_status_dict.items():
            for flag_group in ['flags', 'flags2']:
                flags = status_dict.get(flag_group, {})
                if flags and blocked_status in flags:
                    if flags[blocked_status] == expected_value:
                        raise Exception(f"Action not possible due to {'not ' if not expected_value else ''}being in a state of {blocked_status}!")


def show_ui(obj, projected_states):
    """Show a specific UI tab, optionally selecting one of its supported submenus."""
    tab: str = (obj or {}).get('tab', 'chat')
    submenu: str | None = (obj or {}).get('submenu')
    material_submenu_aliases = {
        "raw_material": "raw material",
        "manufactured_material": "manufactured material",
        "encoded_material": "encoded material",
    }
    if submenu:
        submenu = material_submenu_aliases.get(submenu, submenu)
    valid_tabs = {"chat", "status", "navigation", "storage", "station", "tasks", "logbook", "search", "actions"}
    targets = plugin_manager.get_ui_targets() if plugin_manager is not None else {}
    valid_tabs.update(targets)
    valid_submenus = {
        "navigation": {"location", "list", "route"},
        "storage": {"colonisation", "cargo", "carriers", "materials", "raw material", "manufactured material", "encoded material", "locker", "engineers", "blueprints", "modules", "ships"},
        "tasks": {"missions", "quests", "community-goals"},
    }
    for target, view in targets.items():
        valid_submenus[target] = {section['key'] for section in view['sections']}

    if tab not in valid_tabs:
        raise Exception(f"Unknown tab '{tab}'. Expected one of: {', '.join(sorted(valid_tabs))}.")
    if submenu and submenu not in valid_submenus.get(tab, set()):
        raise Exception(f"Unknown submenu '{submenu}' for {tab}.")

    # Guard for station tab when not docked
    if tab == 'station':
        checkStatus(projected_states, {'Docked': False})

    slot = (obj or {}).get('slot')
    if slot is not None and slot not in VR_PANEL_SLOTS:
        raise ValueError(f"Unknown slot '{slot}'. Expected one of: {', '.join(VR_PANEL_SLOTS)}.")

    message = {
        "type": "ui",
        "show": tab,
    }
    if submenu:
        message["submenu"] = submenu
    if slot:
        message["slot"] = slot
    send_message(message)

    return f"{tab.capitalize()}{f' ({submenu})' if submenu else ''} is now being displayed"


def set_ui_visibility(obj, projected_states):
    """Switch the full VR interface between its GUI and transient chat."""
    visible = (obj or {}).get('visible')
    if not isinstance(visible, bool):
        raise ValueError("visible must be a boolean.")
    send_message({"type": "ui", "visible": visible})
    return "VR interface is now displayed" if visible else "VR interface hidden; transient chat remains available"


def place_ui_panel(obj, projected_states):
    """Move a streamlined VR panel to a fixed slot, opening it if needed."""
    tab, slot = (obj or {}).get('tab'), (obj or {}).get('slot')
    if not isinstance(tab, str) or not tab:
        raise ValueError("tab is required.")
    if slot not in VR_PANEL_SLOTS:
        raise ValueError(f"Unknown slot '{slot}'. Expected one of: {', '.join(VR_PANEL_SLOTS)}.")
    send_message({"type": "ui", "panel": {"operation": "place", "tab": tab, "slot": slot}})
    return f"{tab} panel placed: {slot}"


def close_ui_panel(obj, projected_states):
    """Close one streamlined VR panel; the others stay in place."""
    tab = (obj or {}).get('tab')
    if not isinstance(tab, str) or not tab:
        raise ValueError("tab is required.")
    send_message({"type": "ui", "panel": {"operation": "close", "tab": tab}})
    return f"{tab} panel closed"


def scroll_ui(obj, projected_states):
    """Scroll the currently displayed UI tab."""
    direction: str = (obj or {}).get('direction', 'down')
    valid_directions = {"top", "up", "down", "bottom"}
    if direction not in valid_directions:
        raise Exception(f"Unknown scroll direction '{direction}'. Expected one of: {', '.join(sorted(valid_directions))}.")

    send_message({
        "type": "ui",
        "scroll": direction,
    })
    return f"Scrolled {direction}"


def register_ui_actions(actionManager: ActionManager, eventManager: EventManager):
    global event_manager, plugin_manager
    event_manager = eventManager
    plugin_manager = None

    actionManager.registerAction(
        'setUISectionExpanded',
        "Expand or collapse a collapsible section in the currently selected tab/subtab, without changing its data. "
        "Understand business names and synonyms regardless of the interface language. "
        "Use name for the section's name/key, or index for its one-based order among currently visible section headers "
        "(for example 'deploie la deuxieme section', 'replie la section 2', 'expand the second section'). "
        "expanded=true opens; expanded=false closes. First select the requested tab/subtab with showUI if needed. "
        "This applies to accordion panels, list categories and expandable row details. "
        "It waits for UI confirmation and reports missing, ambiguous or out-of-range sections explicitly.",
        {'type': 'object', 'properties': {
            'expanded': {'type': 'boolean'},
            'name': {'type': 'string', 'description': 'Section name or key in any registered language.'},
            'index': {'type': 'integer', 'minimum': 1, 'description': 'One-based section header number in the active subtab.'},
        }, 'required': ['expanded']},
        set_ui_section_expanded, 'ui',
        cache_prefill=_section_prefills(),
    )
    actionManager.registerAction(
        'setUIVisibility',
        "Show or hide the full COVAS:NEXT VR window/GUI without closing it or stopping the assistant. "
        "Use visible=false for 'hide/close the window', 'cache/masque/enleve/ferme la fenetre' or 'cache la GUI': "
        "the streamlined VR panel disappears until another display request; full-window mode keeps transient chat. "
        "An independently enabled generated HUD is not closed. "
        "Use visible=true for 'show the window', 'show the GUI', 'montre la fenetre', 'montre la GUI', "
        "'affiche la fenetre' or 'affiche la GUI': restore the GUI with its previous tab and content. "
        "French window/GUI commands may optionally end with 'de COVAS:NEXT' or 'COVAS:NEXT', "
        "for example 'affiche la fenetre de COVAS:NEXT'; this still controls visibility, not a tab. "
        "This does not hide the desktop window, "
        "select a tab or change the saved overlay configuration.",
        {
            "type": "object",
            "properties": {
                "visible": {
                    "type": "boolean",
                    "description": "True to restore the VR GUI; false to hide it and keep only transient chat.",
                },
            },
            "required": ["visible"],
        },
        set_ui_visibility,
        'ui',
        cache_prefill={
            "hide the window": {"visible": False},
            "hide the gui": {"visible": False},
            "show the window": {"visible": True},
            "show the gui": {"visible": True},
            **{
                f"{verb} la {target}{suffix}": {"visible": visible}
                for verb, visible in (("cache", False), ("masque", False), ("enl\u00e8ve", False),
                                      ("enleve", False), ("ferme", False), ("montre", True), ("affiche", True))
                for target in ("fen\u00eatre", "fenetre", "gui")
                for suffix in ("", " de covas:next", " covas:next")
            },
        },
    )
    actionManager.registerAction(
        'showUI',
        "Show a COVAS interface tab or submenu, such as ship status, navigation, cargo, materials, missions, station information, or the logbook. "
        "This only changes the visible panel; "
        "it does not calculate or prepare routes, search stations, or plot navigation. "
        "Use the relevant registered operation to prepare data before displaying it. "
        "An explicit display/open request for an available panel requires this tool, even if a status-reading tool "
        "could provide a useful spoken summary. A summary is optional and never replaces opening the requested panel. "
        "Do not require a separate request to open the panel after reporting its state. "
        "Compare the user's meaning with all registered plugin views, subtabs and voice aliases. "
        "If more than one target is plausible and the user has not clearly identified one, "
        "ask the player which plugin, view or subtab they mean, naming the alternatives in their language. "
        "Do not call this tool or change the UI until the player clarifies. "
        "Never guess from plugin order, the current tab or similar aliases.",
        {
            "type": "object",
            "properties": {
                "tab": {
                    "type": "string",
                    "description": "Chat: current conversation; Status: ship/suit loadout and state; Navigation: current system information; Storage: colony construction, materials and engineers; Station: outfitting and market info of docked station; Tasks: active missions and objectives; Logbook: user history and memories; Search: manual search agent and results",
                    "enum": ["chat", "status", "navigation", "storage", "station", "tasks", "logbook", "search", "actions"],
                },
                "submenu": {
                    "type": "string",
                    "description": "Optional submenu. Navigation: location, list, route. Storage: colonisation, cargo, carriers, materials (all material types), raw material, manufactured material, encoded material, locker, engineers, blueprints, modules, ships. Tasks: missions, quests, community-goals.",
                    "enum": ["location", "list", "route", "colonisation", "cargo", "carriers", "materials", "raw material", "manufactured material", "encoded material", "locker", "engineers", "blueprints", "modules", "ships", "missions", "quests", "community-goals"],
                },
                "slot": {
                    "type": "string",
                    "enum": list(VR_PANEL_SLOTS),
                    "description": "VR panels layout only: requested position, for example 'affiche le chat a gauche'. Omit it otherwise.",
                },
            },
            "required": ["tab"]
        },
        show_ui,
        'ui',
        cache_prefill=SHOW_UI_PREFILLS,
    )
    tab_schema = {"type": "string", "enum": ["chat", "status", "navigation", "storage", "station", "tasks", "logbook", "search", "actions"],
                  "description": "Panel to move or close, using the same tab names as showUI."}
    actionManager.registerAction(
        'placeUIPanel',
        "Move a COVAS:NEXT VR panel (chat, status, navigation, a plugin view, ...) to a fixed position around the cockpit, "
        "for example 'place le chat a gauche' or 'mets les ameliorations en haut a droite'. Opens it if needed. "
        "Instant; never use generate_overlay_ui to move COVAS:NEXT panels.",
        {"type": "object", "properties": {
            "tab": tab_schema,
            "slot": {"type": "string", "enum": list(VR_PANEL_SLOTS)},
        }, "required": ["tab", "slot"]},
        place_ui_panel, 'ui', is_enabled=vr_panels_layout_active,
    )
    actionManager.registerAction(
        'closeUIPanel',
        "Close one COVAS:NEXT VR panel, for example 'ferme le chat' or 'ferme la fenetre des plans'; the other panels stay. "
        "To hide every panel use setUIVisibility. Never use generate_overlay_ui to close COVAS:NEXT panels.",
        {"type": "object", "properties": {"tab": deepcopy(tab_schema)}, "required": ["tab"]},
        close_ui_panel, 'ui', is_enabled=vr_panels_layout_active,
    )
    actionManager.registerAction(
        'scrollUI',
        "Scroll the currently displayed COVAS interface up or down, or jump to the top or bottom.",
        {
            "type": "object",
            "properties": {
                "direction": {
                    "type": "string",
                    "description": "Where to scroll the current tab",
                    "enum": ["top", "up", "down", "bottom"],
                },
            },
            "required": ["direction"],
        },
        scroll_ui,
        'ui',
        cache_prefill={
            "scroll to top": {"direction": "top"},
            "scroll up": {"direction": "up"},
            "scroll down": {"direction": "down"},
            "scroll to bottom": {"direction": "bottom"},
        },
    )
