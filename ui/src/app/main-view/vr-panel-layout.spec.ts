import {
    closeVrPanel, EMPTY_VR_PANEL_LAYOUT, emptyVrPanelLayout, hideVrPanel, isVrPanelLayout, minimizeVrPanel, placeVrPanel, resizeVrPanelEdge, setVrPanelGrid, shiftVrPanel, showVrPanel,
    VrPanelConflict, VrPanelLayout, vrPanelRect,
} from "./vr-panel-layout";

const cell = (layout: VrPanelLayout, tab: string) => {
    const { column, row, columns, rows } = layout.panels.find(panel => panel.tab === tab)!;
    return { column, row, columns, rows };
};
const visible = (layout: VrPanelLayout) => layout.panels.filter(panel => !panel.hidden).map(panel => panel.tab);

describe("VR panel grid", () => {
    it("opens new panels in the centre first, then on the sides, one panel per tab", () => {
        let layout = showVrPanel(EMPTY_VR_PANEL_LAYOUT, "plugin:ship:upgrades", "session");
        layout = showVrPanel(layout, "chat");
        layout = showVrPanel(layout, "status");
        layout = showVrPanel(layout, "plugin:ship:upgrades", "route");
        expect(layout.panels).toEqual([
            { tab: "plugin:ship:upgrades", submenu: "route", column: 1, row: 1, columns: 1, rows: 1 },
            { tab: "chat", column: 0, row: 1, columns: 1, rows: 1 },
            { tab: "status", column: 2, row: 1, columns: 1, rows: 1 },
        ]);
        expect(layout.focused).toBe("plugin:ship:upgrades");
    });

    it("leaves occupied cells untouched until relocation is explicitly confirmed", () => {
        let layout = showVrPanel(EMPTY_VR_PANEL_LAYOUT, "plans");
        layout = showVrPanel(layout, "chat", undefined, "left");
        expect(() => placeVrPanel(layout, "chat", "center")).toThrowError(VrPanelConflict);
        layout = placeVrPanel(layout, "chat", "center", undefined, undefined, true);
        expect(cell(layout, "plans")).toEqual({ column: 0, row: 1, columns: 1, rows: 1 });
        expect(cell(layout, "chat")).toEqual({ column: 1, row: 1, columns: 1, rows: 1 });
        layout = showVrPanel(layout, "status", undefined, "center", undefined, undefined, true);
        expect(layout.panels.map(panel => panel.column)).toEqual([0, 2, 1]);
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

    it("keeps the historical 3 x 3 cell geometry", () => {
        let layout = showVrPanel(EMPTY_VR_PANEL_LAYOUT, "chat", undefined, "bottom-left");
        expect(vrPanelRect(layout, layout.panels[0])).toEqual({ left: 1.5, top: 67, width: 30, height: 30 });
        layout = showVrPanel(layout, "tasks", undefined, "right");
        expect(vrPanelRect(layout, layout.panels[1])).toEqual({ left: 68.5, top: 35, width: 30, height: 30 });
        layout = showVrPanel(layout, "tasks", undefined, "top-left", 2, 2, true);
        expect(vrPanelRect(layout, layout.panels[1])).toEqual({ left: 1.5, top: 3, width: 63.5, height: 62 });
    });

    it("places a panel by X,Y cell with an explicit size, clamped inside the grid", () => {
        const grid = emptyVrPanelLayout({ columns: 6, rows: 4 });
        let layout = placeVrPanel(grid, "chat", { column: 0, row: 0 }, 2, 3);
        expect(cell(layout, "chat")).toEqual({ column: 0, row: 0, columns: 2, rows: 3 });
        layout = placeVrPanel(layout, "chat", { column: 3, row: 1 });
        expect(cell(layout, "chat")).toEqual({ column: 3, row: 1, columns: 2, rows: 3 });
        expect(() => placeVrPanel(layout, "chat", { column: 5, row: 3 }))
            .toThrowError(/\(2x3 cells\) does not fit at cell 6,4\. Confirm placing it at cell 6,4 reduced to 1x1/);
        expect(() => placeVrPanel(layout, "chat", { column: 5, row: 3 }, 2, 3))
            .toThrowError(/Confirm placing it at cell 5,2 as 2x3 instead/);
        const kept = placeVrPanel(layout, "chat", { column: 5, row: 3 }, 2, 3, true);
        expect(cell(kept, "chat")).toEqual({ column: 4, row: 1, columns: 2, rows: 3 });
        layout = placeVrPanel(layout, "chat", { column: 5, row: 3 }, undefined, undefined, true);
        expect(cell(layout, "chat")).toEqual({ column: 5, row: 3, columns: 1, rows: 1 });
        const status = emptyVrPanelLayout({ columns: 5, rows: 4 });
        expect(() => showVrPanel(status, "status", undefined, { column: 4, row: 3 })).toThrowError(/reduced to 1x1/);
        expect(cell(showVrPanel(status, "status", undefined, { column: 4, row: 3 }, undefined, undefined, true), "status"))
            .toEqual({ column: 4, row: 3, columns: 1, rows: 1 });
        expect(() => placeVrPanel(grid, "chat", { column: 6, row: 0 })).toThrowError(/within the 6 x 4 grid/);
        expect(() => showVrPanel(grid, "chat", undefined, undefined, 7)).toThrowError(/between 1 and 6/);
    });

    it("centres named slots for any panel size and sizes new panels to about a third of a fine grid", () => {
        const layout = showVrPanel(emptyVrPanelLayout({ columns: 9, rows: 6 }), "chat");
        expect(cell(layout, "chat")).toEqual({ column: 3, row: 2, columns: 3, rows: 2 });
        const top = placeVrPanel(EMPTY_VR_PANEL_LAYOUT, "plans", "top", 1, 2);
        expect(cell(top, "plans")).toEqual({ column: 1, row: 0, columns: 1, rows: 2 });
    });

    it("grows or shrinks one side while the opposite side stays put", () => {
        let layout = placeVrPanel(emptyVrPanelLayout({ columns: 5, rows: 5 }), "chat", { column: 2, row: 2 }, 1, 1);
        layout = resizeVrPanelEdge(layout, "chat", "right", 2);
        layout = resizeVrPanelEdge(layout, "chat", "up", 1);
        layout = resizeVrPanelEdge(layout, "chat", "left", 1);
        expect(cell(layout, "chat")).toEqual({ column: 1, row: 1, columns: 4, rows: 2 });
        layout = resizeVrPanelEdge(layout, "chat", "left", -2);
        layout = resizeVrPanelEdge(layout, "chat", "down", -1);
        expect(cell(layout, "chat")).toEqual({ column: 3, row: 1, columns: 2, rows: 1 });
        expect(() => resizeVrPanelEdge(layout, "chat", "right", 1)).toThrowError(/edge of the grid/);
        expect(() => resizeVrPanelEdge(layout, "chat", "up", -1)).toThrowError(/below one cell/);
        expect(() => resizeVrPanelEdge(layout, "status", "up", 1)).toThrowError(/not displayed/);
        const crowded = placeVrPanel(layout, "status", { column: 0, row: 1 });
        expect(() => resizeVrPanelEdge(crowded, "chat", "left", 3)).toThrowError(VrPanelConflict);
    });

    it("shifts a panel by whole cells, keeping its size, and asks before pushing other panels", () => {
        let layout = placeVrPanel(emptyVrPanelLayout({ columns: 5, rows: 4 }), "chat", { column: 0, row: 0 }, 2, 2);
        layout = shiftVrPanel(layout, "chat", "right", 1);
        layout = shiftVrPanel(layout, "chat", "down", 2);
        expect(cell(layout, "chat")).toEqual({ column: 1, row: 2, columns: 2, rows: 2 });
        expect(() => shiftVrPanel(layout, "chat", "down", 1)).toThrowError(/edge of the grid/);
        expect(() => shiftVrPanel(layout, "status", "up", 1)).toThrowError(/not displayed/);
        const crowded = placeVrPanel(layout, "status", { column: 3, row: 2 }, 1, 1);
        expect(() => shiftVrPanel(crowded, "chat", "right", 1)).toThrowError(VrPanelConflict);
        const pushed = shiftVrPanel(crowded, "chat", "right", 1, true);
        expect(cell(pushed, "chat")).toEqual({ column: 2, row: 2, columns: 2, rows: 2 });
        expect(pushed.panels.find(panel => panel.tab === "status")?.hidden).toBeFalsy();
        expect(cell(pushed, "status")).not.toEqual({ column: 3, row: 2, columns: 1, rows: 1 });
    });

    it("rescales panels on a grid change and asks before moving panels that would overlap", () => {
        let layout = showVrPanel(EMPTY_VR_PANEL_LAYOUT, "plans");
        layout = showVrPanel(layout, "chat", undefined, "right");
        const fine = setVrPanelGrid(layout, { columns: 9, rows: 6 });
        expect(cell(fine, "plans")).toEqual({ column: 3, row: 2, columns: 3, rows: 2 });
        expect(cell(fine, "chat")).toEqual({ column: 6, row: 2, columns: 3, rows: 2 });
        expect(fine.grid).toEqual({ columns: 9, rows: 6 });
        expect(() => setVrPanelGrid(layout, { columns: 1, rows: 3 })).toThrowError(VrPanelConflict);
        const narrow = setVrPanelGrid(layout, { columns: 1, rows: 3 }, true);
        expect(narrow.panels.map(panel => panel.row).sort()).toEqual([0, 1]);
        expect(() => setVrPanelGrid(layout, { columns: 1, rows: 1 })).toThrowError(/no room left for plans: confirming hides them/);
        const single = setVrPanelGrid(layout, { columns: 1, rows: 1 }, true);
        expect(visible(single)).toEqual(["chat"]);
        expect(single.focused).toBe("chat");
        expect(() => setVrPanelGrid(layout, { columns: 10, rows: 3 })).toThrowError(/1 to 9/);
    });

    it("keeps the moved panel's size, then hides displaced panels only if no free cells are left", () => {
        let layout = showVrPanel(showVrPanel(EMPTY_VR_PANEL_LAYOUT, "chat"), "status");
        expect(() => showVrPanel(layout, "plans", undefined, "top-left", 3, 3))
            .toThrowError(/no room left for chat, status: confirming hides them\. Confirm/);
        expect(layout.panels.length).toBe(2);
        layout = showVrPanel(layout, "plans", undefined, "top-left", 3, 3, true);
        expect(visible(layout)).toEqual(["plans"]);
        expect(cell(layout, "chat")).toEqual({ column: 1, row: 1, columns: 1, rows: 1 });
        layout = showVrPanel(EMPTY_VR_PANEL_LAYOUT, "plans", undefined, { column: 0, row: 0 });
        layout = showVrPanel(layout, "chat", undefined, { column: 1, row: 1 }, 1, 2);
        layout = showVrPanel(layout, "status", undefined, { column: 2, row: 1 });
        const wide = { column: 0, row: 1 };
        expect(() => showVrPanel(layout, "plans", undefined, wide, 3, 2))
            .toThrowError(/no room left for chat: confirming hides them and moves the others/);
        layout = showVrPanel(layout, "plans", undefined, wide, 3, 2, true);
        expect(visible(layout)).toEqual(["plans", "status"]);
        expect(cell(layout, "chat")).toEqual({ column: 1, row: 1, columns: 1, rows: 2 });
        expect(cell(layout, "plans")).toEqual({ column: 0, row: 1, columns: 3, rows: 2 });
        expect(cell(layout, "status")).toEqual({ column: 0, row: 0, columns: 1, rows: 1 });
    });

    it("keeps hidden panels in place without blocking, and shows them again over the panels covering them", () => {
        let layout = showVrPanel(EMPTY_VR_PANEL_LAYOUT, "plans", undefined, "top-left", 2, 3);
        layout = hideVrPanel(layout, "plans");
        expect(layout.focused).toBeNull();
        layout = showVrPanel(layout, "chat", undefined, "top-left", 2, 2);
        expect(visible(layout)).toEqual(["chat"]);
        layout = resizeVrPanelEdge(layout, "chat", "down", 1);
        layout = showVrPanel(layout, "plans");
        expect(visible(layout)).toEqual(["plans"]);
        expect(cell(layout, "plans")).toEqual({ column: 0, row: 0, columns: 2, rows: 3 });
        expect(cell(layout, "chat")).toEqual({ column: 0, row: 0, columns: 2, rows: 3 });
        expect(layout.focused).toBe("plans");
        layout = showVrPanel(layout, "status");
        expect(visible(layout)).toEqual(["plans", "status"]);
        layout = showVrPanel(layout, "chat");
        expect(visible(layout)).toEqual(["chat", "status"]);
        expect(() => hideVrPanel(layout, "logbook")).toThrowError(/not displayed/);
    });

    it("minimizes the chat in its cells and restores it when shown again", () => {
        let layout = showVrPanel(EMPTY_VR_PANEL_LAYOUT, "chat", undefined, "left", 1, 2);
        layout = hideVrPanel(minimizeVrPanel(layout, "chat", true), "chat");
        layout = minimizeVrPanel(layout, "chat", true);
        expect(layout.panels).toEqual([{ tab: "chat", column: 0, row: 0, columns: 1, rows: 2, minimized: true }]);
        expect(isVrPanelLayout(layout)).toBeTrue();
        expect(showVrPanel(layout, "chat").panels[0].minimized).toBeUndefined();
        expect(minimizeVrPanel(layout, "chat", false).panels[0].minimized).toBeUndefined();
        expect(minimizeVrPanel(EMPTY_VR_PANEL_LAYOUT, "chat", true).panels[0].minimized).toBeTrue();
        expect(() => minimizeVrPanel(layout, "status", true)).toThrowError(/cannot be minimized/);
    });

    it("keeps every cell of the largest grid inside the canvas", () => {
        const layout = emptyVrPanelLayout({ columns: 9, rows: 9 });
        const corner = vrPanelRect(layout, { column: 8, row: 8, columns: 1, rows: 1 });
        expect(corner.left + corner.width).toBeCloseTo(98.5, 5);
        expect(corner.top + corner.height).toBeCloseTo(97, 5);
        expect(vrPanelRect(layout, { column: 0, row: 0, columns: 9, rows: 9 }))
            .toEqual(jasmine.objectContaining({ left: 1.5, top: 3 }));
    });
});
