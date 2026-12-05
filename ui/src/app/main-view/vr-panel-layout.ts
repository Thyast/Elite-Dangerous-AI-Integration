export const VR_PANEL_SLOTS = [
    "top-left", "top", "top-right", "left", "center", "right", "bottom-left", "bottom", "bottom-right",
] as const;
export type VrPanelSlot = typeof VR_PANEL_SLOTS[number];
export const VR_PANEL_DIRECTIONS = ["left", "right", "up", "down"] as const;
export type VrPanelDirection = typeof VR_PANEL_DIRECTIONS[number];
export const MAX_VR_PANEL_GRID = 9;

/** Zero-based cell of a panel's upper-left corner. */
export interface VrPanelCell {
    column: number;
    row: number;
}

export type VrPanelPosition = VrPanelSlot | VrPanelCell;

export interface VrPanelGrid {
    columns: number;
    rows: number;
}

export interface VrPanel extends VrPanelCell {
    tab: string;
    submenu?: string;
    columns: number;
    rows: number;
    /** Hidden panels keep their cells and size but never block other panels. */
    hidden?: boolean;
    /** Minimized panels keep their cells but only show a borderless preview (the last chat messages). */
    minimized?: boolean;
}

/** Panels that have a minimized form. */
export const MINIMIZABLE_VR_PANELS = ["chat"];

export interface VrPanelLayout {
    panels: VrPanel[];
    focused: string | null;
    grid: VrPanelGrid;
}

export interface VrPanelRect {
    left: number;
    top: number;
    width: number;
    height: number;
}

export const DEFAULT_VR_PANEL_GRID: VrPanelGrid = { columns: 3, rows: 3 };
export const EMPTY_VR_PANEL_LAYOUT: VrPanelLayout = { panels: [], focused: null, grid: DEFAULT_VR_PANEL_GRID };

const OPENING_ORDER: VrPanelSlot[] = [
    "center", "left", "right", "top-left", "top-right", "bottom-left", "bottom-right", "top", "bottom",
];
const AREA_LEFT = 1.5;
const AREA_WIDTH = 97;
const AREA_TOP = 3;
const AREA_HEIGHT = 94;

export function emptyVrPanelLayout(grid: VrPanelGrid = DEFAULT_VR_PANEL_GRID): VrPanelLayout {
    return { panels: [], focused: null, grid };
}

export function isVrPanelSlot(value: unknown): value is VrPanelSlot {
    return typeof value === "string" && (VR_PANEL_SLOTS as readonly string[]).includes(value);
}

export function isVrPanelDirection(value: unknown): value is VrPanelDirection {
    return typeof value === "string" && (VR_PANEL_DIRECTIONS as readonly string[]).includes(value);
}

function isGridSize(value: unknown): value is number {
    return Number.isInteger(value) && (value as number) >= 1 && (value as number) <= MAX_VR_PANEL_GRID;
}

export function isVrPanelGrid(value: unknown): value is VrPanelGrid {
    const grid = value as VrPanelGrid | null;
    return !!grid && isGridSize(grid.columns) && isGridSize(grid.rows);
}

export function isVrPanelLayout(value: unknown): value is VrPanelLayout {
    const layout = value as VrPanelLayout | null;
    if (!layout || !isVrPanelGrid(layout.grid) || !Array.isArray(layout.panels)) return false;
    const { panels, grid, focused } = layout;
    const tabs = new Set<string>();
    for (const [index, panel] of panels.entries()) {
        if (!panel || typeof panel.tab !== "string" || !panel.tab || tabs.has(panel.tab)
            || (panel.submenu !== undefined && typeof panel.submenu !== "string")
            || (panel.hidden !== undefined && typeof panel.hidden !== "boolean")
            || (panel.minimized !== undefined && typeof panel.minimized !== "boolean")
            || !Number.isInteger(panel.column) || panel.column < 0 || !isGridSize(panel.columns)
            || !Number.isInteger(panel.row) || panel.row < 0 || !isGridSize(panel.rows)
            || panel.column + panel.columns > grid.columns || panel.row + panel.rows > grid.rows
            || panels.slice(0, index).some(other => overlaps(other, panel))) return false;
        tabs.add(panel.tab);
    }
    return focused === null || panels.some(panel => panel.tab === focused && !panel.hidden);
}

export class VrPanelConflict extends Error {
    constructor(public readonly tabs: string[], hiding: string[] = []) {
        super(`Cells already occupied by: ${tabs.join(", ")}. `
            + (hiding.length ? `There is no room left for ${hiding.join(", ")}: confirming hides them`
                + (hiding.length < tabs.length ? " and moves the others" : "") + ". "
                : "Confirming moves these panels. ")
            + "Confirm or cancel.");
    }
}

/** The requested cell would push the panel, at its current size, past the edge of the grid. */
export class VrPanelOutOfBounds extends VrPanelConflict {
    constructor(tab: string, requested: VrPanelCell, size: VrPanelGrid, fitted: VrPanelCell & VrPanelGrid) {
        super([]);
        const at = (cell: VrPanelCell) => `cell ${cell.column + 1},${cell.row + 1}`;
        const resized = fitted.columns !== size.columns || fitted.rows !== size.rows;
        this.message = `The ${tab} panel (${size.columns}x${size.rows} cells) does not fit at ${at(requested)}. `
            + (resized && fitted.column === requested.column && fitted.row === requested.row
                ? `Confirm placing it at ${at(requested)} reduced to ${fitted.columns}x${fitted.rows}, or cancel.`
                : `Confirm placing it at ${at(fitted)} as ${fitted.columns}x${fitted.rows} instead, or cancel.`);
    }
}

const clamp = (value: number, max: number) => Math.max(0, Math.min(value, max));

function resolve(position: VrPanelPosition, columns: number, rows: number, grid: VrPanelGrid): VrPanelCell {
    if (typeof position !== "string") {
        return { column: clamp(position.column, grid.columns - columns), row: clamp(position.row, grid.rows - rows) };
    }
    const free = { x: grid.columns - columns, y: grid.rows - rows };
    return {
        column: position.endsWith("left") ? 0 : position.endsWith("right") ? free.x : Math.floor(free.x / 2),
        row: position.startsWith("top") ? 0 : position.startsWith("bottom") ? free.y : Math.floor(free.y / 2),
    };
}

/** Hidden panels never collide with anything. */
function overlaps(a: VrPanel, b: VrPanel): boolean {
    return !a.hidden && !b.hidden && a.column < b.column + b.columns && b.column < a.column + a.columns
        && a.row < b.row + b.rows && b.row < a.row + a.rows;
}

/** Named anchors first, then every remaining cell from the upper left. */
function candidates(panel: VrPanel, grid: VrPanelGrid, preferred: VrPanelCell[] = []): VrPanelCell[] {
    const cells = [...preferred, ...OPENING_ORDER.map(slot => resolve(slot, panel.columns, panel.rows, grid))];
    for (let row = 0; row <= grid.rows - panel.rows; row++) {
        for (let column = 0; column <= grid.columns - panel.columns; column++) cells.push({ column, row });
    }
    const seen = new Set<string>();
    return cells.filter(cell => {
        const key = `${cell.column},${cell.row}`;
        const fits = cell.column >= 0 && cell.row >= 0
            && cell.column + panel.columns <= grid.columns && cell.row + panel.rows <= grid.rows;
        if (!fits || seen.has(key)) return false;
        seen.add(key);
        return true;
    });
}

function relocate(panels: VrPanel[], placed: VrPanel[], grid: VrPanelGrid, preferred: VrPanelCell[] = []): VrPanel[] | null {
    if (!panels.length) return placed;
    const area = (list: VrPanel[]) => list.reduce((sum, panel) => sum + (panel.hidden ? 0 : panel.columns * panel.rows), 0);
    if (area(panels) + area(placed) > grid.columns * grid.rows) return null;
    const [panel, ...rest] = panels;
    for (const cell of candidates(panel, grid, [{ column: panel.column, row: panel.row }, ...preferred])) {
        const candidate = { ...panel, ...cell };
        if (placed.some(other => overlaps(candidate, other))) continue;
        const result = relocate(rest, [...placed, candidate], grid, preferred);
        if (result) return result;
    }
    return null;
}

/**
 * Moves the displaced panels to free cells; panels that cannot fit anywhere are hidden where they were.
 * Tries to keep every panel first, then keeps them in priority order.
 */
function displace(panels: VrPanel[], placed: VrPanel[], grid: VrPanelGrid, preferred: VrPanelCell[] = [])
    : { placed: VrPanel[], hidden: string[] } {
    const all = relocate(panels, placed, grid, preferred);
    if (all) return { placed: all, hidden: [] };
    const hidden: string[] = [];
    let kept = placed;
    for (const panel of panels) {
        const free = candidates(panel, grid, [{ column: panel.column, row: panel.row }, ...preferred])
            .map(cell => ({ ...panel, ...cell }))
            .find(candidate => !kept.some(other => overlaps(candidate, other)));
        if (free) kept = [...kept, free];
        else {
            kept = [...kept, { ...panel, hidden: true }];
            hidden.push(panel.tab);
        }
    }
    return { placed: kept, hidden };
}

function ordered(order: VrPanel[], placed: VrPanel[]): VrPanel[] {
    return order.flatMap(original => placed.find(other => other.tab === original.tab) ?? []);
}

function lastVisible(panels: VrPanel[]): string | null {
    return panels.filter(panel => !panel.hidden).at(-1)?.tab ?? null;
}

/**
 * Shows a panel. Occupied cells are only freed, by moving or hiding the other panels, when relocation is allowed.
 * Revealing a hidden panel simply hides the visible panels it covers, so panels can share cells one at a time.
 */
function settle(layout: VrPanelLayout, target: VrPanel, allowRelocation: boolean, previous?: VrPanelCell,
    reveal = false): VrPanelLayout {
    const { hidden: _, ...panel } = target;
    const others = layout.panels.filter(other => other.tab !== panel.tab);
    const conflicts = others.filter(other => overlaps(panel, other));
    const exists = layout.panels.some(other => other.tab === panel.tab);
    const order = exists ? layout.panels : [...layout.panels, panel];
    if (reveal) {
        const placed = [panel, ...others.map(other => conflicts.includes(other) ? { ...other, hidden: true } : other)];
        return { ...layout, panels: ordered(order, placed), focused: panel.tab };
    }
    const fixed = others.filter(other => !conflicts.includes(other));
    const result = displace(conflicts, [panel, ...fixed], layout.grid,
        previous ? [{ column: previous.column, row: previous.row }] : []);
    if (conflicts.length && !allowRelocation) throw new VrPanelConflict(conflicts.map(other => other.tab), result.hidden);
    return { ...layout, panels: ordered(order, result.placed), focused: panel.tab };
}

function checkSpan(size: number | undefined, max: number, name: string): void {
    if (size !== undefined && (!Number.isInteger(size) || size < 1 || size > max)) {
        throw new Error(`Panel ${name} must be between 1 and ${max} cells in the current grid.`);
    }
}

export function showVrPanel(layout: VrPanelLayout, tab: string, submenu?: string, position?: VrPanelPosition,
    columns?: number, rows?: number, allowRelocation = false): VrPanelLayout {
    const grid = layout.grid;
    checkSpan(columns, grid.columns, "width");
    checkSpan(rows, grid.rows, "height");
    if (position && typeof position !== "string" && (!Number.isInteger(position.column) || !Number.isInteger(position.row)
        || position.column < 0 || position.row < 0 || position.column >= grid.columns || position.row >= grid.rows)) {
        throw new Error(`Cell must be within the ${grid.columns} x ${grid.rows} grid.`);
    }
    const existing = layout.panels.find(panel => panel.tab === tab);
    // A new panel covers about a third of the canvas, so finer grids do not make it tiny.
    let width = columns ?? existing?.columns ?? Math.max(1, Math.round(grid.columns / 3));
    let height = rows ?? existing?.rows ?? Math.max(1, Math.round(grid.rows / 3));
    let cell: VrPanelCell | undefined;
    if (position && typeof position !== "string") {
        // The requested cell wins over a kept or default size; a size spoken in the same request is kept instead.
        const fitted = {
            columns: columns ?? Math.min(width, grid.columns - position.column),
            rows: rows ?? Math.min(height, grid.rows - position.row),
        };
        cell = resolve(position, fitted.columns, fitted.rows, grid);
        if (cell.column !== position.column || fitted.columns !== width
            || cell.row !== position.row || fitted.rows !== height) {
            if (!allowRelocation) {
                throw new VrPanelOutOfBounds(tab, position, { columns: width, rows: height }, { ...cell, ...fitted });
            }
            ({ columns: width, rows: height } = fitted);
        }
    }
    const { minimized: _, ...kept } = existing ?? ({} as Partial<VrPanel>);
    // Showing a panel again always brings back its full size.
    const base = { ...kept, tab, ...(submenu ? { submenu } : {}), columns: width, rows: height };
    if (!cell && position) {
        cell = resolve(position, width, height, grid);
    } else if (!cell && existing) {
        cell = resolve({ column: existing.column, row: existing.row }, width, height, grid);
    } else if (!cell) {
        const others = layout.panels;
        const free = candidates({ ...base, column: 0, row: 0 }, grid)
            .find(candidate => !others.some(other => overlaps({ ...base, ...candidate }, other)));
        if (!free) throw new Error("No free rectangle fits this panel. Close or shrink another panel first.");
        cell = free;
    }
    const previous = existing ? { column: existing.column, row: existing.row } : undefined;
    return settle(layout, { ...base, ...cell }, allowRelocation, previous, existing?.hidden === true);
}

export function placeVrPanel(layout: VrPanelLayout, tab: string, position: VrPanelPosition,
    columns?: number, rows?: number, allowRelocation = false): VrPanelLayout {
    return showVrPanel(layout, tab, undefined, position, columns, rows, allowRelocation);
}

/**
 * Moves one edge of a displayed panel by whole cells; the opposite edge stays where it is.
 * Positive cells grow the panel on that side, negative cells shrink it from that side.
 */
export function resizeVrPanelEdge(layout: VrPanelLayout, tab: string, direction: VrPanelDirection, cells: number,
    allowRelocation = false): VrPanelLayout {
    const panel = layout.panels.find(other => other.tab === tab);
    if (!panel) throw new Error(`The ${tab} panel is not displayed.`);
    if (!Number.isInteger(cells) || cells === 0) throw new Error("The size must change by at least one cell.");
    const next = { ...panel };
    if (direction === "left") Object.assign(next, { column: panel.column - cells, columns: panel.columns + cells });
    if (direction === "right") next.columns += cells;
    if (direction === "up") Object.assign(next, { row: panel.row - cells, rows: panel.rows + cells });
    if (direction === "down") next.rows += cells;
    if (next.columns < 1 || next.rows < 1) {
        throw new Error(`The ${tab} panel cannot shrink below one cell.`);
    }
    if (next.column < 0 || next.row < 0 || next.column + next.columns > layout.grid.columns
        || next.row + next.rows > layout.grid.rows) {
        throw new Error(`The ${tab} panel cannot grow ${direction} beyond the edge of the grid.`);
    }
    if (panel.hidden) return { ...layout, panels: layout.panels.map(other => other === panel ? next : other) };
    return settle(layout, next, allowRelocation, panel);
}

/** Shifts a displayed panel by whole cells in one direction, keeping its size. */
export function shiftVrPanel(layout: VrPanelLayout, tab: string, direction: VrPanelDirection, cells: number,
    allowRelocation = false): VrPanelLayout {
    const panel = layout.panels.find(other => other.tab === tab);
    if (!panel) throw new Error(`The ${tab} panel is not displayed.`);
    if (!Number.isInteger(cells) || cells < 1) throw new Error("The panel must move by at least one cell.");
    const next = { ...panel };
    if (direction === "left") next.column -= cells;
    if (direction === "right") next.column += cells;
    if (direction === "up") next.row -= cells;
    if (direction === "down") next.row += cells;
    if (next.column < 0 || next.row < 0 || next.column + next.columns > layout.grid.columns
        || next.row + next.rows > layout.grid.rows) {
        throw new Error(`The ${tab} panel cannot move ${direction} beyond the edge of the grid.`);
    }
    if (panel.hidden) return { ...layout, panels: layout.panels.map(other => other === panel ? next : other) };
    return settle(layout, next, allowRelocation, panel);
}

/** Changes the grid, scaling every panel so it keeps roughly the same size and relative position. */
export function setVrPanelGrid(layout: VrPanelLayout, grid: VrPanelGrid, allowRelocation = false): VrPanelLayout {
    if (!isVrPanelGrid(grid)) throw new Error(`The grid must have 1 to ${MAX_VR_PANEL_GRID} columns and rows.`);
    const old = layout.grid;
    if (old.columns === grid.columns && old.rows === grid.rows) return layout;
    const scale = (start: number, span: number, from: number, to: number) => {
        const size = Math.max(1, Math.min(to, Math.round(span * to / from)));
        const relative = from > span ? start / (from - span) : 0.5;
        return { start: Math.round(relative * (to - size)), size };
    };
    const scaled = layout.panels.map(panel => {
        const x = scale(panel.column, panel.columns, old.columns, grid.columns);
        const y = scale(panel.row, panel.rows, old.rows, grid.rows);
        return { ...panel, column: x.start, columns: x.size, row: y.start, rows: y.size };
    });
    const priority = [...scaled].sort((a, b) => Number(b.tab === layout.focused) - Number(a.tab === layout.focused));
    const kept: VrPanel[] = [];
    const conflicts: VrPanel[] = [];
    for (const panel of priority) (kept.some(other => overlaps(panel, other)) ? conflicts : kept).push(panel);
    const result = displace(conflicts, kept, grid);
    if (conflicts.length && !allowRelocation) throw new VrPanelConflict(conflicts.map(panel => panel.tab), result.hidden);
    const panels = ordered(layout.panels, result.placed);
    const focused = panels.some(panel => panel.tab === layout.focused && !panel.hidden) ? layout.focused : lastVisible(panels);
    return { ...layout, grid, panels, focused };
}

export function closeVrPanel(layout: VrPanelLayout, tab: string): VrPanelLayout {
    const panels = layout.panels.filter(panel => panel.tab !== tab);
    const focused = layout.focused === tab ? lastVisible(panels) : layout.focused;
    return { ...layout, panels, focused };
}

/** Hides a panel but remembers its cells and size; showing it again hides whatever visible panel covers them. */
export function hideVrPanel(layout: VrPanelLayout, tab: string): VrPanelLayout {
    if (!layout.panels.some(panel => panel.tab === tab)) throw new Error(`The ${tab} panel is not displayed.`);
    const panels = layout.panels.map(panel => panel.tab === tab ? { ...panel, hidden: true } : panel);
    const focused = layout.focused === tab ? lastVisible(panels) : layout.focused;
    return { ...layout, panels, focused };
}

/** Minimizes a panel in place, or restores its full size; a closed or hidden panel is shown first. */
export function minimizeVrPanel(layout: VrPanelLayout, tab: string, minimized: boolean,
    allowRelocation = false): VrPanelLayout {
    if (!MINIMIZABLE_VR_PANELS.includes(tab)) throw new Error(`The ${tab} panel cannot be minimized.`);
    const shown = showVrPanel(layout, tab, undefined, undefined, undefined, undefined, allowRelocation);
    if (!minimized) return shown;
    return { ...shown, panels: shown.panels.map(panel => panel.tab === tab ? { ...panel, minimized: true } : panel) };
}

export function hasVisibleVrPanels(layout: VrPanelLayout): boolean {
    return layout.panels.some(panel => !panel.hidden);
}

export function vrPanelCellRects(layout: VrPanelLayout): VrPanelRect[] {
    const { columns, rows } = layout.grid;
    return Array.from({ length: columns * rows }, (_, index) => vrPanelRect(layout, {
        column: index % columns, row: Math.floor(index / columns), columns: 1, rows: 1,
    }));
}

export function vrPanelRect(layout: VrPanelLayout, panel: VrPanelCell & VrPanelGrid): VrPanelRect {
    const { columns, rows } = layout.grid;
    // Gaps shrink on fine grids so the cells keep most of the canvas.
    const gapX = columns > 1 ? Math.min(3.5, 7 / (columns - 1)) : 0;
    const gapY = rows > 1 ? Math.min(2, 4 / (rows - 1)) : 0;
    const cellWidth = (AREA_WIDTH - gapX * (columns - 1)) / columns;
    const cellHeight = (AREA_HEIGHT - gapY * (rows - 1)) / rows;
    return {
        left: AREA_LEFT + panel.column * (cellWidth + gapX),
        top: AREA_TOP + panel.row * (cellHeight + gapY),
        width: panel.columns * cellWidth + (panel.columns - 1) * gapX,
        height: panel.rows * cellHeight + (panel.rows - 1) * gapY,
    };
}
