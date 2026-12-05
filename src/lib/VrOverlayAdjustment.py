import math
import re
import threading
import unicodedata
import uuid
from time import monotonic
from typing import Any, Callable, Mapping

from .Logger import log


POSITION_LIMITS = {
    "overlay_vr_horizontal_offset": (-2, 2),
    "overlay_vr_vertical_offset": (-1.5, 1.5),
    "overlay_vr_distance_offset": (-1.5, 1.5),
    "overlay_vr_tilt_degrees": (-90, 90),
    "overlay_vr_yaw_degrees": (-90, 90),
}
PROFILE_LIMITS = {
    **POSITION_LIMITS,
    "overlay_vr_size_meters": (0.1, 3),
    # Window height divided by its width; the offscreen page is resized to match.
    "overlay_vr_aspect": (0.1, 2),
    "overlay_vr_curvature": (0, 0.5),
    "overlay_vr_gaze_reduction_factor": (1, math.inf),
    "overlay_vr_gaze_reduced_opacity": (0.1, 1),
}
PROFILE_DEFAULTS = {
    **dict.fromkeys(POSITION_LIMITS, 0.0),
    "overlay_vr_size_meters": 0.9,
    "overlay_vr_aspect": 0.5625,
    "overlay_vr_curvature": 0.0,
    "overlay_vr_gaze_reduction_factor": 1.0,
    "overlay_vr_gaze_reduced_opacity": 0.25,
}
# The streamlined panels share one wide canvas whose fixed slots surround the cockpit view.
PANEL_PROFILE_DEFAULTS = {**PROFILE_DEFAULTS, "overlay_vr_size_meters": 2.4}
PANEL_CANVAS_SCALE = 2.4 / 0.9


PLANAR_WINDOW_SHIFT = (0.5, (720 / 1280) / 2)


def planar_to_spherical(values: Mapping[str, Any], shift: tuple[float, float] = PLANAR_WINDOW_SHIFT) -> dict[str, Any]:
    """Convert a legacy planar world placement to the eye-centred spherical model, keeping its pose."""
    def number(key: str) -> float:
        value = values.get(key, 0.0)
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0

    def clamp(key: str, value: float) -> float:
        low, high = POSITION_LIMITS[key]
        return round(min(high, max(low, value)), 4)

    x = number("overlay_vr_horizontal_offset") - shift[0]
    y = number("overlay_vr_vertical_offset") - shift[1]
    z = -max(0.1, 2 + number("overlay_vr_distance_offset"))
    radius = math.sqrt(x * x + y * y + z * z)
    azimuth = math.atan2(-x, -z)
    elevation = math.atan2(y, math.hypot(x, z))
    return {
        **values,
        "overlay_vr_horizontal_offset": clamp("overlay_vr_horizontal_offset", -azimuth * radius),
        "overlay_vr_vertical_offset": clamp("overlay_vr_vertical_offset", elevation * radius),
        "overlay_vr_distance_offset": clamp("overlay_vr_distance_offset", radius - 2),
        "overlay_vr_tilt_degrees": clamp("overlay_vr_tilt_degrees", number("overlay_vr_tilt_degrees") - math.degrees(elevation)),
        "overlay_vr_yaw_degrees": clamp("overlay_vr_yaw_degrees", number("overlay_vr_yaw_degrees") - math.degrees(azimuth)),
    }


def migrate_to_spherical_placement(data: dict[str, Any]) -> None:
    """Convert world-locked VR placements saved before the spherical model, exactly once."""
    if data.get("overlay_vr_placement_model") == "spherical":
        return
    if data.get("overlay_mode") == "vr-full" or data.get("overlay_vr_anchor") == "world":
        data.update(planar_to_spherical(data))
    for prefix, shift in (("overlay_vr_full", PLANAR_WINDOW_SHIFT), ("overlay_vr_panel", (0.0, 0.0))):
        last = data.get(f"{prefix}_last")
        if isinstance(last, dict) and last:
            data[f"{prefix}_last"] = planar_to_spherical(last, shift)
        profiles = data.get(f"{prefix}_profiles")
        if isinstance(profiles, dict):
            data[f"{prefix}_profiles"] = {
                key: planar_to_spherical(profile, shift) if isinstance(profile, dict) else profile
                for key, profile in profiles.items()
            }
    data["overlay_vr_placement_model"] = "spherical"


def migrate_panel_canvas(data: dict[str, Any]) -> None:
    """Widen saved panel sizes once, from the former single central card to the slotted canvas."""
    if data.get("overlay_vr_panel_canvas") == "wide":
        return
    low, high = PROFILE_LIMITS["overlay_vr_size_meters"]

    def widen(profile: Any) -> Any:
        size = profile.get("overlay_vr_size_meters") if isinstance(profile, dict) else None
        if isinstance(size, (int, float)) and not isinstance(size, bool):
            return {**profile, "overlay_vr_size_meters": round(min(high, max(low, size * PANEL_CANVAS_SCALE)), 4)}
        return profile

    if "overlay_vr_panel_last" in data:
        data["overlay_vr_panel_last"] = widen(data["overlay_vr_panel_last"])
    if isinstance(data.get("overlay_vr_panel_profiles"), dict):
        data["overlay_vr_panel_profiles"] = {key: widen(value) for key, value in data["overlay_vr_panel_profiles"].items()}
    data["overlay_vr_panel_canvas"] = "wide"


def validate_profile(values: Any) -> dict[str, float]:
    if not isinstance(values, dict) or set(values) != set(PROFILE_LIMITS) or any(
        isinstance(values[key], bool) or not isinstance(values[key], (int, float))
        or not math.isfinite(values[key]) or not low <= values[key] <= high
        for key, (low, high) in PROFILE_LIMITS.items()
    ):
        raise ValueError("Invalid VR ship profile.")
    return dict(values)


def ship_profile_key(ship: Mapping[str, Any]) -> str | None:
    size = ship.get("LandingPadSize")
    if size in ("S", "M", "L"):
        return f"size:{size}"
    ship_type = ship.get("Type")
    if isinstance(ship_type, str) and ship_type.casefold() not in ("", "unknown"):
        return f"type:{ship_type.casefold()}"
    return None


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = text.replace("\u2019", "'")
    text = re.sub(r"[\u00ab\u00bb\u201c\u201d\"]", " ", text)
    # Drop STT punctuation but keep decimal commas such as "0,5".
    text = re.sub(r"(?<!\d),|,(?!\d)|[;:!?]", " ", text)
    return re.sub(r"\s+", " ", text).strip().strip(".").strip()


def normalize_command(text: str, assistant_name: str = "") -> str:
    text = normalize(text)
    if assistant_name:
        name = normalize(assistant_name)
        name_pattern = r"simon(?:e|ne)?" if name == "simone" else re.escape(name)
        text = re.sub(
            rf"^(?:(?:hey|ok(?:ay)?|dis|salut|bonjour)[,;:\s]+)?{name_pattern}[,.;:!?\s]+",
            "", text, count=1,
        )
    text = re.sub(r"\b(?:[ck]ovacs?)\b", "covas", text)
    text = re.sub(r"\boverlaid\b", "overlay", text)
    text = re.sub(r"^(?:s'il te plait|please)[,:\s]+|[,:\s]+(?:s'il te plait|please)$", "", text)
    return re.sub(
        r"^(?:(?:on )?vas?|allons|je vais|il faut|on peut|je veux|je voudrais|j'aimerais|tu peux|peux[- ]tu|pourrais[- ]tu|"
        r"can you|could you|let's)\s+", "", text,
    )


def is_adjustment_request(text: str, assistant_name: str = "") -> bool:
    return bool(re.fullmatch(
        r"(?:ajuste|ajutse|ajuster|regle|regler|adjust|set up) "
        r"(?:(?:la |the )?position (?:de |of )?)?"
        r"(?:(?:la|le|the) |l')?"
        r"(?:(?:fenetre|gui|interface|window)(?: (?:de |d'|of )?(?:l')?overlay)?|overlay)"
        r"(?: vr)?(?: (?:de |of )?covas(?:\s*[: -]?\s*next)?)?",
        normalize_command(text, assistant_name),
    ))


def is_recenter_request(text: str) -> bool:
    return bool(re.fullmatch(
        r"(?:(?:reinitialise[rz]?|(?:re)?centre[rz]?) la vue(?: vr)?"
        r"|(?:reset|(?:re)?center|(?:re)?centre) (?:the )?(?:vr )?view)",
        text,
    ))


def parse_increment(text: str, rotation: bool) -> float:
    text = re.sub(r"^(?:de|by|of)\s+", "", text).strip()
    if not text:
        return 5.0 if rotation else 0.05
    units = r"(?:degres?|degrees?|\u00b0)" if rotation else r"(?:centimetres?|centimeters?|cm|metres?|meters?|m)"
    match = re.fullmatch(rf"(.+?)\s*({units})?", text)
    if not match:
        raise ValueError("Invalid increment.")
    number, unit = match.groups()
    number = number.strip().replace(",", ".").replace("\u2212", "-")
    number = re.sub(r"^(?:moins|minus)\s+", "-", number)
    number = re.sub(r"^(?:plus|positive)\s+", "+", number)
    words = {
        "zero": 0, "un": 1, "une": 1, "one": 1, "deux": 2, "two": 2, "trois": 3, "three": 3,
        "quatre": 4, "four": 4, "cinq": 5, "five": 5, "six": 6, "sept": 7, "seven": 7,
        "huit": 8, "eight": 8, "neuf": 9, "nine": 9, "dix": 10, "ten": 10,
        "onze": 11, "eleven": 11, "douze": 12, "twelve": 12, "treize": 13, "thirteen": 13,
        "quatorze": 14, "fourteen": 14, "quinze": 15, "fifteen": 15, "seize": 16, "sixteen": 16,
        "vingt": 20, "twenty": 20, "trente": 30, "thirty": 30, "quarante": 40, "forty": 40,
        "cinquante": 50, "fifty": 50, "soixante": 60, "sixty": 60, "ninety": 90,
    }

    def numeric(part: str) -> str:
        return str(words[part]) if part in words else part

    sign = ""
    if number.startswith(("-", "+")):
        sign, number = number[0], number[1:].strip()
    decimals = re.split(r"\s+(?:virgule|point)\s+", number)
    number = sign + ".".join(numeric(part) for part in decimals)
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", number):
        raise ValueError("Use a number in metres, centimetres or degrees.")
    value = float(number)
    if not math.isfinite(value) or value == 0:
        raise ValueError("Use a finite, non-zero increment.")
    if unit and unit.startswith(("cent", "cm")):
        value /= 100
    return value


def parse_movement(text: str) -> tuple[str, float]:
    text = normalize(text)
    directions = (
        (r"(?:plus haut|up|higher)", "vertical", 1),
        (r"(?:plus bas|down|lower)", "vertical", -1),
        (r"(?:a gauche|gauche|left)", "horizontal", -1),
        (r"(?:a droite|droite|right)", "horizontal", 1),
        (r"(?:plus pres|plus proche|rapproche|closer|nearer)", "distance", -1),
        (r"(?:plus loin|eloigne|farther|further)", "distance", 1),
        (r"(?:rotation (?:sur |autour de )?(?:l'axe |axe )?horizontal|pitch)", "pitch", 1),
        (r"(?:rotation (?:sur |autour de )?(?:l'axe |axe )?vertical|yaw)", "yaw", 1),
    )
    for pattern, axis, sign in directions:
        match = re.fullmatch(rf"{pattern}(?:\s+(.+))?", text)
        if match:
            return axis, sign * parse_increment(match[1] or "", axis in ("pitch", "yaw"))
    raise ValueError("Unknown VR placement command.")


def reduction_request(text: str) -> str | None:
    match = re.fullmatch(
        r"(?:(?:(?:regle|mets|fixe) )?(?:le )?facteur de (?:reduction|zoom)"
        r"(?: de (?:la )?fenetre)?(?: (?:a|sur))?"
        r"|reduis (?:la )?fenetre (?:d'un |par un |par le )facteur(?: de)?"
        r"|(?:set )?(?:the )?(?:window )?(?:area )?(?:reduction|zoom) factor(?: to)?)"
        r"(?:\s+(.*))?",
        normalize(text),
    )
    return (match[1] or "") if match else None


def opacity_request(text: str) -> tuple[bool, str] | None:
    """Return (is_transparency, value text) for a reduced-window opacity command."""
    match = re.fullmatch(
        r"(?:(?:(?:regle|mets|fixe) )?(?:l'|la )?(opacite|transparence)"
        r"(?: (?:reduite|minimale|en miniature|de la miniature))?"
        r"(?: de (?:la )?fenetre(?: (?:reduite|miniaturisee|en miniature))?)?(?: (?:a|sur))?"
        r"|(?:set )?(?:the )?(?:(?:reduced|minimized) )?(?:window )?(?:(?:reduced|minimized) )?"
        r"(opacity|transparency)(?: to)?)"
        r"(?:\s+(.*))?",
        normalize(text),
    )
    if not match:
        return None
    return (match[1] or match[2]).startswith("transparen"), match[3] or ""


def parse_percent(text: str) -> float:
    text = re.sub(r"\s*(?:%|pour ?cents?|percent|per cent)$", "", text.strip())
    if re.search(r"\b(?:degres?|degrees?|metres?|meters?|centimetres?|centimeters?|cm|m)\b|\u00b0", text):
        raise ValueError("Use a percentage.")
    if re.fullmatch(r"(?:de |of )?(?:0|zero)", text):
        return 0.0
    return parse_increment(text, True)


def appearance_request(text: str) -> tuple[str, str] | None:
    match = re.fullmatch(
        r"(?:(?:(?:regle|mets|fixe) )?(?:la )?(taille|courbure)(?: de (?:la )?fenetre)?(?: a)?"
        r"|(?:set )?(?:the )?(?:window )?(size|curvature)(?: to)?)\s+(.+)",
        text,
    )
    if not match:
        return None
    return ("size" if (match[1] or match[2]) in ("taille", "size") else "curvature", match[3])


_RESIZE_DIRECTIONS = (
    (r"(?:(?:vers |par )?le |en )?haut|up(?:wards)?", "up"),
    (r"(?:(?:vers |par )?le |en )?bas|down(?:wards)?", "down"),
    (r"(?:(?:vers |par |sur )?la |a )?gauche|(?:to the |on the )?left", "left"),
    (r"(?:(?:vers |par |sur )?la |a )?droite|(?:to the |on the )?right", "right"),
    (r"verticalement|en hauteur|vertically|in height", "vertical"),
    (r"horizontalement|en largeur|horizontally|in width", "horizontal"),
)


def resize_request(text: str) -> tuple[int, str, str] | None:
    """Return (+1 grow / -1 shrink, direction, amount text) for a directional window resize."""
    text = normalize(text)
    verb = re.match(
        r"(?:(agrandi[rst]?|et ?tend(?:s|re)?|etend(?:s|re)?|elargi[rst]?|allonge[rz]?|grandi[rst]?|grow|enlarge|extend|expand|widen|stretch)"
        r"|(redui[rst]?|reduire|retreci[rst]?|raccourci[rst]?|diminue[rz]?|shrink|reduce))(?:\s+|$)"
        r"(?:(?:la |l')?(?:fenetre|overlay|interface)(?: vr)?(?:\s+|$)|(?:the )?(?:window|overlay)(?:\s+|$))?",
        text,
    )
    if not verb:
        return None
    rest = text[verb.end():]
    amount = r"(?:(?:de|by|of)\s+(?P<amount>.+?))"
    for pattern, direction in _RESIZE_DIRECTIONS:
        match = (re.fullmatch(rf"(?:{pattern})(?:\s+{amount})?", rest)
                 or re.fullmatch(rf"{amount}\s+(?:{pattern})", rest))
        if match:
            return (1 if verb[1] else -1), direction, match["amount"] or ""
    # Without a direction, the whole window scales around its centre and keeps its proportions.
    if match := re.fullmatch(rf"{amount}?", rest):
        return (1 if verb[1] else -1), "both", match["amount"] or ""
    return None


def resize_dimensions(settings: Mapping[str, float], sign: int, direction: str, amount_text: str) -> dict[str, float]:
    """Resize one side of the window, keeping the opposite edge fixed, or both sides for an axis."""
    width = settings["overlay_vr_size_meters"]
    height = width * settings["overlay_vr_aspect"]
    horizontal = direction in ("left", "right", "horizontal", "both")
    if not amount_text:
        delta = 0.1
    elif re.search(r"(?:%|pour ?cents?|percent|per cent)$", amount_text):
        delta = parse_percent(amount_text) / 100 * (width if horizontal else height)
    else:
        delta = parse_increment(amount_text, False)
    if delta <= 0:
        raise ValueError("Use a positive amount.")
    delta *= sign
    if direction == "both":
        # A centimetre amount applies to the width; the height follows to keep the aspect.
        size = round(width + delta, 4)
        validate_profile({**settings, "overlay_vr_size_meters": size})
        return {"overlay_vr_size_meters": size, "overlay_vr_aspect": settings["overlay_vr_aspect"],
                "horizontal": 0.0, "vertical": 0.0}
    shift = {"right": 1, "up": 1, "left": -1, "down": -1}.get(direction, 0) * delta / 2
    if horizontal:
        width += delta
        offset = ("overlay_vr_horizontal_offset", shift)
    else:
        height += delta
        offset = ("overlay_vr_vertical_offset", shift)
    if width <= 0 or height <= 0:
        raise ValueError("The window would vanish.")
    result = {
        "overlay_vr_size_meters": round(width, 4),
        "overlay_vr_aspect": round(height / width, 4),
        offset[0]: round(settings[offset[0]] + offset[1], 4),
    }
    validate_profile({**settings, **result})
    return {**result, "horizontal": (round(shift, 4) if horizontal else 0.0) + 0.0, "vertical": (0.0 if horizontal else round(shift, 4)) + 0.0}


class VrOverlayAdjustment:
    def __init__(
        self, *, get_config: Callable[[], Mapping[str, Any]], save: Callable[[dict[str, Any]], None],
        emit: Callable[[dict[str, Any]], None], reply: Callable[[str, bool], None],
        recenter: Callable[[], bool],
        busy: Callable[[], bool], clock: Callable[[], float] = monotonic,
        assistant_name: str = "",
    ):
        self.get_config = get_config
        self.save = save
        self.emit = emit
        self.reply = reply
        self.recenter = recenter
        self.busy = busy
        self.clock = clock
        self.assistant_name = assistant_name
        self.active = False
        self.pending: tuple[str, str, float] | None = None
        self.draft: dict[str, float] = {}
        self.original: dict[str, float] = {}
        self.saved = False
        self.session_id = ""
        self.french = True
        # Speech recognition may split "deplace le chat en colonne" / "4 2"; the halves are joined once.
        self.unrecognized: tuple[float, str] | None = None
        self.panel_command: str | None = None
        self.lock = threading.RLock()
        self.ship_key: str | None = None
        self.applied_ship_key: str | None = None
        self.profile_pending: tuple[str | None, dict[str, float]] | None = None
        self.profile_dirty = False
        self.runtime_profile: dict[str, float] | None = None

    def settings(self) -> dict[str, float]:
        config = self.get_config()
        values = self.profile_defaults()
        if config.get("overlay_mode") == "vr-full":
            values.update(config.get(f"{self.profile_prefix()}_last", {}))
            if self.runtime_profile is not None:
                values.update(self.runtime_profile)
        return validate_profile(values)

    def profile_prefix(self) -> str:
        return "overlay_vr_panel" if self.get_config().get("overlay_vr_full_layout") == "panels" else "overlay_vr_full"

    def profile_defaults(self) -> dict[str, float]:
        if self.profile_prefix() == "overlay_vr_panel":
            return dict(PANEL_PROFILE_DEFAULTS)
        config = self.get_config()
        return {key: config.get(key, default) for key, default in PROFILE_DEFAULTS.items()}

    def update_ship(self, ship: Mapping[str, Any], *, force: bool = False) -> None:
        with self.lock:
            if self.get_config().get("overlay_mode") != "vr-full":
                return
            key = ship_profile_key(ship)
            if key != self.ship_key or force:
                if key != self.ship_key and self.active:
                    self.say("Vaisseau chang\u00e9. Termine ou annule le r\u00e9glage actuel pour charger le nouveau profil VR.", "Ship changed. Finish or cancel the current adjustment to load the new VR profile.")
                self.ship_key = key
                self.profile_dirty = True
            self.sync_profile()

    def sync_profile(self) -> None:
        if not self.profile_dirty or self.pending or self.active:
            return
        self.profile_dirty = False
        config = self.get_config()
        prefix = self.profile_prefix()
        values = self.profile_defaults()
        values.update(config.get(f"{prefix}_last", {}))
        values.update(config.get(f"{prefix}_profiles", {}).get(self.ship_key, {}))
        try:
            profile = validate_profile(values)
        except ValueError as error:
            self.say(f"Profil VR invalide : {error}", f"Invalid VR profile: {error}", True)
            return
        self.profile_pending = (self.ship_key, profile)
        self.request("apply_profile", config=profile)

    def persist(self, values: dict[str, float]) -> None:
        if self.get_config().get("overlay_mode") != "vr-full":
            self.save(values)
            return
        profile = validate_profile({**self.settings(), **values})
        prefix = self.profile_prefix()
        profiles = dict(self.get_config().get(f"{prefix}_profiles", {}))
        if self.applied_ship_key is not None:
            profiles[self.applied_ship_key] = profile
        self.save({f"{prefix}_profiles": profiles, f"{prefix}_last": profile})
        self.runtime_profile = profile

    def say(self, french: str, english: str, error: bool = False) -> None:
        message = french if self.french else english
        if error:
            log("error", message)
        self.reply(message, error)

    def request(self, operation: str, **values: Any) -> None:
        request_id = uuid.uuid4().hex
        self.pending = (request_id, operation, self.clock())
        self.emit({"type": "vr_placement_request", "request_id": request_id, "session_id": self.session_id, "operation": operation, **values})

    def publish(self) -> None:
        values = {**self.settings(), **(self.draft if self.active else {})}
        self.emit({"type": "vr_placement_state", "active": self.active, "config": values})

    def request_recenter(self, command: str) -> str:
        with self.lock:
            if not is_recenter_request(normalize_command(command, self.assistant_name)):
                raise ValueError("VR recentering requires an explicit command such as 'recenter the VR view'; game events and window-focus requests cannot recenter VR.")
            config = self.get_config()
            if not config.get("game_actions_var") or config.get("allowed_actions", {}).get("recenterVRView") is not True:
                raise ValueError("Enable game actions and recenterVRView to recenter the view.")
            if self.pending:
                raise RuntimeError("The previous VR request is still pending.")
            self.request("recenter")
            return "Coordinated VR recenter requested. Await the completion message; this is not a confirmation of success."

    def handle_input(self, text: str) -> bool:
        with self.lock:
            text = normalize_command(text, self.assistant_name)
            if is_recenter_request(text):
                self.french = text.startswith(("reinitialis", "recentre la"))
                config = self.get_config()
                if not config.get("game_actions_var") or config.get("allowed_actions", {}).get("recenterVRView") is not True:
                    self.say("Active les actions de jeu et l'action recenterVRView pour recentrer la vue.", "Enable game actions and recenterVRView to recenter the view.", True)
                elif self.pending or self.busy():
                    self.say("Attends la fin de l'action en cours, puis redemande le recentrage.", "Wait for the current action to finish, then request recentering again.", True)
                else:
                    try:
                        self.request_recenter(text)
                    except Exception as error:
                        self.say(f"Recentrage VR impossible : {error}", f"Cannot recenter the VR view: {error}", True)
                return True
            start = is_adjustment_request(text)
            factor_text = reduction_request(text)
            opacity_command = opacity_request(text)
            appearance = appearance_request(text)
            if not self.active and not start and factor_text is None and opacity_command is None and appearance is None:
                return False
            if self.pending:
                self.say("Le r\u00e9glage pr\u00e9c\u00e9dent est encore en cours.", "The previous adjustment is still pending.", True)
                return True
            if not self.active:
                self.french = not normalize(text).startswith((
                    "adjust", "set ", "reduction ", "zoom ", "area ", "window ", "the ",
                    "opacity", "transparency", "reduced ", "minimized ",
                ))
                if self.get_config().get("overlay_mode") != "vr-full":
                    self.say(
                        "Le r\u00e9glage en jeu n'est disponible qu'en mode VR Overlay / Fen\u00eatre compl\u00e8te.",
                        "In-game adjustment is only available in VR Overlay / Full Window mode.", True,
                    )
                    return True
                if not self.get_config().get("ui_actions_var", False):
                    self.say("Active les actions UI pour r\u00e9gler la fen\u00eatre.", "Enable UI actions to adjust the window.", True)
                    return True
                if self.busy():
                    self.say("Attends la fin de l'action en cours, puis redemande le r\u00e9glage.", "Wait for the current action to finish, then request adjustment again.", True)
                    return True
            if appearance is not None:
                field, value_text = appearance
                try:
                    settings = self.settings()
                    if field == "size":
                        value = parse_increment(value_text, False)
                        settings["overlay_vr_size_meters"] = value
                    else:
                        value = 0 if re.fullmatch(r"(?:zero|0)(?:\s*(?:degres?|degrees?|\u00b0))?", value_text) else parse_increment(value_text, True)
                        settings["overlay_vr_curvature"] = value / 360
                    validate_profile(settings)
                except ValueError:
                    self.say("Indique une taille entre 0,1 et 3 m\u00e8tres ou une courbure entre z\u00e9ro et 180 degr\u00e9s.", "Specify a size between 0.1 and 3 metres or a curvature between zero and 180 degrees.", True)
                else:
                    self.request("set_appearance", size=settings["overlay_vr_size_meters"], curvature=settings["overlay_vr_curvature"])
                return True
            if factor_text is not None:
                try:
                    if not factor_text or re.search(r"\b(?:degres?|degrees?)\b", factor_text):
                        raise ValueError("Missing or invalid factor.")
                    factor = parse_increment(factor_text, True)
                    if factor < 1:
                        raise ValueError("The factor must be at least 1.")
                except ValueError:
                    self.say("Indique un facteur de r\u00e9duction de surface sup\u00e9rieur ou \u00e9gal \u00e0 un, par exemple cinq.", "Specify an area reduction factor of at least one, for example five.", True)
                else:
                    self.request("set_reduction", factor=factor)
                return True
            if opacity_command is not None:
                transparency, value_text = opacity_command
                try:
                    if not value_text:
                        raise ValueError("Missing percentage.")
                    percent = parse_percent(value_text)
                    opacity = round((100 - percent if transparency else percent) / 100, 4)
                    if not 0.1 <= opacity <= 1:
                        raise ValueError("Opacity out of range.")
                except ValueError:
                    self.say(
                        "Indique une opacit\u00e9 r\u00e9duite entre dix et cent pour cent, par exemple opacit\u00e9 \u00e0 vingt-cinq pour cent, "
                        "ou une transparence entre z\u00e9ro et quatre-vingt-dix pour cent.",
                        "Specify a reduced opacity between ten and one hundred percent, for example set opacity to 25 percent, "
                        "or a transparency between zero and ninety percent.", True,
                    )
                else:
                    self.request("set_opacity", opacity=opacity)
                return True
            if start and not self.active:
                self.active = True
                self.session_id = uuid.uuid4().hex
                self.original = {key: self.settings()[key] for key in POSITION_LIMITS}
                self.saved = False
                self.request("begin")
                return True
            command = normalize(text)
            previous, self.unrecognized = self.unrecognized, None
            if command in ("annuler", "annule", "annuler la position", "cancel", "cancel adjustment"):
                self.request("cancel")
            elif command in ("valider", "valide", "valider la position", "valide la position", "validate position", "confirm position", "save position",
                             "enregistre", "enregistrer", "enregistre la position", "enregistre la fenetre", "enregistre le reglage",
                             "enregistre les reglages", "sauvegarde", "sauvegarde la position", "sauvegarde les reglages",
                             "valide les reglages", "valide le reglage", "valide la fenetre", "save settings"):
                self.request("finish" if self.saved else "commit")
            elif self.saved:
                self.say("La position est enregistr\u00e9e. Dis valider la position pour terminer, ou annuler.", "The position is saved. Say confirm position to finish, or cancel.", True)
            elif (resize := resize_request(text)) is not None:
                try:
                    dimensions = resize_dimensions({**self.settings(), **self.draft}, *resize)
                except ValueError:
                    self.say(
                        "Redimensionnement impossible : la largeur doit rester entre 0,1 et 3 m\u00e8tres, la hauteur entre un dixi\u00e8me et deux fois la largeur, "
                        "et la fen\u00eatre dans la zone de placement. Pr\u00e9cise une valeur en centim\u00e8tres ou en pour cent.",
                        "Cannot resize: the width must stay between 0.1 and 3 metres, the height between a tenth and twice the width, "
                        "and the window inside the placement area. Give a value in centimetres or percent.", True,
                    )
                else:
                    self.request(
                        "set_dimensions", size=dimensions["overlay_vr_size_meters"], aspect=dimensions["overlay_vr_aspect"],
                        horizontal=dimensions["horizontal"], vertical=dimensions["vertical"],
                    )
            else:
                try:
                    axis, delta = parse_movement(text)
                except ValueError:
                    # Panel commands (grid, placement, size) still work while the canvas is being adjusted.
                    from .actions.actions_ui import parse_vr_panel_command
                    if parse_vr_panel_command(text) is not None:
                        self.panel_command = text
                        return False
                    joined = f"{previous[1]} {text}" if previous and self.clock() - previous[0] <= 15 else None
                    if joined and parse_vr_panel_command(joined) is not None:
                        self.panel_command = joined
                        return False
                    self.unrecognized = (self.clock(), text)
                    self.say(
                        f"Commande non reconnue\u00a0: \u00ab\u00a0{text}\u00a0\u00bb. Dis plus haut, plus bas, \u00e0 gauche, \u00e0 droite, plus pr\u00e8s, plus loin, "
                        "rotation sur l'axe horizontal ou vertical, avec une valeur optionnelle en m\u00e8tres ou degr\u00e9s. "
                        "Tu peux aussi dire facteur de r\u00e9duction \u00e0 cinq, opacit\u00e9 \u00e0 vingt-cinq pour cent ou agrandis ou \u00e9tends la fen\u00eatre vers le haut de dix centim\u00e8tres. "
                        "Termine par valider la position ou annuler.",
                        f"Unknown command: \"{text}\". Say up, down, left, right, closer, farther, pitch or yaw, optionally with metres or degrees. "
                        "You can also say set reduction factor to five, set opacity to 25 percent or grow the window up by ten centimetres. "
                        "Finish with confirm position or cancel.", True,
                    )
                else:
                    self.request("move", axis=axis, delta=delta)
            return True

    def handle_result(self, message: dict[str, Any]) -> None:
        with self.lock:
            if not self.pending or message.get("request_id") != self.pending[0]:
                log("warn", "Ignoring an outdated VR placement result.")
                return
            operation = self.pending[1]
            self.pending = None
            if operation == "apply_profile":
                requested = self.profile_pending
                self.profile_pending = None
                try:
                    if message.get("success") is not True:
                        raise ValueError(str(message.get("error", "VR runtime rejected the ship profile.")))
                    values = validate_profile(message.get("config"))
                    if requested is None or values != requested[1]:
                        raise ValueError("VR ship profile acknowledgement does not match the request.")
                    self.applied_ship_key = requested[0]
                    self.runtime_profile = values
                    last_key = f"{self.profile_prefix()}_last"
                    if self.get_config().get(last_key) != values:
                        self.save({last_key: values})
                except (OSError, ValueError) as error:
                    self.say(f"Application du profil VR impossible : {error}", f"Cannot apply VR profile: {error}", True)
                self.publish()
                return
            if operation == "recenter":
                if message.get("success") is not True or message.get("recentered") is not True:
                    reason = str(message.get("error", "Invalid COVAS recenter acknowledgement"))
                    self.say(
                        f"Recentrage C:N non confirm\u00e9 : {reason}. Aucune commande envoy\u00e9e au jeu ni \u00e0 OpenKneeboard.",
                        f"COVAS recenter not confirmed: {reason}. No commands were sent to the game or OpenKneeboard.", True,
                    )
                    return
                eye_height = message.get("eye_height")
                if isinstance(eye_height, (int, float)) and not isinstance(eye_height, bool) and math.isfinite(eye_height) and abs(eye_height) <= 3:
                    try:
                        self.save({"overlay_vr_eye_height": float(eye_height)})
                    except OSError as error:
                        log("warn", f"Could not save the VR eye height: {error}")
                try:
                    kneeboard_sent = self.recenter()
                except Exception as error:
                    self.say(f"C:N repositionn\u00e9e, mais recentrage incomplet : {error}", f"COVAS repositioned, but recentering is incomplete: {error}", True)
                else:
                    if kneeboard_sent:
                        self.say(
                            "C:N repositionn\u00e9e. Commandes de recentrage envoy\u00e9es au jeu et \u00e0 OpenKneeboard.",
                            "COVAS repositioned. Recenter commands sent to the game and OpenKneeboard.",
                        )
                    else:
                        self.say(
                            "C:N repositionn\u00e9e. Commande de recentrage envoy\u00e9e au jeu. OpenKneeboard indisponible, ignor\u00e9.",
                            "COVAS repositioned. Recenter command sent to the game. OpenKneeboard unavailable, skipped.",
                        )
                return
            if message.get("success") is not True:
                if operation == "begin":
                    self.active = False
                reason = str(message.get("error", "Unknown VR runtime error"))
                self.say(f"Impossible de r\u00e9gler la fen\u00eatre : {reason}", f"Cannot adjust the window: {reason}", True)
                self.publish()
                return
            if operation in ("set_appearance", "restore_appearance"):
                size, curvature, previous = message.get("size"), message.get("curvature"), message.get("previous")
                try:
                    validate_profile({**self.settings(), "overlay_vr_size_meters": size, "overlay_vr_curvature": curvature})
                    if not isinstance(previous, dict):
                        raise ValueError("Missing previous appearance.")
                    validate_profile({**self.settings(), "overlay_vr_size_meters": previous.get("size"), "overlay_vr_curvature": previous.get("curvature")})
                except ValueError as error:
                    self.say(f"R\u00e9ponse VR invalide : {error}", f"Invalid VR response: {error}", True)
                    return
                if operation == "set_appearance":
                    try:
                        self.persist({"overlay_vr_size_meters": size, "overlay_vr_curvature": curvature})
                    except (OSError, ValueError) as error:
                        self.say(f"Enregistrement impossible : {error}. Restauration de l'apparence.", f"Cannot save: {error}. Restoring appearance.", True)
                        self.request("restore_appearance", **previous)
                    else:
                        self.say("Apparence r\u00e9gl\u00e9e et enregistr\u00e9e.", "Appearance adjusted and saved.")
                else:
                    self.say("Ancienne apparence restaur\u00e9e.", "Previous appearance restored.")
                self.publish()
                return
            if operation in ("set_dimensions", "restore_dimensions"):
                size, aspect, previous, values = message.get("size"), message.get("aspect"), message.get("previous"), message.get("config")
                try:
                    base = {**self.settings(), **(values if isinstance(values, dict) else {})}
                    validate_profile({**base, "overlay_vr_size_meters": size, "overlay_vr_aspect": aspect})
                    if not isinstance(previous, dict):
                        raise ValueError("Missing previous dimensions.")
                    validate_profile({**base, "overlay_vr_size_meters": previous.get("size"), "overlay_vr_aspect": previous.get("aspect")})
                    if not isinstance(values, dict) or set(values) != set(POSITION_LIMITS):
                        raise ValueError("Missing window position.")
                except ValueError as error:
                    self.say(f"R\u00e9ponse VR invalide : {error}", f"Invalid VR response: {error}", True)
                    return
                self.draft = dict(values)
                if operation == "restore_dimensions":
                    self.say("Anciennes dimensions restaur\u00e9es.", "Previous dimensions restored.")
                else:
                    try:
                        self.persist({"overlay_vr_size_meters": size, "overlay_vr_aspect": aspect})
                    except (OSError, ValueError) as error:
                        self.say(f"Enregistrement impossible : {error}. Restauration des dimensions.", f"Cannot save: {error}. Restoring dimensions.", True)
                        self.request("restore_dimensions", size=previous["size"], aspect=previous["aspect"], horizontal=0.0, vertical=0.0)
                    else:
                        height = size * aspect
                        french = lambda value: f"{value:.2f}".replace(".", ",")
                        self.say(
                            f"Fen\u00eatre redimensionn\u00e9e : {french(size)} \u00d7 {french(height)} m\u00e8tres.",
                            f"Window resized to {size:.2f} \u00d7 {height:.2f} metres.",
                        )
                self.publish()
                return
            if operation in ("set_reduction", "restore_reduction"):
                factor = message.get("reduction_factor")
                previous = message.get("previous_factor")
                if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 1 for value in (factor, previous)):
                    self.say("R\u00e9ponse VR invalide pour le facteur de r\u00e9duction.", "Invalid VR reduction factor response.", True)
                    return
                if operation == "restore_reduction":
                    self.say("Ancien facteur de r\u00e9duction restaur\u00e9.", "Previous reduction factor restored.")
                else:
                    try:
                        self.persist({"overlay_vr_gaze_reduction_factor": factor})
                    except (OSError, ValueError) as error:
                        self.say(f"Enregistrement du facteur impossible : {error}. Restauration de l'ancien facteur.", f"Cannot save the factor: {error}. Restoring the previous factor.", True)
                        self.request("restore_reduction", factor=previous)
                    else:
                        self.say(f"Facteur de r\u00e9duction de surface r\u00e9gl\u00e9 sur {factor:g} et enregistr\u00e9.", f"Area reduction factor set to {factor:g} and saved.")
                self.publish()
                return
            if operation in ("set_opacity", "restore_opacity"):
                opacity = message.get("reduced_opacity")
                previous = message.get("previous_opacity")
                if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0.1 <= value <= 1 for value in (opacity, previous)):
                    self.say("R\u00e9ponse VR invalide pour l'opacit\u00e9 r\u00e9duite.", "Invalid VR reduced opacity response.", True)
                    return
                if operation == "restore_opacity":
                    self.say("Ancienne opacit\u00e9 r\u00e9duite restaur\u00e9e.", "Previous reduced opacity restored.")
                else:
                    try:
                        self.persist({"overlay_vr_gaze_reduced_opacity": opacity})
                    except (OSError, ValueError) as error:
                        self.say(f"Enregistrement de l'opacit\u00e9 impossible : {error}. Restauration de l'ancienne valeur.", f"Cannot save the opacity: {error}. Restoring the previous value.", True)
                        self.request("restore_opacity", opacity=previous)
                    else:
                        percent = f"{round(opacity * 100, 1):g}"
                        self.say(f"Opacit\u00e9 de la fen\u00eatre r\u00e9duite r\u00e9gl\u00e9e sur {percent} pour cent et enregistr\u00e9e.", f"Reduced window opacity set to {percent} percent and saved.")
                self.publish()
                return
            values = message.get("config")
            expected_active = operation not in ("finish", "cancel")
            if message.get("active") is not expected_active or not isinstance(values, dict) or set(values) != set(POSITION_LIMITS) or any(
                isinstance(values[key], bool) or not isinstance(values[key], (int, float))
                or not math.isfinite(values[key]) or not low <= values[key] <= high
                for key, (low, high) in POSITION_LIMITS.items()
            ):
                self.say("R\u00e9ponse VR invalide. Dis annuler pour restaurer la position.", "Invalid VR response. Say cancel to restore the position.", True)
                return
            self.draft = dict(values)
            if operation == "begin":
                self.say(
                    "D'accord. Tu peux dire plus haut, plus bas, \u00e0 gauche, \u00e0 droite, plus pr\u00e8s, plus loin, "
                    "rotation sur l'axe horizontal ou vertical. Les pas par d\u00e9faut sont cinq centim\u00e8tres et cinq degr\u00e9s. "
                    "Tu peux pr\u00e9ciser une valeur en m\u00e8tres, centim\u00e8tres ou degr\u00e9s, ou dire taille de la fen\u00eatre \u00e0 un m\u00e8tre, courbure \u00e0 trente degr\u00e9s, facteur de r\u00e9duction \u00e0 cinq ou opacit\u00e9 \u00e0 vingt-cinq pour cent. "
                    "Pour changer le format, dis agrandis, \u00e9tends ou r\u00e9duis la fen\u00eatre vers le haut, le bas, la gauche, la droite, verticalement ou horizontalement, de dix centim\u00e8tres ou de vingt pour cent. "
                    "Termine par valider la position ou annuler.",
                    "Okay. Say up, down, left, right, closer, farther, pitch or yaw. Default steps are five centimetres and five degrees. "
                    "You can specify metres, centimetres or degrees, or say set window size to one metre, set curvature to thirty degrees, set reduction factor to five or set opacity to 25 percent. "
                    "To change the shape, say grow or shrink the window up, down, left, right, vertically or horizontally by ten centimetres or twenty percent. Finish with confirm position or cancel.",
                )
            elif operation == "commit":
                try:
                    self.persist(self.draft)
                except (OSError, ValueError) as error:
                    self.say(f"Enregistrement impossible : {error}. Tu peux r\u00e9essayer ou annuler.", f"Cannot save: {error}. Retry or cancel.", True)
                else:
                    self.saved = True
                    self.request("finish")
            elif operation in ("finish", "cancel"):
                if operation == "cancel" and self.saved:
                    try:
                        self.persist(self.original)
                    except (OSError, ValueError) as error:
                        self.say(f"Position VR restaur\u00e9e, mais restauration de la configuration impossible : {error}", f"VR position restored, but configuration rollback failed: {error}", True)
                        self.publish()
                        return
                self.active = False
                self.saved = False
                self.say(
                    "Position valid\u00e9e et enregistr\u00e9e." if operation == "finish" else "R\u00e9glage annul\u00e9, position initiale restaur\u00e9e.",
                    "Position confirmed and saved." if operation == "finish" else "Adjustment cancelled; original position restored.",
                )
            else:
                self.say("Position ajust\u00e9e.", "Position adjusted.")
            self.publish()

    def tick(self) -> None:
        with self.lock:
            self.sync_profile()
            if self.pending and self.clock() - self.pending[2] > 5:
                operation = self.pending[1]
                self.pending = None
                if operation == "recenter":
                    self.say(
                        "Recentrage C:N non confirm\u00e9 : le syst\u00e8me VR ne r\u00e9pond pas. Aucune commande envoy\u00e9e au jeu ni \u00e0 OpenKneeboard.",
                        "COVAS recenter was not confirmed: the VR system did not respond. No commands were sent to the game or OpenKneeboard.", True,
                    )
                    return
                self.say(
                    ("Le syst\u00e8me VR ne r\u00e9pond pas. Le mode de r\u00e9glage reste actif. Dis annuler pour restaurer la position."
                     if self.active else "Le syst\u00e8me VR ne r\u00e9pond pas. Le r\u00e9glage n'est pas enregistr\u00e9. R\u00e9essaie la commande."),
                    ("The VR system did not respond. Adjustment mode remains active. Say cancel to restore the position."
                     if self.active else "The VR system did not respond. The setting was not saved. Retry the command."), True,
                )
