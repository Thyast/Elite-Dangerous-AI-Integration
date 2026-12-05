import { ComponentFixture, TestBed } from "@angular/core/testing";
import { NO_ERRORS_SCHEMA } from "@angular/core";
import { By } from "@angular/platform-browser";
import { CommonModule } from "@angular/common";
import { NoopAnimationsModule } from "@angular/platform-browser/animations";
import { ActivatedRoute } from "@angular/router";
import { MatSnackBar } from "@angular/material/snack-bar";
import { BehaviorSubject, of, Subject } from "rxjs";
import { MainViewComponent } from "./main-view.component";
import { Config, ConfigService } from "../services/config.service";
import { TauriService } from "../services/tauri.service";
import { LoggingService } from "../services/logging.service";
import { ChatService } from "../services/chat.service";
import { ProjectionsService } from "../services/projections.service";
import { MetricsService } from "../services/metrics.service";
import { PolicyService } from "../services/policy.service";
import { UIMessage, UIPanelResult, UISectionRequest, UIService } from "../services/ui.service";
import { PluginUIService } from "../services/plugin-ui.service";
import { RegisteredUIView } from "../services/plugin-ui";
import { EMPTY_VR_PANEL_LAYOUT, emptyVrPanelLayout, minimizeVrPanel, showVrPanel, VrPanelLayout } from "./vr-panel-layout";
import { TranslateModule } from "@ngx-translate/core";
import { SettingsMenuComponent } from "../components/settings-menu/settings-menu.component";
import { MatTabsModule } from "@angular/material/tabs";
import { MatIconModule } from "@angular/material/icon";

describe("offline plugin settings tabs", () => {
    it("renders the upgrade panel inside its own tab", async () => {
        await TestBed.configureTestingModule({
            imports: [SettingsMenuComponent, NoopAnimationsModule, TranslateModule.forRoot()],
            providers: [
                { provide: ConfigService, useValue: {
                    config$: of(null), system$: of({}),
                    plugin_settings_message$: of({ has_plugin_settings: false, plugin_settings_configs: {} }),
                } },
                { provide: PolicyService, useValue: { usageDisclaimerAccepted$: of(true) } },
                { provide: MatSnackBar, useValue: { open: jasmine.createSpy("open") } },
            ],
        }).overrideComponent(SettingsMenuComponent, { set: {
            imports: [CommonModule, MatTabsModule, MatIconModule, TranslateModule],
            schemas: [NO_ERRORS_SCHEMA],
        } }).compileComponents();
        const fixture = TestBed.createComponent(SettingsMenuComponent);
        fixture.componentInstance.pluginViews = [{
            id: "upgrades", target: "plugin:ship:upgrades", pluginGuid: "ship",
            label: "Ship upgrade plan", modes: ["configuring", "running"],
            sections: [{ key: "plans", label: "Plans" }],
        }];
        fixture.detectChanges();
        const tabs = fixture.debugElement.queryAll(By.css('[role="tab"]'));
        expect(tabs.length).toBeGreaterThan(1);
        const tab = tabs[tabs.length - 1];
        expect(tab.nativeElement.textContent).toContain("Ship upgrade plan");
        tab.nativeElement.click();
        fixture.detectChanges();
        await fixture.whenStable();
        fixture.detectChanges();
        const panel = fixture.debugElement.query(By.css("app-plugin-view"));
        expect(panel).not.toBeNull();
        expect(panel.properties["view"]).toEqual(fixture.componentInstance.pluginViews[0]);
        fixture.destroy();
    });
});

describe("full VR interface lifecycle and voice navigation", () => {
    let fixture: ComponentFixture<MainViewComponent>;
    let tauri: jasmine.SpyObj<TauriService>;
    let configs: BehaviorSubject<Config | null>;
    let views: BehaviorSubject<RegisteredUIView[]>;
    let messages: BehaviorSubject<UIMessage | null>;
    let visibility: BehaviorSubject<boolean>;
    let adjusting: BehaviorSubject<boolean>;
    let sectionRequests: Subject<UISectionRequest>;
    let panelResults: Subject<UIPanelResult>;
    let shipInfo: BehaviorSubject<{ ShipIdent: string } | null>;
    let vrPanels: BehaviorSubject<VrPanelLayout>;
    let navigate: jasmine.Spy;
    let notify: jasmine.Spy;
    let storedShowEvents: string | null;
    const routeData = { overlayInterface: true };
    const plan: RegisteredUIView = {
        id: "upgrades", target: "plugin:ship:upgrades", pluginGuid: "ship",
        label: "Ship upgrade plan", sections: [{ key: "plan", label: "Plan" }],
    };

    beforeEach(async () => {
        storedShowEvents = localStorage.getItem("covas.ui.chat-show-events");
        localStorage.removeItem("covas.ui.chat-show-events");
        configs = new BehaviorSubject<Config | null>({ overlay_mode: "vr-full" } as Config);
        views = new BehaviorSubject<RegisteredUIView[]>([]);
        messages = new BehaviorSubject<UIMessage | null>(null);
        visibility = new BehaviorSubject(true);
        adjusting = new BehaviorSubject(false);
        sectionRequests = new Subject<UISectionRequest>();
        panelResults = new Subject<UIPanelResult>();
        shipInfo = new BehaviorSubject<{ ShipIdent: string } | null>(null);
        vrPanels = new BehaviorSubject<VrPanelLayout>(EMPTY_VR_PANEL_LAYOUT);
        navigate = jasmine.createSpy("showTab");
        notify = jasmine.createSpy("open");
        routeData.overlayInterface = true;
        tauri = jasmine.createSpyObj<TauriService>("TauriService", [
            "runExe", "checkForUpdates", "send_command", "createOverlay", "send_start_signal",
        ]);
        tauri.runExe.and.resolveTo([]);
        tauri.send_command.and.resolveTo();
        tauri.createOverlay.and.resolveTo();
        tauri.send_start_signal.and.resolveTo();
        Object.defineProperty(tauri, "runMode$", { value: of("running") });
        await TestBed.configureTestingModule({
            imports: [MainViewComponent, NoopAnimationsModule, TranslateModule.forRoot()],
            providers: [
                { provide: ActivatedRoute, useValue: { snapshot: { data: routeData } } },
                { provide: TauriService, useValue: tauri },
                { provide: ConfigService, useValue: { config$: configs, system$: of(null) } },
                { provide: LoggingService, useValue: { clearLogs: () => {} } },
                { provide: ChatService, useValue: { clearChat: () => {} } },
                { provide: ProjectionsService, useValue: {
                    inCombat$: of(false), currentStatus$: of(null), shipInfo$: shipInfo,
                } },
                { provide: MetricsService, useValue: {} },
                { provide: PolicyService, useValue: { usageDisclaimerAccepted$: of(true) } },
                { provide: UIService, useValue: {
                    changeUI$: messages, showTab: navigate, overlayInterfaceVisible$: visibility,
                    vrAdjustmentActive$: adjusting,
                    sectionRequests$: sectionRequests, vrPanels$: vrPanels, panelResults$: panelResults,
                } },
                { provide: PluginUIService, useValue: { views$: views } },
                { provide: MatSnackBar, useValue: { open: notify } },
            ],
        }).overrideComponent(MainViewComponent, { set: {
            imports: [CommonModule, TranslateModule], schemas: [NO_ERRORS_SCHEMA],
        } })
            .overrideProvider(MatSnackBar, { useValue: { open: notify } }).compileComponents();
    });

    afterEach(() => {
        if (storedShowEvents === null) {
            localStorage.removeItem("covas.ui.chat-show-events");
        } else {
            localStorage.setItem("covas.ui.chat-show-events", storedShowEvents);
        }
    });

    function create(): MainViewComponent {
        fixture = TestBed.createComponent(MainViewComponent);
        fixture.detectChanges();
        return fixture.componentInstance;
    }

    it("attaches to the existing assistant rather than launching or updating it again", () => {
        const component = create();
        expect(component.isOverlayInterface).toBeTrue();
        expect(tauri.runExe).not.toHaveBeenCalled();
        expect(tauri.checkForUpdates).not.toHaveBeenCalled();
        expect(tauri.send_command).toHaveBeenCalledOnceWith(jasmine.objectContaining({ type: "init_overlay" }));
    });

    it("renders no window or transient chat before its initial configuration arrives", () => {
        configs.next(null);
        create();
        const root: HTMLElement = fixture.nativeElement;
        expect(root.querySelector<HTMLElement>("main")!.style.display).toBe("none");
        expect(root.querySelector("app-overlay-view")).toBeNull();
        expect(document.documentElement.classList.contains("overlay-window")).toBeTrue();
    });

    it("passes offline plugin panels to the settings tabs instead of rendering them below settings", () => {
        const component = create();
        component.showRuntimeView = false;
        views.next([{ ...plan, modes: ["configuring", "running"] }]);
        fixture.detectChanges();
        const settings = fixture.debugElement.query(By.css("app-settings-menu"));
        expect(settings.properties["pluginViews"]).toEqual(component.configPluginViews);
        expect(fixture.debugElement.queryAll(By.css(".settings-container > app-plugin-view")).length).toBe(0);
    });

    it("keeps only the Events filter in the runtime chat without grouping controls", () => {
        create();
        const root: HTMLElement = fixture.nativeElement;
        expect(root.querySelector(".runtime-container .chat-filter-anchor")).not.toBeNull();
        expect(root.querySelector(".runtime-container .chat-events-label")).not.toBeNull();
        expect(root.querySelector(".runtime-container mat-slide-toggle")).toBeNull();
        expect(root.querySelector(".runtime-container mat-select")).toBeNull();
        expect(root.querySelector(".runtime-container .chat-settings-panel")).toBeNull();
        const controls: HTMLElement = fixture.debugElement.query(By.css(".chat-overlay-controls")).nativeElement;
        const style = getComputedStyle(controls);
        expect(style.borderBottomLeftRadius).toBe("8px");
        expect(style.borderTopLeftRadius).toBe("0px");
        expect(style.borderBottomRightRadius).toBe("0px");
        expect(style.backgroundColor).toBe("rgb(22, 22, 22)");
    });

    it("remembers the Events filter and passes it to the chat across view recreation", () => {
        const component = create();
        expect(component.showChatEvents).toBeTrue();
        component.setShowChatEvents(false);
        fixture.detectChanges();
        expect(localStorage.getItem("covas.ui.chat-show-events")).toBe("false");
        expect(fixture.debugElement.query(By.css(".chat-panel app-chat-container")).properties["showEvents"]).toBeFalse();
        fixture.destroy();

        const reopened = create();
        expect(reopened.showChatEvents).toBeFalse();
        reopened.setShowChatEvents(true);
        fixture.detectChanges();
        expect(localStorage.getItem("covas.ui.chat-show-events")).toBe("true");
        expect(fixture.debugElement.query(By.css(".chat-panel app-chat-container")).properties["showEvents"]).toBeTrue();
    });

    it("acknowledges an expansion only from the desktop and reports missing sections without claiming success", () => {
        routeData.overlayInterface = false;
        create();
        const button = document.createElement("button");
        button.dataset["uiSection"] = "Example";
        button.setAttribute("aria-expanded", "false");
        button.onclick = () => button.setAttribute("aria-expanded", "true");
        fixture.nativeElement.appendChild(button);
        sectionRequests.next({request_id: "expand", expanded: true, index: 1});
        expect(tauri.send_command).toHaveBeenCalledWith(jasmine.objectContaining({
            type: "ui_section_result", request_id: "expand", success: true, expanded: true,
        }));
        spyOn(console, "error");
        sectionRequests.next({request_id: "missing", expanded: false, name: "Missing"});
        expect(tauri.send_command).toHaveBeenCalledWith(jasmine.objectContaining({
            type: "ui_section_result", request_id: "missing", success: false,
        }));
        fixture.destroy();
        routeData.overlayInterface = true;
        create();
        tauri.send_command.calls.reset();
        sectionRequests.next({request_id: "headset", expanded: true, index: 1});
        expect(tauri.send_command).not.toHaveBeenCalled();
    });

    it("retains normal startup in the desktop window", () => {
        routeData.overlayInterface = false;
        create();
        expect(tauri.runExe).toHaveBeenCalledTimes(1);
        expect(tauri.checkForUpdates).toHaveBeenCalledTimes(1);
        expect(tauri.send_command).not.toHaveBeenCalled();
    });

    it("reports unavailable height initialization even when adaptive sizing is disabled", async () => {
        routeData.overlayInterface = false;
        const component = create();
        configs.next({ overlay_mode: "vr", overlay_vr_anchor: "world" } as Config);
        tauri.createOverlay.and.resolveTo({
            gazeZoom: { status: "disabled" },
            heightInitialization: { status: "unavailable", message: "Tracking is unavailable." },
        });
        await component.createOverlay();
        expect(notify).toHaveBeenCalledWith("vrInterface.heightUnavailable", "OK", { duration: 10000 });
    });

    it("honors voice requests arriving before a plugin has published its views", () => {
        const component = create();
        messages.next({ type: "ui", timestamp: "", index: 0, show: plan.target, submenu: "plan" });
        expect(component.selectedTabIndex).toBe(0);
        views.next([plan]);
        expect(component.selectedTabIndex).toBe(5);
        shipInfo.next({ ShipIdent: "TEST" });
        expect(component.selectedTabIndex).toBe(8);
        expect(navigate).not.toHaveBeenCalled();
    });

    it("selects built-in tabs on voice commands and broadcasts manual tab changes", () => {
        const component = create();
        messages.next({ type: "ui", timestamp: "", index: 0, show: "navigation", submenu: "route" });
        expect(component.selectedTabIndex).toBe(1);
        component.onTabSelected(1);
        expect(navigate).not.toHaveBeenCalled();
        component.onTabSelected(2);
        expect(navigate).toHaveBeenCalledOnceWith("logbook");
    });

    it("passes full-interface content to Electron even with the lightweight overlay switches off", async () => {
        routeData.overlayInterface = false;
        const component = create();
        component.config = {
            overlay_mode: "vr-full",
            overlay_vr_gaze_reduction_factor: 5, overlay_vr_gaze_reduced_opacity: 0.4,
            overlay_vr_anchor: "world",
            overlay_show_avatar: false, overlay_show_chat: false, overlay_show_hud: false,
        } as Config;
        await component.start();
        expect(tauri.createOverlay).toHaveBeenCalledOnceWith(jasmine.objectContaining({
            mode: "vr-full", vrContent: "interface", vrGazeZoom: true, vrGazeReductionFactor: 5,
            vrGazeReducedOpacity: 0.4, vrAnchor: "world",
        }));
        expect(tauri.send_start_signal).toHaveBeenCalled();
    });

    it("starts the full window with its last ship settings, independently of the HUD placement", async () => {
        routeData.overlayInterface = false;
        const component = create();
        const config = { overlay_mode: "vr-full" } as Config;
        component.config = {
            ...config,
            overlay_mode: "vr-full", overlay_vr_anchor: "head", overlay_vr_vertical_offset: 0.8,
            overlay_vr_gaze_reduction_factor: 9,
            overlay_vr_full_last: {
                overlay_vr_vertical_offset: -0.3, overlay_vr_size_meters: 1.2,
                overlay_vr_gaze_reduction_factor: 1, overlay_vr_gaze_reduced_opacity: 0.4,
            },
        };
        await component.createOverlay();
        expect(tauri.createOverlay).toHaveBeenCalledOnceWith(jasmine.objectContaining({
            mode: "vr-full", vrContent: "interface", vrAnchor: "world",
            vrVerticalOffset: -0.3, vrSizeMeters: 1.2, vrGazeZoom: false,
            vrGazeReductionFactor: 1, vrGazeReducedOpacity: 0.4,
        }));
    });

    it("starts panels with their own centered settings, not the saved full-window position", async () => {
        routeData.overlayInterface = false;
        const component = create();
        component.config = {
            ...component.config!,
            overlay_mode: "vr-full", overlay_vr_full_layout: "panels",
            overlay_vr_horizontal_offset: -0.15, overlay_vr_vertical_offset: -1.1,
            overlay_vr_full_last: {
                overlay_vr_horizontal_offset: -0.15, overlay_vr_vertical_offset: -0.55,
                overlay_vr_tilt_degrees: -35, overlay_vr_yaw_degrees: 25,
                overlay_vr_gaze_reduction_factor: 8,
            },
        };
        await component.createOverlay();
        expect(tauri.createOverlay).toHaveBeenCalledWith(jasmine.objectContaining({
            mode: "vr-full", vrAnchor: "world",
            vrHorizontalOffset: 0, vrVerticalOffset: 0, vrTiltDegrees: 0, vrYawDegrees: 0,
            vrGazeReductionFactor: 1, vrLayout: "panels", vrSizeMeters: 2.4,
        }));
        component.config.overlay_vr_panel_last = { overlay_vr_size_meters: 1.2 };
        await component.createOverlay();
        expect(tauri.createOverlay.calls.mostRecent().args[0].vrSizeMeters).toBe(1.2);
    });

    it("hides only the VR GUI and restores its selected plugin tab without restarting", () => {
        const component = create();
        views.next([plan]);
        messages.next({ type: "ui", timestamp: "", index: 0, show: plan.target, submenu: "plan" });
        const selected = component.selectedTabIndex;
        visibility.next(false);
        expect(component.showOverlayChat).toBeTrue();
        expect(document.documentElement.classList.contains("overlay-window")).toBeTrue();
        expect(component.selectedTabIndex).toBe(selected);
        visibility.next(true);
        expect(component.showOverlayChat).toBeFalse();
        expect(document.documentElement.classList.contains("overlay-window")).toBeFalse();
        expect(component.selectedTabIndex).toBe(selected);
        expect(tauri.send_command).toHaveBeenCalledTimes(1);
        expect(tauri.createOverlay).not.toHaveBeenCalled();
        expect(tauri.send_start_signal).not.toHaveBeenCalled();
    });

    it("keeps the GUI hidden when a tab is selected and ignores visibility on the desktop", () => {
        visibility.next(false);
        const component = create();
        messages.next({ type: "ui", timestamp: "", index: 0, show: "navigation" });
        expect(component.selectedTabIndex).toBe(1);
        expect(component.showOverlayChat).toBeTrue();
        fixture.destroy();
        expect(document.documentElement.classList.contains("overlay-window")).toBeFalse();
        routeData.overlayInterface = false;
        const desktop = create();
        expect(desktop.showOverlayChat).toBeFalse();
        expect(desktop.overlayInterfaceVisible).toBeTrue();
    });

    it("acknowledges panel requests once from the desktop, never from the overlay", () => {
        routeData.overlayInterface = false;
        create();
        panelResults.next({ request_id: "resize", success: true });
        expect(tauri.send_command).toHaveBeenCalledWith(jasmine.objectContaining({
            type: "ui_panel_result", request_id: "resize", success: true,
        }));
        fixture.destroy();
        tauri.send_command.calls.reset();
        routeData.overlayInterface = true;
        create();
        tauri.send_command.calls.reset();
        panelResults.next({ request_id: "resize", success: true });
        expect(tauri.send_command).not.toHaveBeenCalled();
    });

    it("renders fixed-size VR panels and excludes GenUI even when the HUD option is enabled", () => {
        const base = { overlay_mode: "vr-full", overlay_vr_full_layout: "panels", overlay_show_hud: false } as Config;
        configs.next(base);
        views.next([plan]);
        const component = create();
        const root: HTMLElement = fixture.nativeElement;
        expect(component.isPanelLayout).toBeTrue();
        expect(root.querySelector("main")!.classList).toContain("vr-panel-layout");
        expect(root.querySelector(".runtime-container")).toBeNull();
        expect(root.querySelectorAll(".vr-panel").length).toBe(0);
        let layout = showVrPanel(EMPTY_VR_PANEL_LAYOUT, plan.target, "plan");
        layout = showVrPanel(layout, "chat", undefined, "left");
        vrPanels.next(layout);
        fixture.detectChanges();
        const panels = Array.from(root.querySelectorAll<HTMLElement>(".vr-panel"));
        expect(panels.length).toBe(2);
        expect(panels[0].querySelector("app-plugin-view")).not.toBeNull();
        expect(panels[0].style.left).toBe("35%");
        expect(panels[1].querySelector("app-chat-container")).not.toBeNull();
        expect(panels[1].style.left).toBe("1.5%");
        expect(panels[1].classList).toContain("focused");
        expect(getComputedStyle(panels[0]).backgroundColor).toBe("rgba(0, 0, 0, 0.72)");
        expect(getComputedStyle(panels[0]).boxShadow).toBe("none");
        expect(document.documentElement.classList.contains("vr-panels-window")).toBeTrue();
        expect(root.querySelector(".vr-panel-genui")).toBeNull();

        configs.next({ ...base, overlay_show_hud: true });
        fixture.detectChanges();
        expect(root.querySelector("app-gen-ui-render")).toBeNull();
        visibility.next(false);
        fixture.detectChanges();
        expect(root.querySelector("app-gen-ui-render")).toBeNull();
        expect(root.querySelector<HTMLElement>("main")!.style.display).toBe("none");
        expect(root.querySelector("app-overlay-view")).toBeNull();
        expect(root.querySelectorAll(".vr-panel").length).toBe(2);
        visibility.next(true);
        fixture.detectChanges();
        expect(root.querySelector<HTMLElement>("main")!.style.display).not.toBe("none");
        expect(root.querySelector("app-overlay-view")).toBeNull();

        configs.next({ ...base, overlay_vr_full_layout: "window", overlay_show_hud: true });
        fixture.detectChanges();
        expect(root.querySelector("main")!.classList).not.toContain("vr-panel-layout");
        expect(root.querySelector(".vr-panel-genui")).toBeNull();
        expect(document.documentElement.classList.contains("vr-panels-window")).toBeFalse();

        configs.next(base);
        fixture.destroy();
        expect(document.documentElement.classList.contains("vr-panels-window")).toBeFalse();
    });

    it("shows a minimized chat as a borderless preview on the bottom edge of its cells", () => {
        configs.next({ overlay_mode: "vr-full", overlay_vr_full_layout: "panels" } as Config);
        create();
        vrPanels.next(minimizeVrPanel(showVrPanel(EMPTY_VR_PANEL_LAYOUT, "chat", undefined, "top-left"), "chat", true));
        fixture.detectChanges();
        const panel = fixture.nativeElement.querySelector(".vr-panel") as HTMLElement;
        expect(panel.classList).toContain("minimized");
        expect(getComputedStyle(panel).borderTopStyle).toBe("none");
        expect(panel.style.top).toBe("");
        expect(panel.style.bottom).not.toBe("");
        expect(panel.querySelector("app-chat-container.minimized-chat")).not.toBeNull();
        expect(panel.querySelector(".tab-content-container")).toBeNull();
        fixture.destroy();
    });

    it("scrolls the VR panel named by a voice request rather than the focused one", () => {
        configs.next({ overlay_mode: "vr-full", overlay_vr_full_layout: "panels" } as Config);
        views.next([plan]);
        create();
        vrPanels.next(showVrPanel(showVrPanel(EMPTY_VR_PANEL_LAYOUT, plan.target), "chat", undefined, "left"));
        fixture.detectChanges();
        const scrollers = Array.from(fixture.nativeElement.querySelectorAll(".vr-panel") as NodeListOf<HTMLElement>)
            .map(panel => {
                const scroller = document.createElement("div");
                scroller.style.cssText = "overflow-y: auto; height: 20px";
                scroller.innerHTML = '<div style="height: 200px"></div>';
                panel.appendChild(scroller);
                return spyOn(scroller, "scrollBy");
            });
        messages.next({ type: "ui", scroll: "down", scroll_tab: plan.target } as UIMessage);
        expect(scrollers[0]).toHaveBeenCalledTimes(1);
        expect(scrollers[1]).not.toHaveBeenCalled();
        messages.next({ type: "ui", scroll: "up" } as UIMessage);
        expect(scrollers[1]).toHaveBeenCalledTimes(1);
        fixture.destroy();
    });

    it("does not create a lightweight overlay if all of its content is disabled", async () => {
        routeData.overlayInterface = false;
        const component = create();
        component.config = {
            overlay_mode: "vr",
            overlay_show_avatar: false, overlay_show_chat: false, overlay_show_hud: false,
        } as Config;
        await component.start();
        expect(tauri.createOverlay).not.toHaveBeenCalled();
    });

    it("draws non-interactive full and reduced frames only during VR adjustment and updates the actual area live", () => {
        configs.next({
            overlay_mode: "vr", overlay_vr_anchor: "world", overlay_vr_gaze_reduction_factor: 5,
        } as Config);
        create();
        const root: HTMLElement = fixture.nativeElement;
        expect(root.querySelector(".vr-adjustment-frame")).toBeNull();
        adjusting.next(true);
        fixture.detectChanges();
        expect(root.querySelector(".vr-reduced-frame")).toBeNull();
        configs.next({ ...configs.value!, overlay_mode: "vr-full" });
        fixture.detectChanges();
        const outer = root.querySelector(".vr-adjustment-frame")!;
        expect(getComputedStyle(outer).pointerEvents).toBe("none");
        expect(getComputedStyle(outer).position).toBe("fixed");
        for (const factor of [5, 9, 12.5]) {
            configs.next({ ...configs.value!, overlay_vr_gaze_reduction_factor: factor });
            fixture.detectChanges();
            const inner = root.querySelector<HTMLElement>(".vr-reduced-frame")!;
            const width = parseFloat(inner.style.width) / 100;
            const height = parseFloat(inner.style.height) / 100;
            expect(width).toBeCloseTo(1 / Math.sqrt(factor), 6);
            expect(width * height).toBeCloseTo(1 / factor, 6);
            const fullBounds = outer.getBoundingClientRect();
            const reducedBounds = inner.getBoundingClientRect();
            expect(reducedBounds.width / fullBounds.width).toBeCloseTo(width, 4);
            expect(reducedBounds.height / fullBounds.height).toBeCloseTo(height, 4);
            expect(getComputedStyle(inner).borderTopColor).toBe("rgb(66, 165, 245)");
            expect(getComputedStyle(inner).borderTopStyle).toBe("dashed");
        }
        adjusting.next(false);
        fixture.detectChanges();
        expect(root.querySelector(".vr-adjustment-frame")).toBeNull();
    });

    it("does not draw a reduced frame for head locking, disabled adaptive sizing or invalid factors", () => {
        const component = create();
        adjusting.next(true);
        for (const changes of [
            { overlay_vr_anchor: "head" },
            { overlay_vr_gaze_reduction_factor: 1 },
            ...[0, NaN, Infinity].map(factor => ({ overlay_vr_gaze_reduction_factor: factor })),
        ]) {
            configs.next({
                overlay_vr_anchor: "world", overlay_vr_gaze_reduction_factor: 5,
                ...changes,
            } as Config);
            fixture.detectChanges();
            expect(fixture.nativeElement.querySelector(".vr-reduced-frame")).toBeNull();
        }
        fixture.destroy();
        adjusting.next(false);
        expect(component.vrAdjustmentActive).toBeTrue();
        routeData.overlayInterface = false;
        create();
        fixture.detectChanges();
        expect(fixture.nativeElement.querySelector(".vr-adjustment-frame")).toBeNull();
    });

    it("outlines every VR panel cell only during adjustment and follows the grid live", () => {
        const config = { overlay_mode: "vr-full", overlay_vr_full_layout: "panels" } as Config;
        configs.next(config);
        visibility.next(false);
        create();
        const root: HTMLElement = fixture.nativeElement;
        const cells = () => Array.from(root.querySelectorAll<HTMLElement>(".vr-adjustment-cell"));
        expect(cells().length).toBe(0);

        adjusting.next(true);
        fixture.detectChanges();
        expect(cells().length).toBe(9); // The guides are visible even when no panel is open.
        expect(getComputedStyle(cells()[0]).borderTopStyle).toBe("dashed");
        expect(getComputedStyle(cells()[0]).pointerEvents).toBe("none");

        const layout = emptyVrPanelLayout({ columns: 5, rows: 4 });
        vrPanels.next(showVrPanel(layout, "chat", undefined, "bottom-right", 1, 1));
        fixture.detectChanges();
        const resized = cells();
        expect(resized.length).toBe(20);
        expect(resized[4].style.top).toBe(resized[0].style.top);
        expect(resized[5].style.left).toBe(resized[0].style.left);
        expect(resized[5].style.top).not.toBe(resized[0].style.top);
        const panel = root.querySelector<HTMLElement>(".vr-panel")!;
        for (const prop of ["left", "top", "width", "height"] as const) {
            expect(resized[19].style[prop]).toBe(panel.style[prop]);
        }

        configs.next({ ...config, overlay_vr_full_layout: "window" });
        fixture.detectChanges();
        expect(cells().length).toBe(0);

        configs.next(config);
        adjusting.next(false);
        fixture.detectChanges();
        expect(cells().length).toBe(0);
    });

    it("keeps the full interface and assistant running when gaze tracking is unavailable", async () => {
        routeData.overlayInterface = false;
        const component = create();
        component.config = { overlay_mode: "vr-full", overlay_vr_gaze_reduction_factor: 5 } as Config;
        tauri.createOverlay.and.resolveTo({
            gazeZoom: { status: "unavailable", message: "Restart EDVR after installing gaze tracking" },
        });
        await component.start();
        expect(tauri.send_start_signal).toHaveBeenCalled();
        expect(notify).toHaveBeenCalledWith("vrInterface.gazeUnavailable", "OK", { duration: 10000 });
    });
});
