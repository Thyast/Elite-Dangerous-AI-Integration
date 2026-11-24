import { closeVrPanel, EMPTY_VR_PANEL_LAYOUT, placeVrPanel, showVrPanel, vrPanelRect } from "./vr-panel-layout";

describe("VR panel slots", () => {
    it("opens new panels in the centre first, then on the sides, one panel per tab", () => {
        let layout = showVrPanel(EMPTY_VR_PANEL_LAYOUT, "plugin:ship:upgrades", "session");
        layout = showVrPanel(layout, "chat");
        layout = showVrPanel(layout, "status");
        layout = showVrPanel(layout, "plugin:ship:upgrades", "route");
        expect(layout.panels).toEqual([
            { tab: "plugin:ship:upgrades", submenu: "route", slot: "center" },
            { tab: "chat", slot: "left" },
            { tab: "status", slot: "right" },
        ]);
        expect(layout.focused).toBe("plugin:ship:upgrades");
    });

    it("swaps with the occupant of the requested slot and keeps focus on the moved panel", () => {
        let layout = showVrPanel(EMPTY_VR_PANEL_LAYOUT, "plugin:ship:upgrades");
        layout = showVrPanel(layout, "chat", undefined, "left");
        layout = placeVrPanel(layout, "chat", "center");
        expect(layout.panels).toEqual([
            { tab: "plugin:ship:upgrades", slot: "left" },
            { tab: "chat", slot: "center" },
        ]);
        layout = showVrPanel(layout, "status", undefined, "center");
        expect(layout.panels.map(panel => panel.slot)).toEqual(["left", "right", "center"]);
        expect(layout.focused).toBe("status");
    });

    it("closes one panel and moves focus to the last remaining one", () => {
        let layout = showVrPanel(EMPTY_VR_PANEL_LAYOUT, "chat");
        layout = showVrPanel(layout, "status");
        layout = showVrPanel(layout, "tasks");
        layout = closeVrPanel(layout, "tasks");
        expect(layout.panels.map(panel => panel.tab)).toEqual(["chat", "status"]);
        expect(layout.focused).toBe("status");
        expect(closeVrPanel(closeVrPanel(layout, "chat"), "status")).toEqual(EMPTY_VR_PANEL_LAYOUT);
    });

    it("lays panels out in three columns and splits a shared column from top to bottom", () => {
        let layout = showVrPanel(EMPTY_VR_PANEL_LAYOUT, "chat", undefined, "bottom-left");
        expect(vrPanelRect(layout, layout.panels[0])).toEqual({ left: 1.5, top: 51, width: 30, height: 46 });
        layout = showVrPanel(layout, "status", undefined, "top-left");
        layout = showVrPanel(layout, "navigation", undefined, "left");
        layout = showVrPanel(layout, "tasks", undefined, "right");
        const rect = (tab: string) => vrPanelRect(layout, layout.panels.find(panel => panel.tab === tab)!);
        expect(rect("status").top).toBe(3);
        expect(rect("navigation").top).toBeCloseTo(35, 5);
        expect(rect("chat").top).toBeCloseTo(67, 5);
        expect(rect("chat").height).toBeCloseTo(30, 5);
        expect(rect("tasks")).toEqual({ left: 68.5, top: 3, width: 30, height: 94 });
    });
});
