import {Injectable, NgZone, OnDestroy} from "@angular/core";
import {BaseMessage, TauriService} from "./tauri.service";
import {BehaviorSubject, Subject, Subscription} from "rxjs";
import type {ConfigMessage, RunningConfigMessage} from "./config.service";
import {
    closeVrPanel, EMPTY_VR_PANEL_LAYOUT, isVrPanelSlot, placeVrPanel, showVrPanel, VrPanelLayout,
} from "../main-view/vr-panel-layout";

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
    visible?: boolean,
    section?: UISectionRequest,
    slot?: string,
    panel?: { operation: "place" | "close", tab: string, slot?: string },
}

type UIChange = Pick<UIMessage, "type" | "show" | "submenu" | "scroll">;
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
    private visibilityBeforeAdjustment: boolean | null = null;
    public readonly overlayInterfaceVisible$ = this.overlayInterfaceVisibleSubject.asObservable();
    private readonly vrAdjustmentActiveSubject = new BehaviorSubject(false);
    public readonly vrAdjustmentActive$ = this.vrAdjustmentActiveSubject.asObservable();
    private readonly vrPanelsSubject = new BehaviorSubject<VrPanelLayout>(EMPTY_VR_PANEL_LAYOUT);
    public readonly vrPanels$ = this.vrPanelsSubject.asObservable();
    private readonly navigation = new BroadcastChannel("covas-ui-navigation");

    private readonly subscription: Subscription;

    constructor(private tauriService: TauriService, zone: NgZone) {
        this.subscription = tauriService.output$.subscribe((message) => {
            if (message.type === "config" || message.type === "running_config") {
                const config = (message as ConfigMessage | RunningConfigMessage).config;
                const panels = config.overlay_mode === "vr-full" && config.overlay_vr_full_layout === "panels";
                if (panels !== this.panelsSelected) {
                    this.panelsSelected = panels;
                    this.visibilityBeforeAdjustment = null;
                    this.vrPanelsSubject.next(EMPTY_VR_PANEL_LAYOUT);
                    this.overlayInterfaceVisibleSubject.next(!panels);
                }
            }
            if (message.type === "backend_process_state" && this.panelsSelected) {
                this.visibilityBeforeAdjustment = null;
                this.vrPanelsSubject.next(EMPTY_VR_PANEL_LAYOUT);
                this.overlayInterfaceVisibleSubject.next(false);
            }
            if (message.type === "vr_placement_state") {
                if (message["active"] === true) {
                    this.vrAdjustmentActiveSubject.next(true);
                    this.visibilityBeforeAdjustment ??= this.overlayInterfaceVisibleSubject.value;
                    this.overlayInterfaceVisibleSubject.next(true);
                } else if (message["active"] === false) {
                    this.vrAdjustmentActiveSubject.next(false);
                    if (this.visibilityBeforeAdjustment !== null) {
                        this.overlayInterfaceVisibleSubject.next(this.visibilityBeforeAdjustment);
                        this.visibilityBeforeAdjustment = null;
                    }
                }
            }
            if (message.type == 'ui') {
                const msg = message as UIMessage;
                if (msg.section) this.sectionRequests.next(msg.section);
                if (this.panelsSelected) this.updatePanels(msg);
                if (typeof msg.visible === "boolean" && this.visibilityBeforeAdjustment === null) {
                    if (!msg.visible && this.panelsSelected) this.vrPanelsSubject.next(EMPTY_VR_PANEL_LAYOUT);
                    this.overlayInterfaceVisibleSubject.next(msg.visible);
                } else if ((msg.show || msg.panel?.operation === "place") && this.panelsSelected
                    && this.visibilityBeforeAdjustment === null) {
                    this.overlayInterfaceVisibleSubject.next(true);
                }
                if (msg.show || msg.scroll) {
                    if (msg.show) this.currentNavigation = msg;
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
                if (this.vrPanelsSubject.value.panels.length) {
                    this.navigation.postMessage({
                        type: "panels", layout: this.vrPanelsSubject.value,
                    } satisfies NavigationMessage);
                }
                this.navigation.postMessage({
                    type: "visibility", visible: this.overlayInterfaceVisibleSubject.value,
                } satisfies NavigationMessage);
            } else if (event.data.type === "panels") {
                this.vrPanelsSubject.next(event.data.layout);
            } else if (event.data.type === "navigation") {
                this.currentNavigation = event.data.navigation;
                this.changeUISubject.next(event.data.navigation);
            } else if (event.data.type === "visibility") {
                if (this.visibilityBeforeAdjustment === null) this.overlayInterfaceVisibleSubject.next(event.data.visible);
            } else if (event.data.type === "adjustment") {
                this.vrAdjustmentActiveSubject.next(true);
                this.visibilityBeforeAdjustment = event.data.previousVisible;
                this.overlayInterfaceVisibleSubject.next(true);
            }
        });
        this.navigation.postMessage({ type: "request-current" } satisfies NavigationMessage);
    }

    private updatePanels(msg: UIMessage): void {
        const layout = this.vrPanelsSubject.value;
        if (msg.show) {
            this.vrPanelsSubject.next(showVrPanel(layout, msg.show, msg.submenu, isVrPanelSlot(msg.slot) ? msg.slot : undefined));
        } else if (msg.panel?.operation === "place" && isVrPanelSlot(msg.panel.slot)) {
            this.vrPanelsSubject.next(placeVrPanel(layout, msg.panel.tab, msg.panel.slot));
        } else if (msg.panel?.operation === "close") {
            const next = closeVrPanel(layout, msg.panel.tab);
            this.vrPanelsSubject.next(next);
            if (!next.panels.length && this.visibilityBeforeAdjustment === null) this.overlayInterfaceVisibleSubject.next(false);
        }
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
