# Actions

Actions (also called Tools, Commands, or Functions) are the actions that COVAS:NEXT can perform in Elite: Dangerous or outside. There is no need to remember specific commands, as the AI will understand your intent and perform the action accordingly.
Primarily, these actions can be used to control various ship/srv/suit operations, such as firing weapons, adjusting speed, deploying heat sinks, and more.
Additionally, the AI can fetch internet data if it deems it relevant for the conversation, by either your inquiry or game events happening.

## Guardian module unlocks

Guardian Technology Broker unlocks are read from the game journal. If older
journal entries are missing, tell the assistant by voice (including in VR)
that a specific Guardian module is unlocked, or say it is locked to correct a
previous manual indication. Internal modules cover all sizes of their family;
for weapons, specify the size then mount, for example "Guardian Gauss Cannon
Medium Fixed" or "Guardian Plasma Charger Medium Turret". Names are matched
case-insensitively but otherwise exactly against variants in the committed
FDevIDs outfitting catalog. A recorded journal unlock always takes
precedence over a manual "locked" indication.

Standard unlocks are grouped by their `entitlement` in that catalog: internal
variants of different sizes and ratings share one entitlement, while standard
Guardian weapons have separate entitlements by size and mount. This is an
inference from the catalog's access rights, not a verification of the game's
unlock rules. The projection retains the original journal symbol. Symbols
absent from the catalog or without a standard Guardian entitlement are shown
separately as unrecognized, never silently counted as unlocked. In particular,
this matching does not establish whether an Azimuth-modified weapon has been
unlocked: its acquisition cannot always be identified by the base symbol.

## Keyboard and Mouse Bindings

COVAS:NEXT uses your Elite: Dangerous control bindings to emulate button presses, allowing the AI to control various ship/SRV/suit operations.
Keyboard and mouse bindings are supported. When both keyboard and mouse buttons are assigned for the same game action, COVAS:NEXT will prefer the keyboard binding. If there are multiple keyboard buttons assigned for one game action, COVAS:NEXT will prefer the secondary binding unless configured otherwise.

Supported mouse inputs:

- `Mouse_1` through `Mouse_5` (left, right, middle, mouse 4, mouse 5)
- Mouse wheel up/down via `Pos_Mouse_ZAxis` and `Neg_Mouse_ZAxis`

*If you run out of keyboard buttons* keep in mind that you can not only assign a button as press, but also as hold. Keys are also combinable in Elite: Dangerous, so each key can be combined with one or multiple other keys.

## Usage with HOTAS or other Controllers

A common workaround is to assign keyboard bindings alongside your controller bindings, even if you don't use a keyboard. This allows COVAS:NEXT to use these keybindings for its commands, while you continue to use your controller for the game.

## Available Game Actions

This is a list of all currently supported actions the AI can perform. Just talk to it naturally and it will understand your intent.

### VR view

**Recenter VR view** (`recenterVRView` permission, local voice command): requests coordinated recentering of **COVAS, Elite Dangerous and, when available, OpenKneeboard** on Windows. Say **"reinitialise la vue"**, **"recentre la vue"**, **"reset the view"** or **"recenter the VR view"**. These explicit commands run locally after voice activation. Recentring is not exposed as an AI tool and cannot be initiated automatically by a game event, game startup or tracking reconnection. **"Focus Elite"** does not request recentering and can still be handled by VoiceAttack. Enable Game Actions and the `recenterVRView` permission and assign Elite's **Reset HMD Orientation** (`HMDReset`) keyboard/mouse binding. OpenKneeboard is optional: an absent/closed application or missing API is skipped with an informational completion message, without failing the game/COVAS recenter. Failures loading or calling an available API remain explicit errors. World-locked COVAS overlays need fresh tracking (and the gaze integration for OpenXR), independently of whether adaptive sizing is enabled.

The headset's current position and heading define COVAS's new session origin, without resetting saved offsets or rotation. The headset height measured by this recenter is saved and reused as the reference height when COVAS next starts, so the window keeps the same height between sessions; horizontal position and heading are still taken afresh each session. After native confirmation, the configured game binding is sent only after verifying focus, and OpenKneeboard receives `RECENTER_VR` through its supported C API. The operation is asynchronous; only the later completion message reports command dispatch, errors or partial completion. OpenKneeboard's API cannot acknowledge delivery, so command dispatch is not a visual success guarantee. This does not reset the Quest's global system origin. Keep your head still and forward-facing until the completion message.

### Interface navigation

With **UI actions** enabled, `showUI` selects built-in or registered plugin tabs
and subtabs on the desktop and in the full VR GUI. Plugin labels in all registered
languages and optional `voice_aliases` describe the business meaning independently
of the GUI language. Opening a panel never calculates a route or modifies a plan.

In **VR Overlay / Full Window**, select **Window content / Streamlined panels**
and restart the assistant. The first session starts with no panel visible. The
layout is saved locally as you use it and restored the next time the assistant
starts, including panel positions, sizes and plugin sections. Visible panels
reappear, hidden panels keep their place without reappearing, and closed panels
are not restored.

Panels are laid out on a wide, transparent, world-locked canvas (2.4 m by default) divided
into a grid of 1 to 9 columns and 1 to 9 rows (3x3 by default). Cells are
addressed as X,Y from the upper left, starting at 1; named slots (`top-left`,
`top`, `top-right`, `left`, `center`, `right`, `bottom-left`, `bottom`,
`bottom-right`) remain available. Several panels can be open at once, one per
tab or plugin view, each on a translucent black background. A new panel covers
about a third of the grid in each direction; a panel's size never changes just
because another panel opens, moves or closes.

These commands are recognized locally, without waiting for the language model:

- **"regle la grille a 4 colonnes et 3 lignes"** or **"grille 6x4"** changes the
  grid (`setUIPanelGrid`). Open panels keep about the same size and relative
  position, and the grid is saved once applied. Columns (width) come first:
  "on fait une grille de 5 par 4", "une grille de 5 colonnes et 4 lignes" or
  "un nombre de cellules de 5 par 4" all give 5 columns and 4 rows.
  "je veux cinq colonnes et quatre lignes" also sets the grid. Panel commands
  execute locally while the VR window is being adjusted, without entering the
  paused conversation queue. Dashed outlines
  mark each cell during adjustment, including empty cells, and follow grid
  changes live. They disappear when adjustment ends.
- **"affiche la progression de l'amelioration du vaisseau"** opens the section
  in the first free place (center first, then left and right).
- **"affiche le chat en bas a gauche"** opens a panel in a given slot;
  **"place le chat dans la cellule 3,1"** puts its upper-left corner in column 3,
  row 1.
- **"place le chat en 2x3 dans la cellule 1,1"** sets the size (width x height,
  in cells) and the place at once. **"redimensionne les plans sur deux colonnes
  et trois lignes"** only changes the size; **"reduis le chat sur une cellule"**
  returns to 1x1. `showUI` and `placeUIPanel` accept `slot`, or `column` and
  `row`, plus `columns` and `rows`; omitted values keep their current ones, so
  moving a panel preserves its size.
- **"agrandis le chat a droite"**, **"etends le chat vers le haut de deux
  cellules"** or **"reduis le chat par le bas"** moves one edge by whole cells
  (`resizeUIPanel`); the opposite edge stays put. Without a direction
  (**"agrandis les plans"**, **"reduis les plans"**) the bottom edge moves.
- The chat has a minimized form (`minimizeUIPanel`): **"reduis le chat"** or
  **"minimise le chat"** keeps only its last two messages, without frame or
  background, at the bottom of its cells. **"agrandis le chat"**, **"restaure
  le chat"** or **"affiche le chat"** brings back its full size. The state is
  saved with the layout.
- **"decale le chat a droite"** or **"deplace les plans de deux cases vers le
  bas"** moves a panel by whole cells and keeps its size (`shiftUIPanel`),
  whereas **"mets le chat a droite"** places it in the right-hand area.
- **"quelles sont les fenetres affichees"** (`listUIPanels`) lists the shown
  and hidden panels with their cells and sizes, then the other panels that can
  be opened.
- A cell can also be spoken as **"en colonne 4-2"** or **"en colonne 4 ligne
  2"**. Loose names such as **"les plans d'amelioration"** or **"l'amelioration
  du vaisseau"** name the whole plugin window when all recognised words point
  to it. While adjusting the window, a panel command cut in two by speech
  recognition (**"deplace le chat en colonne"**, then **"4, 2"**) is joined
  within 15 seconds, and **"enregistre les reglages"** validates the position.
- While adjusting, **"agrandis la fenetre vers le haut de 10 cm"**, **"etends la
  fenetre de 20 % vers la droite"** or **"reduis la fenetre par le bas"** changes
  only that dimension of the whole VR window, so its shape changes and the
  opposite edge stays put. **"verticalement"** or **"horizontalement"** splits
  the change over both sides. Without a direction (**"agrandis la fenetre de
  30 cm"**, **"reduis la fenetre de 10 %"**) the window scales around its centre
  and keeps its shape; the amount applies to the width. The default step is 10 cm; percentages are of the
  current width or height. The shape is saved at once in the ship profile, and
  the grid cells stretch with it.
- If requested cells are occupied by visible panels, or the panel would cross
  the edge of the grid at its size, nothing changes until the Commander says
  **"confirme le deplacement des panneaux"**. The warning names the panels
  concerned. Confirmation moves the obstructing panels to free cells, keeping
  their sizes; those that fit nowhere are hidden in place. When an explicit
  cell (**"mets le statut en case 5-4"**) cannot hold the panel's current or
  default size, confirmation places it in that cell reduced to fit; a size
  spoken in the same request (**"en case 5-4 en 2x1"**) is kept instead and the
  panel is shifted back inside the grid.
  **"annule le deplacement"** cancels; confirmation expires after two minutes
  or another panel request.
- **"masque les plans du vaisseau"**, **"cache le chat"** or **"enleve le
  chat"** hides one panel (`hideUIPanel`) but keeps its place and size. Hidden
  panels never block other panels. Showing a hidden panel again (**"affiche les
  plans"**) hides the visible panels covering its cells, without confirmation,
  so two panels can share the same cells and appear one at a time.
- **"ferme le chat"** or **"ferme la fenetre des plans"** closes one panel and
  forgets its place (`closeUIPanel`). The interface hides when no panel is
  visible. Common speech recognition slips such as "plombs" for "plans" are
  still recognised locally.
- **"ferme la fenetre"**, **"masque tout"** or **"enleve la fenetre"** closes
  every panel (`setUIVisibility`).

Names come from the built-in tabs, plugin view and section labels in every
language, and plugin `voice_aliases`. Requests that are not recognized still go
to the language model, which uses the same instant actions. GenUI rendering and
its generation action are disabled entirely in this mode, even when the
Generative UI HUD option is enabled. Saved GenUI content is not deleted and
remains available in other overlay modes. Panels use their own per-ship placement
profiles, initially centered and separate from the full window's saved position,
rotation and adaptive sizing. Saved panel sizes from the former single central
panel are widened once to fit the canvas.

World-locked VR windows (full window and panels) are placed on a sphere centered
on your eyes whose axes stay fixed to the cockpit. Horizontal and vertical offsets
are arcs along that sphere, the distance offset changes its radius, and each window
stays tangent to it, so moving it left, right, up or down keeps it facing you at the
same distance. Tilt and yaw are corrections relative to that facing orientation.
Positions saved with the earlier flat-plane model are converted once, keeping
the same pose.

When the runtime supports curved windows (SteamVR/OpenVR, or direct OpenXR with
cylinder layers), world-locked windows are also curved automatically around your
eyes: the curvature follows the window width, its distance and adaptive gaze
sizing, and a manual curvature request is ignored. In OpenXR application
integration mode (the API layer injected into the game), windows stay flat; the
log explains why. Tangent placement still keeps them facing you.

`setUISectionExpanded` expands (`expanded=true`) or collapses (`expanded=false`)
a section in the active subtab. Supply exactly one `name` or a one-based `index`.
For example: **"affiche la progression de l'amelioration du vaisseau"**, then
**"deploie la deuxieme section"** or **"replie les compartiments essentiels"**.
Only currently displayed headers count, excluding content hidden by a closed
parent. Acknowledgement from the UI is required before reporting success.

### Main Ship Actions

1. **Fire weapons** (primary, secondary, discovery scanner)

    - `weaponType`: String (options: "primary", "secondary", "discovery_scanner")
    - `action`: String (options: "fire", "start", "stop")
    - `duration`: Number (optional, seconds)
    - `repetitions`: Integer (optional, 0-10)

    <details>
    <summary>Examples</summary>
    
    - fire primary weapon
    - fire
    - fire secondary
    - fire missiles
    - start firing
    - open fire
    - stop firing
    - cease fire
    - weapons fire
    - engage weapons
    - discovery scanner
    - honk
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - PlayerHUDModeToggle
    - CycleFireGroupNext
    - PrimaryFire
    - SecondaryFire
    </details>

    #### Custom Weapon Types

    You can define custom weapon types for more precise control over your hardpoints. Since Elite: Dangerous doesn't expose detailed weapon data, **you must manually configure these in the UI**.

    ![Custom Weapon Types](screen/firegroups.png)

2. **Set flight thrust speed**

    - `speed`: String (options: "Minus100", "Minus75", "Minus50", "Minus25", "Zero", "25", "50", "75", "100")

    Throttle changes require a commander request; they are not an automatic follow-up to undocking. Explicit speed commands remain available after release from the landing pad.

    <details>
    <summary>Examples</summary>
    
    - full stop
    - half speed
    - full speed
    - reverse
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - SetSpeedMinus100
    - SetSpeedMinus75
    - SetSpeedMinus50
    - SetSpeedMinus25
    - SetSpeedZero
    - SetSpeed25
    - SetSpeed50
    - SetSpeed75
    - SetSpeed100
    </details>

3. **Deploy heat sink**

    <details>
    <summary>Examples</summary>
    
    - heat sink
    - deploy heat sink
    - use heat sink
    - activate heat sink
    - heatsink
    - deploy heatsink
    - cooling
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - DeployHeatSink
    </details>

4. **Toggle hardpoints**

    <details>
    <summary>Examples</summary>
    
    - hardpoints
    - deploy hardpoints
    - retract hardpoints
    - toggle hardpoints
    - hardpoints up
    - hardpoints down
    - weapons out
    - weapons away
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - DeployHardpointToggle
    </details>

5. **Manage power distribution**

    - `power_category`: Array of strings (options: "Engines", "Weapons", "Systems")
    - `balance_power`: Boolean (whether to balance power)
    - `pips`: Array of integers (1-4, number of pips per category)

    <details>
    <summary>Examples</summary>
    
    - balance power
    - reset power
    - four pips to engines
    - four pips to weapons
    - four pips to systems
    - max engines
    - max weapons
    - max systems
    - pips to engines
    - pips to weapons
    - pips to systems
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - ResetPowerDistribution
    - IncreaseEnginesPower
    - IncreaseWeaponsPower
    - IncreaseSystemsPower
    </details>

6. **Open galaxy map**

    - `system_name`: String (optional)
    - `start_navigation`: Boolean (optional)

    On Windows, system-name searches send literal Unicode text without physical key combinations or clipboard changes.
    This avoids Shift-based digit entry on AZERTY keyboards. Game shortcuts still use the game's keyboard layout and their explicitly configured modifiers.

    <details>
    <summary>Examples</summary>
    
    - galaxy map
    - open galaxy map
    - galmap
    - navigation
    - star map
    - show galaxy map
    - nav map
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - GalaxyMapOpen
    - CamZoomIn
    - UI_Up
    - UI_Left
    - UI_Right
    - UI_Select
    - UI_Back
    - CamZoomOut
    </details>

7. **Close galaxy map**

    <details>
    <summary>Examples</summary>
    
    - close galaxy map
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - GalaxyMapOpen
    </details>

8. **Toggle system map**

    - `desired_state`: String (options: "open", "close")

    <details>
    <summary>Examples</summary>
    
    - system map
    - open system map
    - close system map
    - orrery
    - local map
    - sysmap
    - show system map
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - SystemMapOpen
    - UI_Back
    </details>

9. **Target ship**

    - `mode`: String (options: "next", "previous", "highest_threat", "next_hostile", "previous_hostile", "wingman_1", "wingman_2", "wingman_3", "wingman_1_target", "wingman_2_target", "wingman_3_target")

    <details>
    <summary>Examples</summary>
    
    - next target
    - previous target
    - highest threat
    - target highest threat
    - target biggest threat
    - next hostile
    - next enemy
    - cycle hostile
    - hostile target
    - previous hostile
    - previous enemy
    - first wingman
    - target first wingman
    - first wingmate
    - target first wingmate
    - first teammate
    - target first teammate
    - second wingman
    - target second wingman
    - second wingmate
    - target second wingmate
    - second teammate
    - target second teammate
    - third wingman
    - target third wingman
    - third wingmate
    - target third wingmate
    - third teammate
    - target third teammate
    - first wingman target
    - target first wingman's target
    - first wingmate target
    - target first wingmate's target
    - first teammate target
    - target first teammate's target
    - second wingman target
    - target second wingman's target
    - second wingmate target
    - target second wingmate's target
    - second teammate target
    - target second teammate's target
    - third wingman target
    - target third wingman's target
    - third wingmate target
    - target third wingmate's target
    - third teammate target
    - target third teammate's target
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - CycleNextTarget
    - CyclePreviousTarget
    - SelectHighestThreat
    - CycleNextHostileTarget
    - CyclePreviousHostileTarget
    - TargetWingman0
    - TargetWingman1
    - TargetWingman2
    - SelectTargetsTarget
    </details>

10. **Toggle wing nav lock**

    <details>
    <summary>Examples</summary>
    
    - wing nav lock
    - toggle wing nav lock
    - wing navigation lock
    - wing nav
    - nav lock
    - navigation lock
    - wing follow
    - follow wing
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - WingNavLock
    </details>

11. **Cycle fire group**

    - `direction`: String (options: "next", "previous")
    - `fire_group`: Integer (optional, 0-7 for fire groups A-H)

    <details>
    <summary>Examples</summary>
    
    - next fire group
    - previous fire group
    - select next fire group
    - select previous fire group
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - CycleFireGroupNext
    - CycleFireGroupPrevious
    </details>

12. **Switch HUD mode**

    - `hud mode`: String (options: "combat", "analysis", "toggle")

    <details>
    <summary>Examples</summary>
    
    - combat mode
    - analysis mode
    - switch to combat
    - switch to analysis
    - toggle hud mode
    - hud mode
    - change hud
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - PlayerHUDModeToggle
    </details>

13. **Toggle ship spotlight**

    <details>
    <summary>Examples</summary>
    
    - ship light
    - lights
    - lights on
    - turn on lights
    - lights off
    - toggle lights
    - toggle the lights
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - ShipSpotLightToggle
    </details>

14. **Fire chaff launcher**

    <details>
    <summary>Examples</summary>
    
    - chaff
    - fire chaff
    - launch chaff
    - deploy chaff
    - countermeasures
    - evade
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - FireChaffLauncher
    </details>

15. **Engine boost** (main ship, SLF, or Nomad)

    <details>
    <summary>Examples</summary>

    - engine boost
    - boost
    - boost engines
    - use boost
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - UseBoostJuice
    </details>

16. **Toggle night vision**

    <details>
    <summary>Examples</summary>
    
    - nightvision
    - night vision
    - toggle nightvision
    - thermal vision
    - enhanced vision
    - infrared
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - NightVisionToggle
    </details>

17. **Target subsystem on locked ship**

    - `subsystem`: String (options: "Drive", "Shield Generator", "Power Distributor", "Life Support", "FSD", "Point Defence Turret", "Power Plant")

    <details>
    <summary>Examples</summary>
    
    - target drive
    - target drives
    - target power distributor
    - target distributor
    - target shields
    - target shield generator
    - target life support
    - target frame shift drive
    - target fsd
    - target power
    - target power plant
    - target the drive
    - target the drives
    - target the power distributor
    - target the distributor
    - target the shields
    - target the shield generator
    - target the life support
    - target the frame shift drive
    - target the fsd
    - target the power
    - target the power plant
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - CyclePreviousSubsystem
    </details>

18. **Charge ECM**

    <details>
    <summary>Examples</summary>
    
    - ecm
    - charge ecm
    - electronic countermeasures
    - activate ecm
    - ecm blast
    - disrupt
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - ChargeECM
    </details>

19. **Charge shutdown field neutraliser**

    <details>
    <summary>Examples</summary>
    
    - field neutraliser
    - charge field neutraliser
    - shutdown field neutraliser
    - activate field neutraliser
    - neutralise shutdown field
    </details>

    <details>
    <summary>Notes</summary>

    - Automatically balances pips to 4 SYS / 2 ENG / 0 WEP before holding the neutraliser for ~10s.
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - ResetPowerDistribution
    - IncreaseEnginesPower
    - IncreaseSystemsPower
    - TriggerFieldNeutraliser
    </details>

20. **NPC crew orders**

    - `orders`: Array of strings (options: "DefensiveBehaviour", "AggressiveBehaviour", "FocusTarget", "HoldFire", "HoldPosition", "Follow", "ReturnToShip", "LaunchFighter1", "LaunchFighter2")

    <details>
    <summary>Examples</summary>
    
    - launch fighter
    - deploy fighter
    - recall fighter
    - attack my target
    - engage target
    - defend me
    - be aggressive
    - hold fire
    - cease fire
    - hold position
    - follow me
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - FocusRadarPanel
    - UI_Left
    - UI_Right
    - UI_Up
    - UI_Down
    - UI_Select
    - UIFocus
    - OrderDefensiveBehaviour
    - OrderAggressiveBehaviour
    - OrderFocusTarget
    - OrderHoldFire
    - OrderHoldPosition
    - OrderFollow
    - OrderRequestDock
    </details>

### Main Ship Operations

1. **Initiate FSD jump**

    - `jump_type`: String (options: "next_system", "supercruise", "auto")

    <details>
    <summary>Examples</summary>
    
    - jump
    - engage fsd
    - frame shift drive
    - jump to next system
    - hyperspace jump
    - supercruise
    - enter supercruise
    - punch it
    - let's go
    </details>

    Optional translated command aliases can be enabled in **Settings → Actions → Additional command languages**. English commands remain available regardless of this setting. Translated aliases use exact phrase matching and require the action cache to be enabled.

    <details>
    <summary>Required Keyboard Binds</summary>

    - Hyperspace (if NextJumpTarget set)
    - Supercruise (if jump_type == supercruise)
    - HyperSuperCombination (auto)
    - SetSpeed100
    - LandingGearToggle (auto retract when down)
    - ToggleCargoScoop (auto retract when deployed)
    - DeployHardpointToggle (auto retract when deployed)
    </details>

### Adding an action language pack

Language packs are JSON files in `src/lib/actions/languages/`, named with their language code. The backend discovers and loads every pack automatically; adding a pack does not require a configuration change or language selection in the Actions tab. Each pack has a display `name` and an `aliases` array; every alias groups spoken `phrases` in a non-empty array sharing the same registered `action` and `arguments`. Packs add aliases only—English commands remain available. Aliases that conflict with an English command or map the same phrase to different actions are skipped with a warning, so a collision cannot override English or prevent startup.

2. **Target next system in route**

    Resume the already plotted route by sending the configured `TargetNextRouteSystem`
    binding. This does not plot a new route or engage the FSD. French aliases include
    "continue la route", "reprends la route", and "reprends la navigation".
    The action verifies the selected destination in the live game status. If the
    saved route is inactive after restarting the game, it opens and closes the
    galaxy map, then retries targeting without recalculating the route.

    <details>
    <summary>Examples</summary>
    
    - next system
    - target next system
    - next destination
    - next waypoint
    - continue route
    - next in route
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - TargetNextRouteSystem
    </details>

3. **Toggle cargo scoop**

    <details>
    <summary>Examples</summary>
    
    - cargo scoop
    - scoop
    - deploy scoop
    - retract scoop
    - toggle scoop
    - open cargo scoop
    - close cargo scoop
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - ToggleCargoScoop
    </details>

4. **Eject all cargo**

    <details>
    <summary>Examples</summary>
    
    - eject cargo
    - dump cargo
    - jettison cargo
    - drop cargo
    - emergency cargo drop
    - purge cargo
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - EjectAllCargo
    </details>

5. **Deploy, retract, or toggle landing gear**

    - `action`: String (options: "deploy", "retract", "toggle"; default: "toggle")
    - Explicit deploy/retract requests leave the gear unchanged if it is already in the requested state.
    - A change is reported as successful only after confirmation from game status. If no confirmation arrives within 5 seconds, the action reports an error.

    <details>
    <summary>Examples</summary>
    
    - landing gear
    - gear
    - deploy gear
    - retract gear
    - landing gear up
    - landing gear down
    - gear up
    - gear down
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - LandingGearToggle
    </details>

6. **Use shield cell**

    <details>
    <summary>Examples</summary>
    
    - shield cell
    - use shield cell
    - scb
    - activate scb
    - shield boost
    - repair shields
    - restore shields
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - UseShieldCell
    </details>

7. **Request docking**

    <details>
    <summary>Examples</summary>
    
    - request docking
    - dock
    - docking request
    - permission to dock
    - requesting docking
    - docking permission
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - FocusLeftPanel
    - CyclePreviousPanel
    - UI_Left
    - UI_Right
    - UI_Up
    - UI_Select
    - UIFocus
    </details>

8. **Undock ship**

    Initiates undocking without commanding forward throttle or boost. The `Undocked` event means release from the landing pad, not that the ship has exited the station. The assistant is instructed to leave throttle and automated undocking alone unless you explicitly request an additional speed or boost command.

    <details>
    <summary>Examples</summary>
    
    - undock
    - launch
    - depart
    - leave station
    - takeoff
    - disengage
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - UI_Down
    - UI_Up
    - UI_Select
    </details>

9. **Station services** (docked main ship only)

    - `service`: Array of strings (one or more of "refuel", "repair", "rearm")

    <details>
    <summary>Examples</summary>

    - rearm
    - refuel
    - repair
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - UIFocus
    - UI_Up
    - UI_Left
    - UI_Right
    - UI_Select
    </details>

### Ship Launched Fighter (SLF) Actions

1. **Request docking with main ship**

    <details>
    <summary>Examples</summary>

    - request docking
    - dock
    - docking request
    - permission to dock
    - requesting docking
    - docking permission
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - OrderRequestDock
    </details>

### Nomad Actions

1. **Request docking with main ship**

    <details>
    <summary>Examples</summary>

    - request docking
    - dock with ship
    - return to ship
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - UIFocus
    - FocusRadarPanel
    - CyclePreviousPanel
    - CycleNextPanel
    - UI_Right
    - UI_Select
    </details>

2. **Recall or dismiss ship**

    <details>
    <summary>Examples</summary>

    - recall ship
    - dismiss ship
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - UIFocus
    - FocusRadarPanel
    - CyclePreviousPanel
    - CycleNextPanel
    - UI_Right
    - UI_Select
    </details>

### Vehicle Transition Actions

1. **Deploy SRV** (main ship)

    - `vehicle_number`: Integer (optional, SRV bay slot)

    <details>
    <summary>Examples</summary>

    - deploy srv
    - launch srv
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - UIFocus
    - FocusRadarPanel
    - CycleNextPanel
    - CyclePreviousPanel
    - UI_Right
    - UI_Down
    - UI_Select
    </details>

2. **Dock SRV** (SRV)

    <details>
    <summary>Examples</summary>

    - dock srv
    - return to ship
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - UIFocus
    - FocusRadarPanel
    - CyclePreviousPanel
    - CycleNextPanel
    - UI_Right
    - UI_Select
    </details>

3. **Disembark** (main ship, SRV, or Nomad)

    <details>
    <summary>Examples</summary>

    - disembark
    - exit vehicle
    - leave vehicle
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - UIFocus
    - FocusRadarPanel
    - CyclePreviousPanel
    - UI_Right
    - UI_Select
    </details>

4. **Embark** (on foot)

    <details>
    <summary>Examples</summary>

    - embark
    - enter vehicle
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - HumanoidPrimaryInteractButton
    - UI_Select
    </details>

### Surface Reconnaissance Vehicle (SRV) Actions

1. **Toggle Drive Assist**

    <details>
    <summary>Examples</summary>
    
    - drive assist
    - toggle drive assist
    - assistance
    - auto drive
    - driving assistance
    - stability
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - ToggleDriveAssist
    </details>

2. **Fire SRV weapons**

    - `weaponType`: String (options: "primary", "secondary")
    - `action`: String (options: "fire", "start", "stop")
    - `duration`: Number (optional, seconds)
    - `repetitions`: Integer (optional, 0-10)

    <details>
    <summary>Examples</summary>
    
    - fire srv weapons
    - shoot
    - fire plasma
    - fire missiles
    - srv weapons
    - engage weapons
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - BuggyPrimaryFireButton
    - BuggySecondaryFireButton
    </details>

3. **Toggle Auto-Brake**

    <details>
    <summary>Examples</summary>
    
    - auto brake
    - toggle brake
    - automatic braking
    - brake assist
    - handbrake
    - parking brake
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - AutoBreakBuggyButton
    </details>

4. **Toggle Headlights**

    - `desired_state`: String (options: "off", "low", "high", "toggle")

    <details>
    <summary>Examples</summary>
    
    - lights
    - headlights
    - toggle lights
    - lights on
    - lights off
    - bright lights
    - dim lights
    - full beam
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - HeadlightsBuggyButton
    </details>

5. **Toggle Night Vision**

    <details>
    <summary>Examples</summary>
    
    - nightvision
    - night vision
    - toggle nightvision
    - thermal vision
    - enhanced vision
    - infrared
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - NightVisionToggle
    </details>

6. **Toggle Turret Mode**

    <details>
    <summary>Examples</summary>
    
    - turret
    - toggle turret
    - turret mode
    - gun turret
    - deploy turret
    - retract turret
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - ToggleBuggyTurretButton
    </details>

7. **Select Target**

    <details>
    <summary>Examples</summary>
    
    - target
    - select target
    - lock target
    - acquire target
    - scan
    - focus
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - SelectTarget_Buggy
    </details>

8. **Manage Power Distribution**

    - `power_category`: Array of strings (options: "Engines", "Weapons", "Systems")
    - `balance_power`: Boolean (whether to balance power)
    - `pips`: Array of integers (1-4, number of pips per category)

    <details>
    <summary>Examples</summary>
    
    - balance power
    - reset power
    - four pips to engines
    - four pips to weapons
    - four pips to systems
    - max engines
    - max weapons
    - max systems
    - pips to engines
    - pips to weapons
    - pips to systems
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - ResetPowerDistribution_Buggy
    - IncreaseEnginesPower_Buggy
    - IncreaseWeaponsPower_Buggy
    - IncreaseSystemsPower_Buggy
    </details>

9. **Toggle Cargo Scoop**

    <details>
    <summary>Examples</summary>
    
    - cargo scoop
    - scoop
    - deploy scoop
    - retract scoop
    - toggle scoop
    - collect materials
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - ToggleCargoScoop_Buggy
    </details>

10. **Eject All Cargo**

    <details>
    <summary>Examples</summary>
    
    - eject cargo
    - dump cargo
    - jettison cargo
    - drop cargo
    - purge cargo
    - drop materials
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - EjectAllCargo_Buggy
    </details>

11. **Recall/Dismiss Ship**

    <details>
    <summary>Examples</summary>
    
    - recall ship
    - dismiss ship
    - call ship
    - send ship away
    - summon ship
    - ship pickup
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - HumanoidOpenAccessPanelButton
    - UI_Left
    - UI_Up
    - UI_Select
    </details>

12. **Open/Close Galaxy Map**

    - `desired_state`: String (options: "open", "close")
    - `system_name`: String (optional)
    - `start_navigation`: Boolean (optional)

    <details>
    <summary>Examples</summary>
    
    - galaxy map
    - open galaxy map
    - close galaxy map
    - galmap
    - navigation
    - star map
    - nav map
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - GalaxyMapOpen_Buggy
    - CamZoomIn
    - UI_Up
    - UI_Left
    - UI_Right
    - UI_Select
    - UI_Back
    - CamZoomOut
    </details>

13. **Open/Close System Map**

    - `desired_state`: String (options: "open", "close")

    <details>
    <summary>Examples</summary>
    
    - system map
    - open system map
    - close system map
    - orrery
    - local map
    - sysmap
    - show system map
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - SystemMapOpen_Buggy
    </details>

### On-Foot (Suits) Actions

1. **Primary Interaction**

    <details>
    <summary>Examples</summary>
    
    - interact
    - primary interact
    - use
    - activate
    - press
    - engage
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - HumanoidPrimaryInteractButton
    </details>

2. **Secondary Interaction**

    <details>
    <summary>Examples</summary>
    
    - secondary interact
    - alternate use
    - secondary action
    - hold interact
    - long press
    - alternative
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - HumanoidSecondaryInteractButton
    </details>

3. **Equip Gear**

    - `equipment`: String (options: "HumanoidSelectPrimaryWeaponButton", "HumanoidSelectSecondaryWeaponButton", "HumanoidSelectUtilityWeaponButton", "HumanoidSwitchToRechargeTool", "HumanoidSwitchToCompAnalyser", "HumanoidSwitchToSuitTool", "HumanoidHideWeaponButton", "HumanoidSelectFragGrenade", "HumanoidSelectEMPGrenade", "HumanoidSelectShieldGrenade")

    <details>
    <summary>Examples</summary>
    
    - primary weapon
    - secondary weapon
    - utility weapon
    - recharge tool
    - comp analyser
    - composition scanner
    - suit tool
    - hide weapon
    - holster
    - frag grenade
    - emp grenade
    - shield grenade
    - scanner
    - energylink
    - profile analyser
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - HumanoidSelectPrimaryWeaponButton
    - HumanoidSelectSecondaryWeaponButton
    - HumanoidSelectUtilityWeaponButton
    - HumanoidSwitchToRechargeTool
    - HumanoidSwitchToCompAnalyser
    - HumanoidSwitchToSuitTool
    - HumanoidHideWeaponButton
    - HumanoidSelectFragGrenade
    - HumanoidSelectEMPGrenade
    - HumanoidSelectShieldGrenade
    </details>

4. **Toggle Flashlight**

    <details>
    <summary>Examples</summary>
    
    - flashlight
    - torch
    - lights
    - toggle lights
    - illumination
    - helmet light
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - HumanoidToggleFlashlightButton
    </details>

5. **Toggle Night Vision**

    <details>
    <summary>Examples</summary>
    
    - nightvision
    - night vision
    - toggle nightvision
    - thermal vision
    - enhanced vision
    - infrared
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - HumanoidToggleNightVisionButton
    </details>

6. **Toggle Shields**

    <details>
    <summary>Examples</summary>
    
    - suit shields
    - personal shields
    - toggle shields
    - energy shield
    - shield generator
    - protective field
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - HumanoidToggleShieldsButton
    </details>

7. **Clear Authority Level**

    <details>
    <summary>Examples</summary>
    
    - clear authority
    - reset authority
    - clear wanted level
    - clear notoriety
    - authority reset
    - clean record
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - HumanoidClearAuthorityLevel
    </details>

8. **Use Health Pack**

    <details>
    <summary>Examples</summary>
    
    - health pack
    - medkit
    - heal
    - use medkit
    - medical
    - first aid
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - HumanoidHealthPack
    </details>

9. **Use Battery Pack**

    <details>
    <summary>Examples</summary>
    
    - battery
    - energy cell
    - recharge
    - power up
    - restore power
    - charge suit
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - HumanoidBattery
    </details>

10. **Open/Close Galaxy Map**

    <details>
    <summary>Examples</summary>
    
    - galaxy map
    - open galaxy map
    - galmap
    - navigation
    - star map
    - nav map
    - show galaxy map
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - GalaxyMapOpen_Humanoid
    </details>

11. **Open/Close System Map**

    <details>
    <summary>Examples</summary>
    
    - system map
    - open system map
    - close system map
    - orrery
    - local map
    - sysmap
    - show system map
    </details>

    <details>
    <summary>Required Keyboard Binds</summary>

    - SystemMapOpen_Humanoid
    </details>

12. **Recall/Dismiss Ship**

    <details>
    <summary>Examples</summary>
    
    - recall ship
    - dismiss ship
    - call ship
    - send ship away
    - summon ship
    - ship pickup
    </details>

## Search Agent

The search agent is a secondary LLM that is started by the main conversational model whenever a query requires deeper lookup work. The main model packages your question together with a snapshot of the current game state and hands it off to this agent. From there, the search agent runs its own internal loop: it decides which tools to call, inspects the results, and keeps chaining further tool calls until it can construct a complete answer. Only when this internal loop converges does the search agent return a synthesized summary back to the main LLM, which then presents that final answer to you.

The tools available to the search agent fall into two groups.

### External lookup tools

These call external services or game APIs (Galnet, Spansh):

1. **Galnet News (`get_galnet_news`)**

    Retrieves current interstellar news from Galnet and answers questions about recent events.

    Key option:

    - `query`: what you want the news summary to focus on, such as Thargoids, power politics, or recent events in a region.

2. **System Finder (`system_finder`)** (utilizes [Spansh API](https://spansh.co.uk/systems))

    Finds star systems that match political, economic or conflict filters, either near a system or along a specified route.

    Key options:

    - `reference_system`: search around a single system.
    - `reference_route`: search along a route from `source` to `destination` instead of around one system.
    - `name`: require text in the system name.
    - `distance`: maximum search radius.
    - `allegiance`: limit by controlling power bloc, such as Alliance, Empire, Federation, Independent, or Thargoid.
    - `state`: limit by faction/system state, such as Boom, War, Famine, or Civil Unrest.
    - `government`: limit by government type, such as Democracy, Dictatorship, or Corporate.
    - `power`: limit by Powerplay power.
    - `primary_economy`: limit by economy type, such as Industrial, High Tech, or Extraction.
    - `security`: limit by security level.
    - `population`: filter for systems above or below a given population.
    - `sort_by`: order results by distance or population.
    - `size`: number of results to return.

3. **Station Finder (`station_finder`)** (utilizes [Spansh API](https://spansh.co.uk/stations))

    Finds stations for ships, modules, markets, services, and traders, with sensible distance/price-aware sorting.

    Key options:

    - `reference_system`: search around a single system.
    - `reference_route`: search along a route from `source` to `destination`.
    - `name`: require text in the station name.
    - `distance`: maximum search radius.
    - `has_large_pad`: only include stations with large pads.
    - `include_planetary_stations`: include planetary stations. Defaults to `true`; set to `false` to return only non-planetary stations.
    - `material_trader`: look for Raw, Manufactured, or Encoded material traders.
    - `technology_broker`: look for Human or Guardian tech brokers.
    - `modules`: search for specific outfitting items; can further narrow by class and rating.
    - `commodities`: search for markets buying or selling a named commodity, with requested amount.
    - `market_days_old`: maximum age in days for commodity market data. Used only with `commodities` and defaults to `2`; results state the effective limit.
    - `ships`: search for shipyards stocking a named ship.
    - `services`: look for special services such as Black Market or Interstellar Factors.
    - `sort_by`: order results by distance or best price.
    - `include_player_fleetcarrier`: include player-owned Drake-Class Carriers in the results. Defaults to `false`.
    - `unfiltered_results`: return full commodity/module/ship data instead of only the matched entries.
    - `size`: number of results to return.

4. **Body Finder (`body_finder`)** (utilizes [Spansh API](https://spansh.co.uk/bodies))

    Finds celestial bodies such as mining hotspots or worlds with specific surface signals near you or along a route.

    Key options:

    - `reference_system`: search around a single system.
    - `reference_route`: search along a route from `source` to `destination`.
    - `name`: require text in the body name.
    - `distance`: maximum search radius.
    - `subtype`: limit by body type, such as a specific planet or star subtype.
    - `landmark_subtype`: limit by landmark type.
    - `rings`: search for ring bodies with a named material and a minimum number of hotspots.
    - `signals`: limit by surface signal type: Biological, Geological, Human, Guardian, or Thargoid.
    - `size`: number of results to return.

### Internal game-state tools

These are driven primarily by local projections and static data; they never perform network requests:

1. **Engineer Finder (`engineer_finder`)**

    Uses both static engineer definitions and your current in-game engineer progress to build a filtered overview of ship and suit engineers.

    Key options:

    - `name`: find a specific engineer by name.
    - `system`: limit by engineer location or system.
    - `modifications`: search by what the engineer can modify, such as FSD range or multi-cannons.
    - `progress`: limit by your unlock state: Unknown, Known, Invited, or Unlocked.

    Results combine static engineer data with your live save data, including unlock progress, next steps, rank progress where relevant, and distance from your current location.

2. **Blueprint Finder (`blueprint_finder`)**

    Cross-references static engineering blueprints with your current inventories and engineer progress to answer questions like “who can do this mod, at which grade, and what materials am I missing?”.

    Key options:

    - `modifications`: one or more modification names, such as Increased FSD Range or Overcharged Power Plant.
    - `engineer`: limit to a specific engineer.
    - `module`: limit to a specific module or weapon.
    - `grade`: limit to a specific blueprint grade.

    It checks blueprint definitions, calculates total material costs by grade, compares them against your ship and suit inventories, and lists missing materials together with engineers that can apply the blueprint. Results are returned in YAML so larger blueprint trees stay readable.

3. **Material Finder (`material_finder`)**

    Searches engineering and suit materials across your live inventories and known sourcing information, so the agent can see both how many you have and where to obtain more.

    Key options:

    - `name`: one or more material names, with fuzzy matching for partial names.
    - `grade`: limit by ship-material grade from 1 to 5.
    - `type`: narrow by category: `raw`, `manufactured`, `encoded` for ship materials; `items`, `components`, `data`, `consumables` for Odyssey materials; or the broader `ship` and `suit` groups.

    It reads your live material counts from `Materials` and `ShipLocker`, merges them where needed, and supplements them with known sourcing and trader information so the agent can explain both what you are missing and where to get it.

4. **Stored Ships (`get_stored_ships`)**

    Lists ships at the current station and in remote storage, grouped by location. Includes ship type, custom name, HOT status, and transfer times where relevant.

5. **Stored Ship Modules (`get_stored_ship_modules`)**

    Lists stored modules grouped by star system. Includes localized names where available, engineering modifications and grades, and HOT status.

6. **Fleet Carriers (`get_fleet_carriers`)**

    Summarizes known carriers, including name, type, system, callsign, docking rules, fuel, jump range, crew, installed services, finances, and active trade orders.

7. **Commander Data (`get_commander_data`)**

    Aggregates commander profile, reputation, rank progress, squadron data, and statistics so the agent can ground its answer in your current progression.

## UI Actions

1. **Show UI**

    - `tab`: String (options: "chat", "status", "navigation", "storage", "station", "tasks", "logbook", "search")
    - `submenu`: Optional string. Available submenus depend on the selected tab:
      - Navigation: "location", "list", "route"
      - Storage: "colonisation", "cargo", "carriers", "materials", "locker", "engineers", "blueprints", "modules", "ships"
      - Tasks: "missions", "quests", "community-goals"

    The action rejects a submenu that does not belong to the selected tab. Some submenus are only available when their related game data exists, such as Cargo, Carriers, Colonisation, and Quests.

    <details>
    <summary>Examples</summary>
    
    - display chat
    - show status
    - open storage
    - open station tab
    - show location
    - show list
    - show route
    - show colonisation
    - show cargo
    - show carriers
    - show materials
    - show locker
    - show engineers
    - show blueprints
    - show modules
    - show ships
    - show missions
    - show quests
    - show community goals
    </details>

2. **Scroll UI**

    Scrolls the currently displayed tab. With VR panels, a named panel can be scrolled; the action fails if that panel is not displayed. Commands such as "défile la route commerciale vers le bas" are recognized locally without the LLM.

    - `direction`: String (options: "top", "up", "down", "bottom")
    - `tab`: String (optional, VR panels only: the panel to scroll instead of the focused one)

    <details>
    <summary>Examples</summary>

    - scroll down
    - scroll up
    - scroll to top
    - scroll to bottom
    - défile la route commerciale vers le bas
    - fais défiler le chat tout en haut
    </details>

## Generative UI (HUD)

The **Generative UI (HUD)** is an overlay that displays AI-generated Preact components visualizing your current game state (ship status, cargo, location, etc.). The Agent LLM can create and update these components in response to your requests, so you can have a custom HUD that shows exactly what you care about.

- **Enable/disable:** In the app, go to **Settings → Advanced → Agent LLM Settings** and turn the **Generative UI (HUD)** toggle on or off.
- **Behavior:** When enabled, the overlay appears (with the other overlay elements) and shows the current generated UI. You can ask the AI to change what is displayed (e.g. “show my fuel and jump range”) and it will generate or edit the overlay components accordingly.
- **Technical note:** The overlay is built from a small set of editable Preact components (with a root `App` component) that receive game state via projections; the Agent LLM has tools to list, read, edit, and validate these components. Changes may take a while to complete.

## Miscellaneous Actions

1. Get Visuals

    - `query`: String

    Describe what's currently visible to the Commander. Answers the question that lead to tool usage.

2. Remember Memories

    - `query`: String (required)
    - `top_k`: Integer (optional, 1-20, default: 5)

    Retrieve the top matching long-term memory notes via semantic search (requires embeddings to be configured).

3. Send Message

   - `message`: String (required)
   - `channel`: String (required, options: "local", "system", "wing", "squadron", "commander")
   - `recipient`: String (optional, only used if channel is "commander")

    Send a direct message to another commander. Can also send to system, local, wing and squadron chat.

    <details>
    <summary>Required Keyboard Binds</summary>

    - QuickCommsPanel (ship)
    - QuickCommsPanel_Buggy (SRV)
    - QuickCommsPanel_Humanoid (on-foot)
    - UI_Down (for system channel selection)
    - UI_Select
    </details>

### Tabbed Chat Channels

In Elite: Dangerous, you can configure certain chat channels to be **tabbed** instead of appearing in the main chat flow. Tabbed channels require different macros to send messages.

![Tabbed Chat Configuration](screen/tabbed_chat.png)
