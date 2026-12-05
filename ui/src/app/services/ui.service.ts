import {Injectable, NgZone, OnDestroy} from "@angular/core";
import {BaseMessage, TauriService} from "./tauri.service";
import {BehaviorSubject, Subject, Subscription} from "rxjs";
import type {ConfigMessage, RunningConfigMessage} from "./config.service";
import {
    closeVrPanel, DEFAULT_VR_PANEL_GRID, hasVisibleVrPanels, hideVrPanel, EMPTY_VR_PANEL_LAYOUT, emptyVrPanelLayout, isVrPanelDirection, isVrPanelGrid,
    isVrPanelLayout, isVrPanelSlot, minimizeVrPanel, placeVrPanel, resizeVrPanelEdge, setVrPanelGrid, shiftVrPanel, showVrPanel, VrPanelConflict, VrPanelGrid,
    VrPanel, VrPanelLayout, VrPanelPosition,
} from "../main-view/vr-panel-layout";

const VR_PANEL_LAYOUT_KEY = "covas.ui.vr-panel-layout";

export interface UISectionRequest {
    request_id: string;
    expanded: boolean;
    name?: string;
    index?: number;
}

export interface UIMessage extends BaseMessage {
    type: "ui",
    show?: string,
    submenu?: string,
    scroll?: "top" | "up" | "down" | "bottom",
    /** VR panel to scroll; the focused panel when omitted. */
    scroll_tab?: string,
    visible?: boolean,
    section?: UISectionRequest,
    slot?: string,
    /** One-based target cell, counted from the left (column) and from the top (row). */
    column?: number,
    row?: number,
    columns?: number,
    rows?: number,
    panel_request_id?: string,
    allow_relocation?: boolean,
    panel?: {
        operation: "place" | "close" | "hide" | "resize" | "shift" | "grid" | "list" | "minimize",
        tab?: string,
        /** "minimize" only: true minimizes the panel, false restores its full size. */
        minimized?: boolean,
        slot?: string,
        column?: number,
        row?: number,
        direction?: string,
        cells?: number,
        columns?: number,
        rows?: number,
    },
}

function panelPosition(source: { slot?: string, column?: number, row?: number }): VrPanelPosition | undefined {
    if (isVrPanelSlot(source.slot)) return source.slot;
    if (source.column !== undefined || source.row !== undefined) {
        return { column: (source.column ?? NaN) - 1, row: (source.row ?? NaN) - 1 };
    }
    return undefined;
}

export interface UIPanelResult {
    request_id: string;
    success: boolean;
    error?: string;
    confirmation_required?: boolean;
    /** Visible panels hidden by this request: no free cells were left, or a hidden panel was shown over them. */
    hidden?: string[];
    /** Answer to a "list" request: panels with one-based cells. */
    panels?: VrPanel[];
}

type UIChange = Pick<UIMessage, "type" | "show" | "submenu" | "scroll" | "scroll_tab">;
type NavigationMessage = { type: "request-current" }
    | { type: "navigation"; navigation: UIChange }
    | { type: "visibility"; visible: boolean }
    | { type: "adjustment"; previousVisible: boolean }
    | { type: "panels"; layout: VrPanelLayout };

@Injectable({
    providedIn: "root",
})
export class UIService implements OnDestroy {
    private changeUISubject = new BehaviorSubject<UIChange | null>(null);
    private currentNavigation: UIChange | null = null;
    public changeUI$ = this.changeUISubject.asObservable();
    private readonly sectionRequests = new Subject<UISectionRequest>();
    public readonly sectionRequests$ = this.sectionRequests.asObservable();
    private readonly overlayInterfaceVisibleSubject = new BehaviorSubject(true);
    private panelsSelected = false;
    private panelsRunning = false;
    private visibilityBeforeAdjustment: boolean | null = null;
    public readonly overlayInterfaceVisible$ = this.overlayInterfaceVisibleSubject.asObservable();
    private readonly vrAdjustmentActiveSubject = new BehaviorSubject(false);
    public readonly vrAdjustmentActive$ = this.vrAdjustmentActiveSubject.asObservable();
    private readonly vrPanelsSubject = new BehaviorSubject<VrPanelLayout>(EMPTY_VR_PANEL_LAYOUT);
    public readonly vrPanels$ = this.vrPanelsSubject.asObservable();
    private readonly panelResults = new Subject<UIPanelResult>();
    public readonly panelResults$ = this.panelResults.asObservable();
    // Only the desktop applies backend panel requests and writes the saved layout.
    private readonly isOverlayWindow = window.location.hash.startsWith("#/overlay");
    private readonly navigation = new BroadcastChannel("covas-ui-navigation");

    private readonly subscription: Subscription;

    constructor(private tauriService: TauriService, zone: NgZone) {
        this.subscription = tauriService.output$.subscribe((message) => {
            if (message.type === "config" || message.type === "running_config") {
                const config = (message as ConfigMessage | RunningConfigMessage).config;
                const panels = config.overlay_mode === "vr-full" && config.overlay_vr_full_layout === "panels";
                const grid = { columns: config.overlay_vr_panel_grid_columns, rows: config.overlay_vr_panel_grid_rows };
                const nextGrid: VrPanelGrid = isVrPanelGrid(grid) ? grid : DEFAULT_VR_PANEL_GRID;
                this.panelsRunning = panels && message.type === "running_config";
                if (panels !== this.panelsSelected) {
                    this.panelsSelected = panels;
                    if (!panels) {
                        this.visibilityBeforeAdjustment = null;
                        this.vrAdjustmentActiveSubject.next(false);
                        this.vrPanelsSubject.next(emptyVrPanelLayout(nextGrid));
                        this.overlayInterfaceVisibleSubject.next(true);
                    } else if (!this.isOverlayWindow) {
                        this.setPanelLayout(this.restorePanelLayout(nextGrid));
                        this.sharePanelLayout();
                    }
                } else if (panels && !this.isOverlayWindow) {
                    this.applyConfiguredGrid(nextGrid);
                }
                this.updatePanelVisibility();
            }
            if (message.type === "backend_process_state" && this.panelsSelected) {
                this.visibilityBeforeAdjustment = null;
                this.vrAdjustmentActiveSubject.next(false);
                this.panelsRunning = false;
                this.updatePanelVisibility();
            }
            if (message.type === "vr_placement_state") {
                if (message["active"] === true) {
                    this.vrAdjustmentActiveSubject.next(true);
                    this.visibilityBeforeAdjustment ??= this.overlayInterfaceVisibleSubject.value;
                    this.overlayInterfaceVisibleSubject.next(true);
                } else if (message["active"] === false) {
                    this.vrAdjustmentActiveSubject.next(false);
                    if (this.visibilityBeforeAdjustment !== null) {
                        const previousVisible = this.visibilityBeforeAdjustment;
                        this.visibilityBeforeAdjustment = null;
                        if (this.panelsSelected) this.updatePanelVisibility();
                        else this.overlayInterfaceVisibleSubject.next(previousVisible);
                    }
                }
            }
            if (message.type == 'ui') {
                const msg = message as UIMessage;
                if (msg.section) this.sectionRequests.next(msg.section);
                if (this.panelsSelected) {
                    if (this.isOverlayWindow && msg.show) return; // Wait for the desktop to accept this navigation.
                    if (!this.isOverlayWindow && !this.updatePanels(msg)) return;
                } else if (typeof msg.visible === "boolean" && this.visibilityBeforeAdjustment === null) {
                    this.overlayInterfaceVisibleSubject.next(msg.visible);
                }
                if (msg.show || msg.scroll) {
                    if (msg.show) {
                        this.currentNavigation = msg;
                        if (this.panelsSelected) {
                            this.navigation.postMessage({ type: "navigation", navigation: msg } satisfies NavigationMessage);
                        }
                    }
                    this.changeUISubject.next(msg);
                }
            }
        })
        this.navigation.onmessage = (event: MessageEvent<NavigationMessage>) => zone.run(() => {
            if (event.data.type === "request-current") {
                const navigation = this.currentNavigation;
                if (navigation?.show) {
                    this.navigation.postMessage({ type: "navigation", navigation } satisfies NavigationMessage);
                }
                if (this.visibilityBeforeAdjustment !== null) {
                    this.navigation.postMessage({
                        type: "adjustment", previousVisible: this.visibilityBeforeAdjustment,
                    } satisfies NavigationMessage);
                }
                if (this.panelsSelected && !this.isOverlayWindow) this.sharePanelLayout();
                this.navigation.postMessage({
                    type: "visibility", visible: this.overlayInterfaceVisibleSubject.value,
                } satisfies NavigationMessage);
            } else if (event.data.type === "panels") {
                if (this.isOverlayWindow) this.setPanelLayout(event.data.layout);
            } else if (event.data.type === "navigation") {
                this.currentNavigation = event.data.navigation;
                this.changeUISubject.next(event.data.navigation);
            } else if (event.data.type === "visibility") {
                if (!this.panelsSelected && this.visibilityBeforeAdjustment === null) {
                    this.overlayInterfaceVisibleSubject.next(event.data.visible);
                }
            } else if (event.data.type === "adjustment") {
                this.vrAdjustmentActiveSubject.next(true);
                this.visibilityBeforeAdjustment = event.data.previousVisible;
                this.overlayInterfaceVisibleSubject.next(true);
            }
        });
        this.navigation.postMessage({ type: "request-current" } satisfies NavigationMessage);
    }

    private updatePanels(msg: UIMessage): boolean {
        const layout = this.vrPanelsSubject.value;
        if (msg.panel?.operation === "list") {
            if (msg.panel_request_id) this.panelResults.next({
                request_id: msg.panel_request_id, success: true,
                panels: layout.panels.map(panel => ({ ...panel, column: panel.column + 1, row: panel.row + 1 })),
            });
            return true;
        }
        let next: VrPanelLayout;
        try {
            next = this.applyPanelMessage(msg, layout);
        } catch (error) {
            const message = error instanceof Error ? error.message : String(error);
            console.error("Could not change VR panel layout:", error);
            if (msg.panel_request_id) this.panelResults.next({
                request_id: msg.panel_request_id, success: false, error: message,
                confirmation_required: error instanceof VrPanelConflict,
            });
            return false;
        }
        if (next !== layout) this.savePanelLayout(next);
        const visible = new Set(next.panels.filter(panel => !panel.hidden).map(panel => panel.tab));
        const hidden = layout.panels.filter(panel => !panel.hidden && !visible.has(panel.tab)).map(panel => panel.tab)
            .filter(tab => !(["close", "hide"].includes(msg.panel?.operation ?? "") && tab === msg.panel?.tab));
        if (msg.panel_request_id) this.panelResults.next({
            request_id: msg.panel_request_id, success: true, ...(hidden.length ? { hidden } : {}),
        });
        return true;
    }

    private restorePanelLayout(grid: VrPanelGrid): VrPanelLayout {
        try {
            const stored = localStorage.getItem(VR_PANEL_LAYOUT_KEY);
            if (stored !== null) {
                const layout: unknown = JSON.parse(stored);
                if (!isVrPanelLayout(layout)) throw new Error("Invalid saved VR panel layout.");
                return setVrPanelGrid(layout, grid, true);
            }
        } catch (error) {
            console.warn("Could not restore the VR panel layout:", error);
        }
        return emptyVrPanelLayout(grid);
    }

    private setPanelLayout(layout: VrPanelLayout): void {
        this.vrPanelsSubject.next(layout);
        this.updatePanelVisibility();
    }

    private updatePanelVisibility(): void {
        if (this.panelsSelected && this.visibilityBeforeAdjustment === null) {
            const visible = this.panelsRunning && hasVisibleVrPanels(this.vrPanelsSubject.value);
            if (this.overlayInterfaceVisibleSubject.value !== visible) this.overlayInterfaceVisibleSubject.next(visible);
        }
    }

    private sharePanelLayout(): void {
        this.navigation.postMessage({ type: "panels", layout: this.vrPanelsSubject.value } satisfies NavigationMessage);
    }

    private savePanelLayout(layout: VrPanelLayout): void {
        this.setPanelLayout(layout);
        try {
            localStorage.setItem(VR_PANEL_LAYOUT_KEY, JSON.stringify(layout));
        } catch (error) {
            console.error("Could not save the VR panel layout:", error);
        }
        this.sharePanelLayout();
    }

    /** A grid changed outside a voice request (settings or startup) is applied as an explicit user choice. */
    private applyConfiguredGrid(grid: VrPanelGrid): void {
        const layout = this.vrPanelsSubject.value;
        if (layout.grid.columns === grid.columns && layout.grid.rows === grid.rows) return;
        try {
            this.savePanelLayout(setVrPanelGrid(layout, grid, true));
        } catch (error) {
            console.error("Could not apply the configured VR panel grid:", error);
        }
    }

    private applyPanelMessage(msg: UIMessage, layout: VrPanelLayout): VrPanelLayout {
        const relocate = msg.allow_relocation === true;
        const panel = msg.panel;
        const position = panel ? panelPosition(panel) : undefined;
        if (msg.visible === false && this.visibilityBeforeAdjustment === null) {
            return emptyVrPanelLayout(layout.grid);
        } else if (msg.show) {
            return showVrPanel(layout, msg.show, msg.submenu, panelPosition(msg), msg.columns, msg.rows, relocate);
        } else if (panel?.operation === "place" && panel.tab && position) {
            return placeVrPanel(layout, panel.tab, position, msg.columns, msg.rows, relocate);
        } else if (panel?.operation === "resize" && panel.tab) {
            if (!isVrPanelDirection(panel.direction)) throw new Error(`Unknown direction '${panel.direction}'.`);
            return resizeVrPanelEdge(layout, panel.tab, panel.direction, panel.cells ?? 1, relocate);
        } else if (panel?.operation === "shift" && panel.tab) {
            if (!isVrPanelDirection(panel.direction)) throw new Error(`Unknown direction '${panel.direction}'.`);
            return shiftVrPanel(layout, panel.tab, panel.direction, panel.cells ?? 1, relocate);
        } else if (panel?.operation === "grid") {
            const grid = { columns: panel.columns, rows: panel.rows };
            if (!isVrPanelGrid(grid)) throw new Error("Invalid VR panel grid.");
            return setVrPanelGrid(layout, grid, relocate);
        } else if (panel?.operation === "minimize" && panel.tab) {
            return minimizeVrPanel(layout, panel.tab, panel.minimized !== false, relocate);
        } else if ((panel?.operation === "close" || panel?.operation === "hide") && panel.tab) {
            return panel.operation === "close" ? closeVrPanel(layout, panel.tab) : hideVrPanel(layout, panel.tab);
        }
        return layout;
    }

    public showTab(tabName: string, submenu?: string) {
        const navigation: UIChange = { type: "ui", show: tabName, submenu };
        this.currentNavigation = navigation;
        this.changeUISubject.next(navigation);
        this.navigation.postMessage({ type: "navigation", navigation } satisfies NavigationMessage);
    }

    ngOnDestroy(): void {
        this.subscription.unsubscribe();
        this.navigation.close();
    }
}
