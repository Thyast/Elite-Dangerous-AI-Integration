export const VR_PANEL_SLOTS = [
    "top-left", "top", "top-right", "left", "center", "right", "bottom-left", "bottom", "bottom-right",
] as const;
export type VrPanelSlot = typeof VR_PANEL_SLOTS[number];

export interface VrPanel {
    tab: string;
    submenu?: string;
    slot: VrPanelSlot;
}

export interface VrPanelLayout {
    panels: VrPanel[];
    focused: string | null;
}

export interface VrPanelRect {
    left: number;
    top: number;
    width: number;
    height: number;
}

export const EMPTY_VR_PANEL_LAYOUT: VrPanelLayout = { panels: [], focused: null };

const OPENING_ORDER: VrPanelSlot[] = [
    "center", "left", "right", "top-left", "top-right", "bottom-left", "bottom-right", "top", "bottom",
];
const COLUMN_LEFT = [1.5, 35, 68.5];
const COLUMN_WIDTH = 30;
const AREA_TOP = 3;
const AREA_HEIGHT = 94;
const GAP = 2;

export function isVrPanelSlot(value: unknown): value is VrPanelSlot {
    return typeof value === "string" && (VR_PANEL_SLOTS as readonly string[]).includes(value);
}

function column(slot: VrPanelSlot): number {
    return slot.endsWith("left") ? 0 : slot.endsWith("right") ? 2 : 1;
}

function row(slot: VrPanelSlot): number {
    return slot.startsWith("top") ? 0 : slot.startsWith("bottom") ? 2 : 1;
}

/** Puts a panel in a slot; a panel already there takes the moved panel's former slot, or the first free one. */
function settle(panels: VrPanel[], tab: string, slot: VrPanelSlot, previous?: VrPanelSlot): VrPanel[] {
    return panels.map(panel => {
        if (panel.tab === tab) return { ...panel, slot };
        if (panel.slot !== slot) return panel;
        const taken = new Set(panels.filter(other => other.tab !== panel.tab).map(other => other.tab === tab ? slot : other.slot));
        const free = previous && !taken.has(previous) ? previous : OPENING_ORDER.find(candidate => !taken.has(candidate));
        return free ? { ...panel, slot: free } : panel;
    });
}

export function showVrPanel(layout: VrPanelLayout, tab: string, submenu?: string, slot?: VrPanelSlot): VrPanelLayout {
    const existing = layout.panels.find(panel => panel.tab === tab);
    if (existing) {
        const panels = submenu ? layout.panels.map(panel => panel.tab === tab ? { ...panel, submenu } : panel) : layout.panels;
        return { panels: slot ? settle(panels, tab, slot, existing.slot) : panels, focused: tab };
    }
    const taken = new Set(layout.panels.map(panel => panel.slot));
    const target = slot ?? OPENING_ORDER.find(candidate => !taken.has(candidate)) ?? "center";
    const panels = [...layout.panels, { tab, ...(submenu ? { submenu } : {}), slot: target }];
    return { panels: settle(panels, tab, target), focused: tab };
}

export function placeVrPanel(layout: VrPanelLayout, tab: string, slot: VrPanelSlot): VrPanelLayout {
    return showVrPanel(layout, tab, undefined, slot);
}

export function closeVrPanel(layout: VrPanelLayout, tab: string): VrPanelLayout {
    const panels = layout.panels.filter(panel => panel.tab !== tab);
    const focused = layout.focused === tab ? panels.at(-1)?.tab ?? null : layout.focused;
    return { panels, focused };
}

/** Percent rectangle of a panel; panels sharing a column split its height, top to bottom. */
export function vrPanelRect(layout: VrPanelLayout, panel: VrPanel): VrPanelRect {
    const columnPanels = layout.panels.filter(other => column(other.slot) === column(panel.slot))
        .sort((a, b) => row(a.slot) - row(b.slot));
    const left = COLUMN_LEFT[column(panel.slot)];
    if (columnPanels.length === 1 && row(panel.slot) !== 1) {
        const height = (AREA_HEIGHT - GAP) / 2;
        return { left, top: row(panel.slot) === 0 ? AREA_TOP : AREA_TOP + height + GAP, width: COLUMN_WIDTH, height };
    }
    const height = (AREA_HEIGHT - GAP * (columnPanels.length - 1)) / columnPanels.length;
    const index = columnPanels.indexOf(panel);
    return { left, top: AREA_TOP + index * (height + GAP), width: COLUMN_WIDTH, height };
}
