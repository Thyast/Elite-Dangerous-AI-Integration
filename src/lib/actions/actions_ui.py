from collections.abc import Callable, Mapping
from copy import deepcopy
import json
import re
import threading
import time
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
_panel_requests: dict[str, tuple[threading.Event, dict]] = {}
_panel_lock = threading.Lock()
_pending_panel_message: tuple[float, dict] | None = None
save_settings: Callable[[dict[str, Any]], None] = lambda values: None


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
# Speech recognition often writes the imperative as another form ("agrandit", "agrandi") or splits "etends"
# into "etant" or "et tend".
_GROW_VERBS = ('agrandis', 'agrandir', 'agrandit', 'agrandi', 'etends', 'etend', 'etendre', 'etant', 'et tends',
               'et tend', 'et tendre', 'elargis', 'elargit', 'elargi', 'allonge', 'extend', 'grow',
               'expand', 'enlarge')
_SHRINK_VERBS = ('reduis', 'reduire', 'reduit', 'reduits', 'retrecis', 'retrecit', 'retreci', 'diminue', 'shrink',
                 'reduce')
_SIZE_VERBS = ('redimensionne', 'resize', *_GROW_VERBS, *_SHRINK_VERBS)
# Shift keeps the size: "decale le chat a droite" moves it one cell, "mets le chat a droite" places it in the right slot.
_SHIFT_VERBS = ('decale', 'decaler', 'glisse', 'pousse', 'shift', 'nudge', 'slide')
# Only the chat has a minimized form: its last two messages, without a frame.
_MINIMIZE_VERBS = ('minimise', 'minimiser', 'minimize', 'minimalise')
_RESTORE_VERBS = ('restaure', 'restaurer', 'restore', 'maximise', 'maximiser', 'maximize')
MINIMIZABLE_VR_PANELS = ('chat',)
MAX_VR_PANEL_GRID = 9
_NUMBER_WORDS = {'un': 1, 'une': 1, 'deux': 2, 'trois': 3, 'quatre': 4, 'cinq': 5, 'six': 6, 'sept': 7, 'huit': 8,
                 'neuf': 9, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'seven': 7, 'eight': 8, 'nine': 9}
_N = r'([1-9]|' + '|'.join(_NUMBER_WORDS) + ')'
# "2 colonnes et 3 lignes", "2x3", "deux par trois": width first, then height.
_COLUMN_ROWS = rf'{_N} (?:colonnes?|columns?) (?:(?:et|and|par|by|sur) )?{_N} (?:lignes?|rows?)'
_SPAN = (rf'(?:{_COLUMN_ROWS}'
         rf'|{_N} (?:en largeur|de large|wide) (?:(?:et|and|par|by|sur) )?{_N} (?:en hauteur|de haut|high|tall)'
         rf'|{_N} ?(?:x|par|fois|by|sur) ?{_N}(?: cellules?| cells?)?)')
_SIZE_SUFFIX = re.compile(rf' (?:(?:sur|to|en|de|in|as|of) )?{_SPAN}$')
_SINGLE_CELL_SUFFIX = re.compile(r' (?:sur|to|en|as) (?:une|un|1|one) (?:cellule|cell)$')
# "dans la cellule 3,1": X counted from the left, then Y from the top.
# "en colonne 4-2" or "en colonne 4 ligne 2" are spoken for cells too.
_CELL_SUFFIX = re.compile(rf' (?:(?:dans|a|en|sur|at|in|to|into) )?(?:la |the )?'
                          rf'(?:cellule|case|cell|colonne|column|position|emplacement) {_N}'
                          rf'(?: (?:virgule|comma|et|and))?(?: (?:ligne|rangee|row))? {_N}$')
_LIST_COMMAND = re.compile(
    r'(?:quelles? (?:sont )?(?:les )?|liste (?:les )?|donne moi (?:la liste des |les )?|list (?:the )?|which |what )'
    r'(?:fenetres|panneaux|panels|windows)(?: .*)?')
_AMOUNT_SUFFIX = re.compile(rf' (?:de|d|by|of) {_N} (?:cellules?|cells?|cases?|colonnes?|columns?|lignes?|rows?)$')
_DIRECTION_PHRASES = sorted({
    **dict.fromkeys(('a droite', 'vers la droite', 'sur la droite', 'par la droite', 'to the right', 'on the right',
                     'right', 'rightwards'), 'right'),
    **dict.fromkeys(('a gauche', 'vers la gauche', 'sur la gauche', 'par la gauche', 'to the left', 'on the left',
                     'left', 'leftwards'), 'left'),
    **dict.fromkeys(('en haut', 'vers le haut', 'par le haut', 'up', 'upwards', 'at the top', 'to the top', 'top'), 'up'),
    **dict.fromkeys(('en bas', 'vers le bas', 'par le bas', 'down', 'downwards', 'at the bottom', 'to the bottom',
                     'bottom'), 'down'),
}.items(), key=lambda item: -len(item[0]))
_GRID_COMMAND = re.compile(
    r'(?:(?:on fait|on met|on passe|fais|faisons|je veux|je voudrais|j aimerais|il me faut|donne moi|mets moi'
    r'|i want|i d like|give me|let s use|let s make) )?'
    r'(?:(?:regle|regler|mets|met|fixe|passe|change|configure|set|make|use)(?: a| en)? )?'
    r'(?:la |le |une |un |the |a )?(?:(?:panel|panels) )?'
    r'(?:(?:grille|quadrillage|grid|nombre de (?:cellules|cases)|number of cells|decoupage)'
    r'(?: (?:des|de|of) (?:panneaux|fenetres|panels|windows))?'
    rf'(?: (?:a|sur|en|de|to|at|with|of|in))? {_SPAN}|{_COLUMN_ROWS})'
)
_SHOW_VERBS = ('affiche', 'montre', 'ouvre', 'show', 'open', 'display')
_SCROLL_VERBS = ('fais defiler', 'defile', 'defiler', 'deroule', 'scrolle', 'scroll')
_SCROLL_DIRECTIONS = sorted({
    **dict.fromkeys(('tout en haut', 'jusqu en haut', 'au debut', 'to the top', 'top'), 'top'),
    **dict.fromkeys(('tout en bas', 'jusqu en bas', 'a la fin', 'jusqu a la fin', 'to the bottom', 'bottom'), 'bottom'),
    **dict.fromkeys(('vers le haut', 'en haut', 'up', 'upwards'), 'up'),
    **dict.fromkeys(('vers le bas', 'en bas', 'down', 'downwards'), 'down'),
}.items(), key=lambda item: -len(item[0]))
_CLOSE_VERBS = ('ferme', 'close')
_HIDE_VERBS = ('masque', 'cache', 'enleve', 'retire', 'hide', 'remove')
_SHIP_QUALIFIERS = ('du vaisseau', 'de mon vaisseau', 'du vaisseau actuel', 'of the ship', 'of my ship')
_WINDOW_WORDS = ('la fenetre', 'fenetre', 'le panneau', 'panneau', "l onglet", 'onglet', 'le sous onglet',
                 'the window', 'window', 'the panel', 'panel', 'the tab', 'tab')
_LINKS = ('de la', 'des', 'du', 'de', 'd', 'of the', 'of')
_ARTICLES = ('les', 'le', 'la', 'l', 'mes', 'mon', 'ma', 'the', 'my')
_CLOSE_ALL = {'', 'tout', 'tous les panneaux', 'toutes les fenetres', 'les fenetres', 'les panneaux', 'gui', 'la gui',
              'all', 'everything', 'all panels', 'all windows'}
_BUILTIN_PANEL_NAMES = {
    'chat': ('chat',), 'tchat': ('chat',), 'discussion': ('chat',), 'conversation': ('chat',),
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
    text = text.replace('\u00d7', ' x ')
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
_NAME_FILLERS = frozenset(('le', 'la', 'les', 'l', 'de', 'd', 'du', 'des', 'a', 'au', 'aux', 'mon', 'ma', 'mes',
                           'vaisseau', 'the', 'of', 'my'))


def _name_key(text: str) -> str:
    """'les plans d'amelioration' and 'plan amelioration' share a key: no articles, links or plural s."""
    return ' '.join(word[:-1] if len(word) > 3 and word.endswith('s') else word
                    for word in text.split() if word not in _NAME_FILLERS)


def _single_tab(targets) -> tuple[str, ...] | None:
    if not targets or len({target[0] for target in targets}) != 1:
        return None
    return next(iter(targets)) if len(targets) == 1 else (next(iter(targets))[0],)


def _resolve_panel(subject: str) -> tuple[str, ...] | None:
    names = _vr_panel_names()
    targets = names.get(subject)
    if not targets:
        targets = names.get(' '.join(_MISHEARD_PANEL_WORDS.get(word, word) for word in subject.split()))
    if not targets:
        # "les plans du vaisseau": the ship qualifier is implicit for every panel.
        for suffix in _SHIP_QUALIFIERS:
            if subject.endswith(' ' + suffix):
                return _resolve_panel(subject[:-len(suffix) - 1])
        return _resolve_loose_panel(names, subject)
    return _single_tab(targets)


def _resolve_loose_panel(names: dict[str, set[tuple[str, ...]]], subject: str) -> tuple[str, ...] | None:
    """Variants such as 'les plans d'amelioration' or 'l'amelioration du vaisseau' still name one panel."""
    keys: dict[str, set[tuple[str, ...]]] = {}
    for name, targets in names.items():
        keys.setdefault(_name_key(name), set()).update(targets)
    key = _name_key(subject)
    if not key:
        return None
    if key in keys:
        return _single_tab(keys[key])
    # Each recognised word must point to the same panel; the whole plugin window is meant, not one submenu.
    tabs = {target[0] for word in key.split() for target in keys.get(word, ())}
    return (next(iter(tabs)),) if len(tabs) == 1 else None


def vr_panels_layout_active() -> bool:
    config = get_config() or {}
    return config.get('overlay_mode') == 'vr-full' and config.get('overlay_vr_full_layout') == 'panels'


def _number(value: str) -> int:
    return int(value) if value.isdigit() else _NUMBER_WORDS[value]


def _numbers(match: re.Match) -> list[int]:
    return [_number(value) for value in match.groups() if value is not None]


def _strip_phrase(text: str, phrases) -> tuple[str, str | None]:
    for phrase, value in phrases:
        if text.endswith(' ' + phrase):
            return text[:-len(phrase) - 1].strip(), value
    return text, None


def _parse_edge_resize(verb: str, rest: str) -> tuple[str, dict] | None:
    """'agrandis le chat a droite', 'reduis les plans par le haut de deux cellules'; the bottom edge by default.
    Without a side or an amount, 'reduis le chat' minimizes it and 'agrandis le chat' restores it."""
    cells, direction, target = _parse_directed(rest)
    if target is None:
        return None
    if cells is None and direction is None and target[0] in MINIMIZABLE_VR_PANELS:
        return 'minimizeUIPanel', {'tab': target[0], 'minimized': verb in _SHRINK_VERBS}
    cells = cells or 1
    return 'resizeUIPanel', {'tab': target[0], 'direction': direction or 'down',
                             'cells': -cells if verb in _SHRINK_VERBS else cells}


def _parse_directed(rest: str) -> tuple[int | None, str | None, tuple[str, ...] | None]:
    """Panel, optional direction and optional cell count, in either order: 'le chat a droite de deux cases'."""
    cells = None
    amount = _AMOUNT_SUFFIX.search(rest)
    if amount:
        cells, rest = _numbers(amount)[0], rest[:amount.start()]
    rest, direction = _strip_phrase(rest, _DIRECTION_PHRASES)
    if not amount and (amount := _AMOUNT_SUFFIX.search(rest)):
        cells, rest = _numbers(amount)[0], rest[:amount.start()]
    return cells, direction, _resolve_panel(_panel_subject(rest))


def _parse_shift(rest: str) -> tuple[str, dict] | None:
    cells, direction, target = _parse_directed(rest)
    if direction is None or target is None:
        return None
    return 'shiftUIPanel', {'tab': target[0], 'direction': direction, 'cells': cells or 1}


def _parse_scroll(rest: str) -> tuple[str, dict] | None:
    """'defile la route commerciale vers le bas', 'defile vers le bas le chat', 'scroll down'."""
    rest, direction = _strip_phrase(rest, _SCROLL_DIRECTIONS)
    if direction is None:
        for phrase, value in _SCROLL_DIRECTIONS:
            if rest == phrase or rest.startswith(phrase + ' '):
                rest, direction = rest[len(phrase):].strip(), value
                break
    subject = _panel_subject(_strip_prefixes(rest, ('dans', 'in')))
    if not subject:
        return 'scrollUI', {'direction': direction or 'down'}
    target = _resolve_panel(subject)
    return ('scrollUI', {'direction': direction or 'down', 'tab': target[0]}) if target else None


def parse_vr_panel_command(user_input: str) -> tuple[str, dict] | None:
    """Recognise 'place the chat on the left', 'show the progress at the top right' or 'close the chat'."""
    text = _plain(user_input)
    if text in ('confirme le deplacement des panneaux', 'confirme le deplacement', 'confirm panel movement'):
        return 'confirmUIPanelLayout', {'confirm': True}
    if text in ('annule le deplacement des panneaux', 'annule le deplacement', 'cancel panel movement'):
        return 'confirmUIPanelLayout', {'confirm': False}
    if grid := _GRID_COMMAND.fullmatch(text):
        columns, rows = _numbers(grid)
        return 'setUIPanelGrid', {'columns': columns, 'rows': rows}
    if _LIST_COMMAND.fullmatch(text):
        return 'listUIPanels', {}
    if scroll := next((verb for verb in _SCROLL_VERBS if text == verb or text.startswith(verb + ' ')), None):
        return _parse_scroll(text[len(scroll):].strip())
    verb = next((verb for verb in (*_PLACE_VERBS, *_SHOW_VERBS, *_CLOSE_VERBS, *_HIDE_VERBS, *_SIZE_VERBS, *_SHIFT_VERBS,
                                   *_MINIMIZE_VERBS, *_RESTORE_VERBS)
                 if text == verb or text.startswith(verb + ' ')), None)
    if verb is None:
        return None
    rest = text[len(verb):].strip()
    if verb in (*_MINIMIZE_VERBS, *_RESTORE_VERBS):
        target = _resolve_panel(_panel_subject(rest))
        if target is None or target[0] not in MINIMIZABLE_VR_PANELS:
            return None
        return 'minimizeUIPanel', {'tab': target[0], 'minimized': verb in _MINIMIZE_VERBS}
    if verb in _SHIFT_VERBS:
        return _parse_shift(rest)
    # "deplace le chat d'une case a droite": a cell count makes a placement verb a shift.
    if verb in _PLACE_VERBS and (_AMOUNT_SUFFIX.search(rest) or _AMOUNT_SUFFIX.search(
            _strip_phrase(rest, _DIRECTION_PHRASES)[0])) and (shift := _parse_shift(rest)):
        return shift
    if verb in (*_CLOSE_VERBS, *_HIDE_VERBS):
        # "masque a la fenetre": speech recognition inserts "a".
        rest = _strip_prefixes(rest, ('a',)) if rest.startswith('a la ') else rest
        subject = _panel_subject(rest)
        if subject in _CLOSE_ALL or rest in _CLOSE_ALL:
            return 'setUIVisibility', {'visible': False}
        target = _resolve_panel(subject)
        action = 'closeUIPanel' if verb in _CLOSE_VERBS else 'hideUIPanel'
        return (action, {'tab': target[0]}) if target else None
    # Size and position may be spoken in either order: "en 2x3 dans la cellule 1,1" or "en haut a gauche en 2x3".
    dimensions, position = {}, {}
    while True:
        if not dimensions and (size := _SIZE_SUFFIX.search(rest)):
            columns, rows = _numbers(size)
            dimensions, rest = {'columns': columns, 'rows': rows}, rest[:size.start()]
        elif not dimensions and (single := _SINGLE_CELL_SUFFIX.search(rest)):
            dimensions, rest = {'columns': 1, 'rows': 1}, rest[:single.start()]
        elif not position and (cell := _CELL_SUFFIX.search(rest)):
            column, row = _numbers(cell)
            position, rest = {'column': column, 'row': row}, rest[:cell.start()]
        elif not position and verb not in _SIZE_VERBS and (slot := _strip_phrase(rest, _SLOT_PHRASES))[1]:
            rest, position = slot[0], {'slot': slot[1]}
        else:
            break
    if verb in _SIZE_VERBS and not dimensions:
        return _parse_edge_resize(verb, rest) if verb in (*_GROW_VERBS, *_SHRINK_VERBS) else None
    if not position and verb in _PLACE_VERBS:
        return None
    target = _resolve_panel(_panel_subject(rest))
    if target is None:
        return None
    arguments = {'tab': target[0], **({'submenu': target[1]} if len(target) > 1 else {}), **position, **dimensions}
    return 'showUI', arguments


def handle_ui_panel_result(message: dict) -> None:
    with _panel_lock:
        pending = _panel_requests.get(message.get('request_id'))
        if pending is None:
            log('warn', 'Ignoring an outdated VR panel result.')
            return
        pending[1].update(message)
        pending[0].set()


def _request_panel_layout(message: dict, allow_relocation: bool = False) -> Any:
    global _pending_panel_message
    if (message.get('panel') or {}).get('operation') != 'list':
        _pending_panel_message = None
    request_id = uuid.uuid4().hex
    event, result = threading.Event(), {}
    with _panel_lock:
        _panel_requests[request_id] = (event, result)
    try:
        send_message({**message, 'panel_request_id': request_id, 'allow_relocation': allow_relocation})
        if not event.wait(_section_timeout):
            raise TimeoutError('The UI did not confirm the panel layout. No success can be confirmed.')
        if result.get('success') is True:
            panel = message.get('panel') or {}
            if panel.get('operation') == 'list':
                return result
            hidden = [_panel_name(tab) for tab in result.get('hidden') or []]
            note = f" These panels were hidden, keeping their place and size: {', '.join(hidden)}." if hidden else ''
            if panel.get('operation') == 'grid':
                save_settings({'overlay_vr_panel_grid_columns': panel['columns'],
                               'overlay_vr_panel_grid_rows': panel['rows']})
                return f"VR panel grid set to {panel['columns']} columns and {panel['rows']} rows.{note}"
            return f'VR panel layout updated.{note}'
        if result.get('confirmation_required') is True and not allow_relocation:
            _pending_panel_message = (time.monotonic(), message)
            return (f"Nothing moved. {_readable_panels(result.get('error', 'Requested cells are occupied.'))} "
                    "Ask the Commander to say 'confirme le deplacement des panneaux' or 'annule le deplacement'.")
        raise ValueError(_readable_panels(result.get('error', 'The UI could not change the panel layout.')))
    finally:
        with _panel_lock:
            _panel_requests.pop(request_id, None)


def confirm_ui_panel_layout(obj, projected_states):
    global _pending_panel_message
    confirm = (obj or {}).get('confirm')
    if not isinstance(confirm, bool):
        raise ValueError('confirm must be a boolean.')
    pending, _pending_panel_message = _pending_panel_message, None
    if pending is None or time.monotonic() - pending[0] > 120 or not vr_panels_layout_active():
        raise ValueError('No current panel movement is awaiting confirmation. Repeat the placement request.')
    if not confirm:
        return 'Panel movement cancelled. Nothing moved.'
    return _request_panel_layout(pending[1], allow_relocation=True)


def _grid_number(obj, key: str, minimum: int = 1) -> int | None:
    value = (obj or {}).get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= MAX_VR_PANEL_GRID:
        raise ValueError(f'{key} must be an integer between {minimum} and {MAX_VR_PANEL_GRID}.')
    if not vr_panels_layout_active():
        raise ValueError('Cells are only available in the VR panels layout.')
    return value


def _panel_dimensions(obj) -> dict:
    return {key: value for key in ('columns', 'rows') if (value := _grid_number(obj, key)) is not None}


def _panel_position(obj, required: bool = False) -> dict:
    """Either a named slot, or a one-based target cell: column counted from the left, row from the top."""
    slot = (obj or {}).get('slot')
    cell = {key: value for key in ('column', 'row') if (value := _grid_number(obj, key)) is not None}
    if slot is not None and cell:
        raise ValueError('Give either slot or column/row, not both.')
    if slot is not None:
        if slot not in VR_PANEL_SLOTS:
            raise ValueError(f"Unknown slot '{slot}'. Expected one of: {', '.join(VR_PANEL_SLOTS)}.")
        return {'slot': slot}
    if cell and len(cell) != 2:
        raise ValueError('A target cell needs both column and row.')
    if required and not cell:
        raise ValueError('slot or column/row is required.')
    return cell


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
    for name in ('placeUIPanel', 'closeUIPanel', 'hideUIPanel', 'resizeUIPanel', 'shiftUIPanel', 'scrollUI'):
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

    message = {
        "type": "ui",
        "show": tab,
    }
    if submenu:
        message["submenu"] = submenu
    message.update(_panel_position(obj))
    message.update(_panel_dimensions(obj))
    if vr_panels_layout_active():
        return _request_panel_layout(message)
    send_message(message)

    return f"{_panel_name(tab).capitalize()}{f' ({submenu})' if submenu else ''} is now being displayed"


def set_ui_visibility(obj, projected_states):
    """Switch the full VR interface between its GUI and transient chat."""
    global _pending_panel_message
    _pending_panel_message = None
    visible = (obj or {}).get('visible')
    if not isinstance(visible, bool):
        raise ValueError("visible must be a boolean.")
    send_message({"type": "ui", "visible": visible})
    return "VR interface is now displayed" if visible else "VR interface hidden; transient chat remains available"


def place_ui_panel(obj, projected_states):
    """Move a streamlined VR panel to a slot or a target cell, opening it if needed."""
    tab = (obj or {}).get('tab')
    if not isinstance(tab, str) or not tab:
        raise ValueError("tab is required.")
    return _request_panel_layout({
        "type": "ui", "panel": {"operation": "place", "tab": tab, **_panel_position(obj, required=True)},
        **_panel_dimensions(obj),
    })


def resize_ui_panel(obj, projected_states):
    """Grow (positive cells) or shrink (negative cells) one side of a displayed VR panel."""
    tab, direction, cells = ((obj or {}).get(key) for key in ('tab', 'direction', 'cells'))
    if not isinstance(tab, str) or not tab:
        raise ValueError("tab is required.")
    if direction not in ('left', 'right', 'up', 'down'):
        raise ValueError("direction must be left, right, up or down.")
    if cells is None:
        cells = 1
    if isinstance(cells, bool) or not isinstance(cells, int) or cells == 0 or abs(cells) >= MAX_VR_PANEL_GRID:
        raise ValueError(f"cells must be a non-zero integer between -{MAX_VR_PANEL_GRID - 1} and {MAX_VR_PANEL_GRID - 1}.")
    return _request_panel_layout({
        "type": "ui", "panel": {"operation": "resize", "tab": tab, "direction": direction, "cells": cells},
    })


def shift_ui_panel(obj, projected_states):
    """Move a displayed VR panel by whole cells in one direction, keeping its size."""
    tab, direction, cells = ((obj or {}).get(key) for key in ('tab', 'direction', 'cells'))
    if not isinstance(tab, str) or not tab:
        raise ValueError("tab is required.")
    if direction not in ('left', 'right', 'up', 'down'):
        raise ValueError("direction must be left, right, up or down.")
    if cells is None:
        cells = 1
    if isinstance(cells, bool) or not isinstance(cells, int) or not 1 <= cells < MAX_VR_PANEL_GRID:
        raise ValueError(f"cells must be an integer between 1 and {MAX_VR_PANEL_GRID - 1}.")
    return _request_panel_layout({
        "type": "ui", "panel": {"operation": "shift", "tab": tab, "direction": direction, "cells": cells},
    })


def set_ui_panel_grid(obj, projected_states):
    """Change the number of columns and rows of the VR panels grid; saved once the UI applies it."""
    columns, rows = _grid_number(obj, 'columns'), _grid_number(obj, 'rows')
    if columns is None or rows is None:
        raise ValueError("columns and rows are required.")
    return _request_panel_layout({"type": "ui", "panel": {"operation": "grid", "columns": columns, "rows": rows}})


def close_ui_panel(obj, projected_states):
    """Close one streamlined VR panel; the others stay in place."""
    global _pending_panel_message
    _pending_panel_message = None
    tab = (obj or {}).get('tab')
    if not isinstance(tab, str) or not tab:
        raise ValueError("tab is required.")
    send_message({"type": "ui", "panel": {"operation": "close", "tab": tab}})
    return f"{_panel_name(tab)} panel closed"


def hide_ui_panel(obj, projected_states):
    """Hide one streamlined VR panel; it keeps its cells and size and no longer blocks other panels."""
    tab = (obj or {}).get('tab')
    if not isinstance(tab, str) or not tab:
        raise ValueError("tab is required.")
    _request_panel_layout({"type": "ui", "panel": {"operation": "hide", "tab": tab}})
    return f"{_panel_name(tab)} panel hidden; showing it again restores its place and size."


def minimize_ui_panel(obj, projected_states):
    """Minimize the chat VR panel to its last two messages without a frame, or restore its full size."""
    tab, minimized = ((obj or {}).get(key) for key in ('tab', 'minimized'))
    if tab not in MINIMIZABLE_VR_PANELS:
        raise ValueError("Only the chat panel can be minimized.")
    if not isinstance(minimized, bool):
        raise ValueError("minimized must be a boolean.")
    result = _request_panel_layout({"type": "ui", "panel": {"operation": "minimize", "tab": tab,
                                                            "minimized": minimized}})
    if not result.startswith('VR panel layout updated.'):
        return result
    note = result.removeprefix('VR panel layout updated.')
    return (f"{_panel_name(tab).capitalize()} minimized: only its last two messages are shown."
            if minimized else f"{_panel_name(tab).capitalize()} restored to its full size.") + note


_BUILTIN_PANEL_LABELS = {'chat': 'chat', 'status': 'statut', 'navigation': 'navigation', 'storage': 'stockage',
                         'station': 'station', 'tasks': 't\u00e2ches', 'logbook': 'journal', 'search': 'recherche',
                         'actions': 'actions'}


def _panel_labels() -> dict[str, str]:
    labels = dict(_BUILTIN_PANEL_LABELS)
    if plugin_manager is not None:
        for target, view in plugin_manager.get_ui_targets().items():
            names = _navigation_labels(plugin_manager, target, view['label'])
            labels[target] = names.get('fr') or names.get('en') or target
    return labels


def _panel_name(tab: str) -> str:
    return _panel_labels().get(tab, tab)


def _readable_panels(text: str) -> str:
    """Replace technical plugin panel ids (plugin:<uuid>:<view>) with their display names."""
    for tab, label in _panel_labels().items():
        if tab not in _BUILTIN_PANEL_LABELS:
            text = text.replace(tab, label)
    return text


def list_ui_panels(obj, projected_states):
    """Say which VR panels are shown or hidden, where, and which others can be opened."""
    result = _request_panel_layout({"type": "ui", "panel": {"operation": "list"}})
    labels = _panel_labels()
    panels = result.get('panels', [])

    def describe(panel):
        return (f"{labels.get(panel['tab'], panel['tab'])} (case {panel['column']},{panel['row']}, "
                f"{panel['columns']}x{panel['rows']})")

    shown = [describe(panel) for panel in panels if not panel.get('hidden')]
    hidden = [describe(panel) for panel in panels if panel.get('hidden')]
    used = {panel['tab'] for panel in panels}
    others = [label for tab, label in labels.items() if tab not in used]
    return ' '.join((
        f"Fen\u00eatres affich\u00e9es : {', '.join(shown)}." if shown else "Aucune fen\u00eatre affich\u00e9e.",
        f"Masqu\u00e9es : {', '.join(hidden)}." if hidden else '',
        f"Disponibles : {', '.join(others)}." if others else '',
    )).strip()


def scroll_ui(obj, projected_states):
    """Scroll the currently displayed UI tab, or a named VR panel."""
    direction: str = (obj or {}).get('direction', 'down')
    valid_directions = {"top", "up", "down", "bottom"}
    if direction not in valid_directions:
        raise Exception(f"Unknown scroll direction '{direction}'. Expected one of: {', '.join(sorted(valid_directions))}.")
    tab = (obj or {}).get('tab')
    if tab is not None and (not isinstance(tab, str) or not tab):
        raise ValueError("tab must be a panel name.")

    message = {"type": "ui", "scroll": direction}
    if tab and vr_panels_layout_active():
        panels = _request_panel_layout({"type": "ui", "panel": {"operation": "list"}}).get('panels') or []
        if not any(panel.get('tab') == tab and not panel.get('hidden') for panel in panels):
            raise ValueError(f"The {_panel_name(tab)} panel is not displayed; show it before scrolling it.")
        message["scroll_tab"] = tab
    send_message(message)
    return f"{_panel_name(tab).capitalize()} scrolled {direction}" if tab else f"Scrolled {direction}"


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
                "column": {"type": "integer", "minimum": 1, "maximum": MAX_VR_PANEL_GRID,
                           "description": "VR panels only: target cell X, counted from the left from 1. "
                                          "'cellule 3,1' means column 3, row 1. Use with row, never with slot."},
                "row": {"type": "integer", "minimum": 1, "maximum": MAX_VR_PANEL_GRID,
                        "description": "VR panels only: target cell Y, counted from the top from 1."},
                "columns": {"type": "integer", "minimum": 1, "maximum": MAX_VR_PANEL_GRID,
                            "description": "VR panels only: explicit width in cells ('2x3' is 2 wide), unchanged when omitted."},
                "rows": {"type": "integer", "minimum": 1, "maximum": MAX_VR_PANEL_GRID,
                         "description": "VR panels only: explicit height in cells ('2x3' is 3 high), unchanged when omitted."},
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
        "Move a COVAS:NEXT VR panel (chat, status, navigation, a plugin view, ...) to a position around the cockpit, "
        "for example 'place le chat a gauche', 'mets les ameliorations en haut a droite' or "
        "'place le chat en 2x3 dans la cellule 1,1' (2 cells wide, 3 high, upper-left corner in column 1, row 1). "
        "Give slot, or column and row. Opens it if needed. "
        "Instant; never use generate_overlay_ui to move COVAS:NEXT panels.",
        {"type": "object", "properties": {
            "tab": tab_schema,
            "slot": {"type": "string", "enum": list(VR_PANEL_SLOTS)},
            "column": {"type": "integer", "minimum": 1, "maximum": MAX_VR_PANEL_GRID,
                       "description": "Target cell X, counted from the left from 1."},
            "row": {"type": "integer", "minimum": 1, "maximum": MAX_VR_PANEL_GRID,
                    "description": "Target cell Y, counted from the top from 1."},
            "columns": {"type": "integer", "minimum": 1, "maximum": MAX_VR_PANEL_GRID},
            "rows": {"type": "integer", "minimum": 1, "maximum": MAX_VR_PANEL_GRID},
        }, "required": ["tab"]},
        place_ui_panel, 'ui', is_enabled=vr_panels_layout_active,
    )
    actionManager.registerAction(
        'resizeUIPanel',
        "Grow or shrink one side of a displayed COVAS:NEXT VR panel by whole cells; the opposite side stays put. "
        "'agrandis le chat a droite' is direction=right, cells=1; 'reduis les plans par le haut de deux cellules' "
        "is direction=up, cells=-2. Positive cells grow, negative cells shrink.",
        {"type": "object", "properties": {
            "tab": deepcopy(tab_schema),
            "direction": {"type": "string", "enum": ["left", "right", "up", "down"]},
            "cells": {"type": "integer", "minimum": 1 - MAX_VR_PANEL_GRID, "maximum": MAX_VR_PANEL_GRID - 1,
                      "description": "Non-zero; positive grows, negative shrinks. Defaults to 1."},
        }, "required": ["tab", "direction"]},
        resize_ui_panel, 'ui', is_enabled=vr_panels_layout_active,
    )
    actionManager.registerAction(
        'shiftUIPanel',
        "Move a displayed COVAS:NEXT VR panel by whole cells in one direction, keeping its size, for example "
        "'decale le chat a droite' (direction=right, cells=1) or 'deplace les plans de deux cases vers le bas'. "
        "To put a panel in a named area use placeUIPanel instead.",
        {"type": "object", "properties": {
            "tab": deepcopy(tab_schema),
            "direction": {"type": "string", "enum": ["left", "right", "up", "down"]},
            "cells": {"type": "integer", "minimum": 1, "maximum": MAX_VR_PANEL_GRID - 1,
                      "description": "Defaults to 1."},
        }, "required": ["tab", "direction"]},
        shift_ui_panel, 'ui', is_enabled=vr_panels_layout_active,
    )
    actionManager.registerAction(
        'setUIPanelGrid',
        f"Set how many columns and rows (1 to {MAX_VR_PANEL_GRID}) divide the COVAS:NEXT VR panels canvas, "
        "for example 'regle la grille a 4 colonnes et 3 lignes' or 'grille 6x4'. Open panels keep about the same "
        "size and relative position. The grid is saved.",
        {"type": "object", "properties": {
            "columns": {"type": "integer", "minimum": 1, "maximum": MAX_VR_PANEL_GRID},
            "rows": {"type": "integer", "minimum": 1, "maximum": MAX_VR_PANEL_GRID},
        }, "required": ["columns", "rows"]},
        set_ui_panel_grid, 'ui', is_enabled=vr_panels_layout_active,
    )
    actionManager.registerAction(
        'confirmUIPanelLayout',
        "Confirm or cancel the latest VR panel movement that conflicts with occupied cells. "
        "Never confirm unless the Commander explicitly agrees to moving the other panels; panels with no room left are hidden.",
        {"type": "object", "properties": {"confirm": {"type": "boolean"}}, "required": ["confirm"]},
        confirm_ui_panel_layout, 'ui', is_enabled=vr_panels_layout_active,
    )
    actionManager.registerAction(
        'closeUIPanel',
        "Close one COVAS:NEXT VR panel and forget its place, for example 'ferme le chat' or 'ferme la fenetre des plans'; "
        "the other panels stay. To hide every panel use setUIVisibility. "
        "Never use generate_overlay_ui to close COVAS:NEXT panels.",
        {"type": "object", "properties": {"tab": deepcopy(tab_schema)}, "required": ["tab"]},
        close_ui_panel, 'ui', is_enabled=vr_panels_layout_active,
    )
    actionManager.registerAction(
        'hideUIPanel',
        "Hide one COVAS:NEXT VR panel but keep its place and size, for example 'masque les plans du vaisseau' or "
        "'enleve le chat'. A hidden panel never blocks other panels; showing it again with showUI hides the visible "
        "panels covering its cells, so two panels can share cells and appear one at a time.",
        {"type": "object", "properties": {"tab": deepcopy(tab_schema)}, "required": ["tab"]},
        hide_ui_panel, 'ui', is_enabled=vr_panels_layout_active,
    )
    actionManager.registerAction(
        'listUIPanels',
        "Tell which COVAS:NEXT VR panels are shown or hidden, in which cells and at which size, and which other "
        "panels can be opened, for example 'quelles sont les fenetres affichees'.",
        {"type": "object", "properties": {}},
        list_ui_panels, 'ui', is_enabled=vr_panels_layout_active,
    )
    actionManager.registerAction(
        'minimizeUIPanel',
        "Minimize the COVAS:NEXT VR chat panel to a discreet, borderless preview of its last two messages "
        "('reduis le chat', 'minimise le chat'), or restore its full size ('agrandis le chat', 'restaure le chat'). "
        "It keeps its cells; showing the chat with showUI also restores it. Only the chat can be minimized.",
        {"type": "object", "properties": {
            "tab": {"type": "string", "enum": list(MINIMIZABLE_VR_PANELS)},
            "minimized": {"type": "boolean", "description": "True to minimize, false to restore the full size."},
        }, "required": ["tab", "minimized"]},
        minimize_ui_panel, 'ui', is_enabled=vr_panels_layout_active,
    )
    actionManager.registerAction(
        'scrollUI',
        "Scroll the currently displayed COVAS interface up or down, or jump to the top or bottom. "
        "With VR panels, give tab to scroll a named panel, for example 'defile la route commerciale vers le bas'.",
        {
            "type": "object",
            "properties": {
                "direction": {
                    "type": "string",
                    "description": "Where to scroll the current tab",
                    "enum": ["top", "up", "down", "bottom"],
                },
                "tab": {**deepcopy(tab_schema), "description": "VR panel to scroll, using the same tab names as showUI. "
                        "Omit to scroll the focused panel or the current tab."},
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
