import { NgZone } from "@angular/core";
import { TestBed } from "@angular/core/testing";
import { Subject } from "rxjs";
import { BaseMessage, TauriService } from "./tauri.service";
import { UIService } from "./ui.service";
import { EMPTY_VR_PANEL_LAYOUT, VrPanelLayout } from "../main-view/vr-panel-layout";

describe("shared desktop and VR navigation", () => {
    const storageKey = "covas.ui.vr-panel-layout";
    let storedLayout: string | null;
    let output: Subject<BaseMessage>;
    let channel: jasmine.SpyObj<BroadcastChannel>;
    let service: UIService;

    beforeEach(() => {
        storedLayout = localStorage.getItem(storageKey);
        localStorage.removeItem(storageKey);
        output = new Subject<BaseMessage>();
        channel = jasmine.createSpyObj<BroadcastChannel>("BroadcastChannel", ["postMessage", "close"]);
        spyOn(window, "BroadcastChannel").and.returnValue(channel);
        TestBed.configureTestingModule({
            providers: [{ provide: TauriService, useValue: { output$: output } }],
        });
        service = TestBed.inject(UIService);
    });

    afterEach(() => {
        if (storedLayout === null) localStorage.removeItem(storageKey);
        else localStorage.setItem(storageKey, storedLayout);
    });

    function receive(data: object): void {
        channel.onmessage!(new MessageEvent("message", { data }));
    }

    it("requests the current selection on creation and broadcasts PC tab and subtab changes", () => {
        expect(channel.postMessage).toHaveBeenCalledWith({ type: "request-current" });
        service.showTab("plugin:ship:upgrades", "plan");
        expect(channel.postMessage).toHaveBeenCalledWith({
            type: "navigation", navigation: { type: "ui", show: "plugin:ship:upgrades", submenu: "plan" },
        });
    });

    it("applies another window's navigation without rebroadcasting it", () => {
        const navigation = { type: "ui", show: "navigation", submenu: "route" };
        const values: unknown[] = [];
        service.changeUI$.subscribe(value => values.push(value));
        channel.postMessage.calls.reset();
        receive({ type: "navigation", navigation });
        expect(values.at(-1)).toEqual(navigation);
        expect(channel.postMessage).not.toHaveBeenCalled();
    });

    it("delivers section requests once without replacing or replaying the current tab navigation", () => {
        const requests: unknown[] = [];
        service.sectionRequests$.subscribe(request => requests.push(request));
        output.next({type: "ui", timestamp: "", index: 0, show: "plugin:ship:upgrades", submenu: "session"});
        const request = {request_id: "request", expanded: false, index: 2};
        output.next({type: "ui", timestamp: "", index: 1, section: request});
        expect(requests).toEqual([request]);
        const lateRequests: unknown[] = [];
        service.sectionRequests$.subscribe(request => lateRequests.push(request));
        expect(lateRequests).toEqual([]);
        receive({type: "request-current"});
        expect(channel.postMessage).toHaveBeenCalledWith({
            type: "navigation", navigation: jasmine.objectContaining({show: "plugin:ship:upgrades", submenu: "session"}),
        });
    });

    it("keeps voice visibility separate from the selected tab and scrolling", () => {
        const navigation = { type: "ui", show: "plugin:ship:upgrades", submenu: "plan", timestamp: "", index: 0 };
        const visibility: boolean[] = [];
        service.overlayInterfaceVisible$.subscribe(value => visibility.push(value));
        output.next(navigation);
        output.next({ type: "ui", visible: false, timestamp: "", index: 1 });
        output.next({ type: "ui", scroll: "down", timestamp: "", index: 2 });
        channel.postMessage.calls.reset();
        receive({ type: "request-current" });
        expect(visibility).toEqual([true, false]);
        expect(channel.postMessage).toHaveBeenCalledWith({ type: "navigation", navigation });
        expect(channel.postMessage).toHaveBeenCalledWith({ type: "visibility", visible: false });
        output.next({ type: "ui", visible: true, timestamp: "", index: 3 });
        expect(visibility).toEqual([true, false, true]);
    });

    it("restores visibility from another window without changing tabs or rebroadcasting", () => {
        const values: boolean[] = [];
        service.overlayInterfaceVisible$.subscribe(value => values.push(value));
        channel.postMessage.calls.reset();
        receive({ type: "visibility", visible: false });
        expect(values).toEqual([true, false]);
        expect(channel.postMessage).not.toHaveBeenCalled();
    });

    it("keeps the selected view available for a new VR window even after voice scrolling", () => {
        const navigation = { type: "ui", show: "plugin:ship:upgrades", submenu: "plan", timestamp: "", index: 0 };
        output.next(navigation);
        output.next({ type: "ui", scroll: "down", timestamp: "", index: 1 });
        receive({ type: "request-current" });
        expect(channel.postMessage).toHaveBeenCalledWith({ type: "navigation", navigation });
    });

    it("does not replay a scroll command when there is no selected view", () => {
        output.next({ type: "ui", scroll: "down", timestamp: "", index: 0 });
        channel.postMessage.calls.reset();
        receive({ type: "request-current" });
        expect(channel.postMessage).toHaveBeenCalledOnceWith({ type: "visibility", visible: true });
    });

    it("closes its navigation channel when destroyed", () => {
        service.ngOnDestroy();
        expect(channel.close).toHaveBeenCalled();
    });

    it("starts an empty layout hidden and restores its open panels after a backend restart", () => {
        const values: boolean[] = [];
        service.overlayInterfaceVisible$.subscribe(value => values.push(value));
        const config = { type: "running_config", timestamp: "", index: 0,
            config: { overlay_mode: "vr-full", overlay_vr_full_layout: "panels" } };
        output.next(config);
        expect(values.at(-1)).toBeFalse();
        receive({ type: "navigation", navigation: { type: "ui", show: "chat" } });
        expect(values.at(-1)).toBeFalse();
        output.next({ type: "ui", show: "plugin:ship:upgrades", submenu: "session", timestamp: "", index: 1 });
        expect(values.at(-1)).toBeTrue();
        output.next(config);
        expect(values.at(-1)).toBeTrue();
        output.next({ type: "ui", show: "navigation", timestamp: "", index: 2 });
        expect(values.at(-1)).toBeTrue();
        output.next({ type: "ui", visible: false, timestamp: "", index: 3 });
        output.next({ type: "ui", scroll: "down", timestamp: "", index: 4 });
        output.next(config);
        expect(values.at(-1)).toBeFalse();
        receive({ type: "request-current" });
        expect(channel.postMessage).toHaveBeenCalledWith({ type: "visibility", visible: false });
        output.next({ type: "ui", show: "chat", timestamp: "", index: 5 });
        expect(values.at(-1)).toBeTrue();
        output.next({ type: "backend_process_state", timestamp: "", index: 6 });
        expect(values.at(-1)).toBeFalse();
        output.next(config);
        expect(values.at(-1)).toBeTrue();
        receive({ type: "request-current" });
        expect(channel.postMessage).toHaveBeenCalledWith({
            type: "panels", layout: jasmine.objectContaining({panels: [jasmine.objectContaining({tab: "chat"})]}),
        });
    });

    it("restores exact panel cells, sizes, subsections and hidden state in a fresh UI service", () => {
        const config = {type: "running_config", timestamp: "", index: 0, config: {
            overlay_mode: "vr-full", overlay_vr_full_layout: "panels",
            overlay_vr_panel_grid_columns: 5, overlay_vr_panel_grid_rows: 4,
        }};
        output.next(config);
        output.next({type: "ui", show: "plugin:ship:upgrades", submenu: "plan", column: 2, row: 3,
            columns: 3, rows: 2, timestamp: "", index: 1});
        output.next({type: "ui", show: "chat", column: 1, row: 1, columns: 2, rows: 1, timestamp: "", index: 2});
        output.next({type: "ui", panel: {operation: "hide", tab: "chat"}, timestamp: "", index: 3});
        output.next({type: "ui", show: "status", timestamp: "", index: 4});
        output.next({type: "ui", panel: {operation: "close", tab: "status"}, timestamp: "", index: 5});
        service.ngOnDestroy();

        const restarted = new UIService(TestBed.inject(TauriService), TestBed.inject(NgZone));
        const layouts: VrPanelLayout[] = [];
        const visibility: boolean[] = [];
        restarted.vrPanels$.subscribe(layout => layouts.push(layout));
        restarted.overlayInterfaceVisible$.subscribe(visible => visibility.push(visible));
        try {
            output.next(config);
            expect(layouts.at(-1)).toEqual({
                panels: [
                    {tab: "plugin:ship:upgrades", submenu: "plan", column: 1, row: 2, columns: 3, rows: 2},
                    {tab: "chat", column: 0, row: 0, columns: 2, rows: 1, hidden: true},
                ],
                focused: "plugin:ship:upgrades", grid: {columns: 5, rows: 4},
            });
            expect(visibility.at(-1)).toBeTrue();
            output.next({type: "ui", visible: false, timestamp: "", index: 6});
        } finally {
            restarted.ngOnDestroy();
        }

        const afterClosing = new UIService(TestBed.inject(TauriService), TestBed.inject(NgZone));
        try {
            afterClosing.vrPanels$.subscribe(layout => layouts.push(layout));
            afterClosing.overlayInterfaceVisible$.subscribe(visible => visibility.push(visible));
            output.next(config);
            expect(layouts.at(-1)).toEqual({panels: [], focused: null, grid: {columns: 5, rows: 4}});
            expect(visibility.at(-1)).toBeFalse();
        } finally {
            afterClosing.ngOnDestroy();
        }
    });

    it("keeps several panels in slots, moves and closes them, and shares the layout with a new VR window", () => {
        const layouts: VrPanelLayout[] = [];
        const values: boolean[] = [];
        service.vrPanels$.subscribe(layout => layouts.push(layout));
        service.overlayInterfaceVisible$.subscribe(value => values.push(value));
        output.next({ type: "running_config", timestamp: "", index: 0,
            config: { overlay_mode: "vr-full", overlay_vr_full_layout: "panels" } });
        output.next({ type: "ui", show: "plugin:ship:upgrades", submenu: "session", timestamp: "", index: 1 });
        output.next({ type: "ui", show: "chat", slot: "left", timestamp: "", index: 2 });
        output.next({ type: "ui", panel: { operation: "place", tab: "plugin:ship:upgrades", slot: "right" }, timestamp: "", index: 3 });
        expect(layouts.at(-1)!.panels).toEqual([
            { tab: "plugin:ship:upgrades", submenu: "session", column: 2, row: 1, columns: 1, rows: 1 },
            { tab: "chat", column: 0, row: 1, columns: 1, rows: 1 },
        ]);
        expect(values.at(-1)).toBeTrue();
        receive({ type: "request-current" });
        expect(channel.postMessage).toHaveBeenCalledWith({ type: "panels", layout: layouts.at(-1)! });
        output.next({ type: "ui", panel: { operation: "close", tab: "chat" }, timestamp: "", index: 4 });
        expect(layouts.at(-1)!.panels.map(panel => panel.tab)).toEqual(["plugin:ship:upgrades"]);
        expect(values.at(-1)).toBeTrue();
        output.next({ type: "ui", panel: { operation: "close", tab: "plugin:ship:upgrades" }, timestamp: "", index: 5 });
        expect(values.at(-1)).toBeFalse();
        output.next({ type: "ui", show: "chat", timestamp: "", index: 6 });
        output.next({ type: "ui", show: "status", timestamp: "", index: 7 });
        output.next({ type: "ui", visible: false, timestamp: "", index: 8 });
        expect(layouts.at(-1)).toEqual(EMPTY_VR_PANEL_LAYOUT);
    });

    it("hydrates a recreated VR window from the desktop, even if the snapshot arrives before runtime config", () => {
        const config = {type: "running_config", timestamp: "", index: 0,
            config: {overlay_mode: "vr-full", overlay_vr_full_layout: "panels"}};
        output.next(config);
        output.next({type: "ui", show: "chat", column: 2, row: 1, timestamp: "", index: 1});
        channel.postMessage.calls.reset();
        receive({type: "request-current"});
        const snapshot = channel.postMessage.calls.allArgs().map(([data]) => data).find(data => data.type === "panels");
        expect(snapshot?.layout.panels).toEqual([jasmine.objectContaining({tab: "chat", column: 1, row: 0})]);
        const url = window.location.href;
        history.replaceState(null, "", "#/overlay/interface");
        let overlay: UIService;
        try {
            overlay = new UIService(TestBed.inject(TauriService), TestBed.inject(NgZone));
        } finally {
            history.replaceState(null, "", url);
        }
        const layouts: VrPanelLayout[] = [];
        const visibility: boolean[] = [];
        overlay.vrPanels$.subscribe(layout => layouts.push(layout));
        overlay.overlayInterfaceVisible$.subscribe(visible => visibility.push(visible));
        try {
            receive(snapshot);
            output.next(config);
            expect(layouts.at(-1)).toEqual(snapshot.layout);
            expect(visibility.at(-1)).toBeTrue();

            channel.postMessage.calls.reset();
            output.next({type: "ui", panel: {operation: "close", tab: "chat"}, timestamp: "", index: 2});
            expect(layouts.at(-1)).toEqual(snapshot.layout); // Commands alone do not update the VR copy.
            expect(channel.postMessage).toHaveBeenCalledOnceWith({type: "panels", layout: EMPTY_VR_PANEL_LAYOUT});
            receive(channel.postMessage.calls.mostRecent().args[0]);
            expect(layouts.at(-1)).toEqual(EMPTY_VR_PANEL_LAYOUT);
            expect(visibility.at(-1)).toBeFalse();
        } finally {
            overlay.ngOnDestroy();
        }
    });

    it("falls back to an empty layout on invalid saved data and remains usable", () => {
        const warning = spyOn(console, "warn");
        localStorage.setItem(storageKey, JSON.stringify({
            ...EMPTY_VR_PANEL_LAYOUT,
            panels: [{tab: "chat", column: 3, row: 0, columns: 1, rows: 1}],
        }));
        const layouts: VrPanelLayout[] = [];
        service.vrPanels$.subscribe(layout => layouts.push(layout));
        output.next({type: "running_config", timestamp: "", index: 0,
            config: {overlay_mode: "vr-full", overlay_vr_full_layout: "panels"}});
        expect(layouts.at(-1)).toEqual(EMPTY_VR_PANEL_LAYOUT);
        expect(warning).toHaveBeenCalledWith("Could not restore the VR panel layout:", jasmine.any(Error));
        output.next({type: "ui", show: "chat", timestamp: "", index: 1});
        expect(layouts.at(-1)!.panels[0].tab).toBe("chat");
    });

    it("reports a conflicting rectangle without moving anything, then applies the confirmed placement", () => {
        const layouts: VrPanelLayout[] = [];
        const results: unknown[] = [];
        service.vrPanels$.subscribe(layout => layouts.push(layout));
        service.panelResults$.subscribe(result => results.push(result));
        spyOn(console, "error");
        output.next({ type: "running_config", timestamp: "", index: 0,
            config: { overlay_mode: "vr-full", overlay_vr_full_layout: "panels" } });
        output.next({ type: "ui", show: "chat", slot: "center", timestamp: "", index: 1 });
        const original = layouts.at(-1)!;
        const request = { type: "ui", show: "status", slot: "left", columns: 2, rows: 2,
            panel_request_id: "request", timestamp: "", index: 2 };
        output.next(request);
        expect(layouts.at(-1)).toBe(original);
        expect(results.at(-1)).toEqual(jasmine.objectContaining({ success: false, confirmation_required: true }));
        output.next({ ...request, allow_relocation: true });
        expect(results.at(-1)).toEqual({ request_id: "request", success: true });
        expect(layouts.at(-1)!.panels.find(panel => panel.tab === "status")).toEqual({
            tab: "status", column: 0, row: 0, columns: 2, rows: 2,
        });
        expect(layouts.at(-1)!.panels.find(panel => panel.tab === "chat")!.column).toBe(2);
    });

    it("places by one-based X,Y cell, resizes one side, follows the saved grid and reports hidden panels", () => {
        const layouts: VrPanelLayout[] = [];
        const results: unknown[] = [];
        const values: boolean[] = [];
        service.vrPanels$.subscribe(layout => layouts.push(layout));
        service.panelResults$.subscribe(result => results.push(result));
        service.overlayInterfaceVisible$.subscribe(value => values.push(value));
        const config = { overlay_mode: "vr-full", overlay_vr_full_layout: "panels",
            overlay_vr_panel_grid_columns: 4, overlay_vr_panel_grid_rows: 2 };
        output.next({ type: "running_config", timestamp: "", index: 0, config });
        expect(layouts.at(-1)!.grid).toEqual({ columns: 4, rows: 2 });
        output.next({ type: "ui", show: "chat", column: 4, row: 1, columns: 1, rows: 1, timestamp: "", index: 1 });
        output.next({ type: "ui", panel: { operation: "resize", tab: "chat", direction: "down", cells: 1 },
            timestamp: "", index: 2 });
        expect(layouts.at(-1)!.panels[0]).toEqual({ tab: "chat", column: 3, row: 0, columns: 1, rows: 2 });
        output.next({ type: "ui", panel: { operation: "shift", tab: "chat", direction: "left", cells: 1 },
            timestamp: "", index: 2 });
        expect(layouts.at(-1)!.panels[0]).toEqual({ tab: "chat", column: 2, row: 0, columns: 1, rows: 2 });
        output.next({ type: "ui", panel: { operation: "list" }, panel_request_id: "list", timestamp: "", index: 2 });
        expect(results.at(-1)).toEqual({ request_id: "list", success: true,
            panels: [{ tab: "chat", column: 3, row: 1, columns: 1, rows: 2 }] });
        output.next({ type: "ui", panel: { operation: "minimize", tab: "chat", minimized: true },
            panel_request_id: "minimize", timestamp: "", index: 2 });
        expect(results.at(-1)).toEqual({ request_id: "minimize", success: true });
        expect(layouts.at(-1)!.panels[0]).toEqual({ tab: "chat", column: 2, row: 0, columns: 1, rows: 2, minimized: true });
        output.next({ type: "ui", panel: { operation: "minimize", tab: "chat", minimized: false }, timestamp: "", index: 2 });
        expect(layouts.at(-1)!.panels[0]).toEqual({ tab: "chat", column: 2, row: 0, columns: 1, rows: 2 });
        output.next({ type: "ui", show: "status", column: 1, row: 1, columns: 1, rows: 1, timestamp: "", index: 3 });
        output.next({ type: "ui", panel: { operation: "grid", columns: 1, rows: 1 }, allow_relocation: true,
            panel_request_id: "grid", timestamp: "", index: 4 });
        expect(results.at(-1)).toEqual({ request_id: "grid", success: true, hidden: ["chat"] });
        expect(layouts.at(-1)!.panels.filter(panel => !panel.hidden).map(panel => panel.tab)).toEqual(["status"]);
        output.next({ type: "ui", panel: { operation: "hide", tab: "status" }, timestamp: "", index: 6 });
        expect(layouts.at(-1)!.panels.every(panel => panel.hidden)).toBeTrue();
        expect(values.at(-1)).toBeFalse();
        output.next({ type: "ui", show: "chat", panel_request_id: "show", timestamp: "", index: 7 });
        expect(values.at(-1)).toBeTrue();
        expect(layouts.at(-1)!.panels.find(panel => panel.tab === "chat")!.hidden).toBeUndefined();
        output.next({ type: "running_config", timestamp: "", index: 8,
            config: { ...config, overlay_vr_panel_grid_columns: 1, overlay_vr_panel_grid_rows: 1 } });
        expect(layouts.at(-1)!.panels.map(panel => panel.tab)).toEqual(["chat", "status"]);
    });

    it("temporarily reveals the GUI for adjustment and restores the previous hidden state", () => {
        const values: boolean[] = [];
        const adjusting: boolean[] = [];
        service.vrAdjustmentActive$.subscribe(value => adjusting.push(value));
        service.overlayInterfaceVisible$.subscribe(value => values.push(value));
        output.next({ type: "ui", visible: false, timestamp: "", index: 0 });
        output.next({ type: "vr_placement_state", active: true, timestamp: "", index: 1 });
        expect(values.at(-1)).toBeTrue();
        output.next({ type: "vr_placement_state", active: true, timestamp: "", index: 2 });
        output.next({ type: "ui", visible: false, timestamp: "", index: 3 });
        expect(values.at(-1)).toBeTrue();
        output.next({ type: "vr_placement_state", active: false, timestamp: "", index: 4 });
        expect(values.at(-1)).toBeFalse();
        expect(adjusting).toEqual([false, true, true, false]);
    });

    it("keeps a panel opened during adjustment visible once adjustment ends", () => {
        const values: boolean[] = [];
        service.overlayInterfaceVisible$.subscribe(value => values.push(value));
        output.next({type: "running_config", timestamp: "", index: 0,
            config: {overlay_mode: "vr-full", overlay_vr_full_layout: "panels"}});
        expect(values.at(-1)).toBeFalse();
        output.next({type: "vr_placement_state", active: true, timestamp: "", index: 1});
        output.next({type: "ui", show: "chat", timestamp: "", index: 2});
        output.next({type: "vr_placement_state", active: false, timestamp: "", index: 3});
        expect(values.at(-1)).toBeTrue();
    });

    it("shares the original visibility with a VR window opened during adjustment", () => {
        output.next({ type: "ui", visible: false, timestamp: "", index: 0 });
        output.next({ type: "vr_placement_state", active: true, timestamp: "", index: 1 });
        channel.postMessage.calls.reset();
        receive({ type: "request-current" });
        expect(channel.postMessage).toHaveBeenCalledWith({ type: "adjustment", previousVisible: false });
        receive({ type: "adjustment", previousVisible: false });
        const adjusting: boolean[] = [];
        service.vrAdjustmentActive$.subscribe(value => adjusting.push(value));
        expect(adjusting).toEqual([true]);
        output.next({ type: "vr_placement_state", active: false, timestamp: "", index: 2 });
        expect(adjusting.at(-1)).toBeFalse();
        const values: boolean[] = [];
        service.overlayInterfaceVisible$.subscribe(value => values.push(value));
        expect(values).toEqual([false]);
    });
});
