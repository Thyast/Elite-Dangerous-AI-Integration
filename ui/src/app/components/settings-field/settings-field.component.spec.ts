import { TestBed } from "@angular/core/testing";
import { TranslateModule, TranslateService } from "@ngx-translate/core";
import { SettingsFieldComponent } from "./settings-field.component";
import { ListSetting } from "../../services/plugin-settings";
import { UISectionService } from "../../services/ui-section.service";
import { NoopAnimationsModule } from "@angular/platform-browser/animations";
import { ConfirmationDialogService } from "../../services/confirmation-dialog.service";
import { of } from "rxjs";

describe("generic list settings", () => {
    beforeEach(async () => {
        await TestBed.configureTestingModule({
            imports: [SettingsFieldComponent, TranslateModule.forRoot(), NoopAnimationsModule],
        }).compileComponents();
        const translate = TestBed.inject(TranslateService);
        translate.setTranslation("en", {
            library: {title: "Library", count: "{{count}} entries", confirmDelete: 'Delete {{title}} and {{sessions}} sessions?'},
            common: {moreActions: "More actions", details: "Details", confirm: "Confirm", cancel: "Cancel"},
        });
        translate.use("en");
    });

    function createList() {
        const fixture = TestBed.createComponent(SettingsFieldComponent);
        fixture.componentRef.setInput("field", {
            key: "library", type: "list", label: "library.title", readonly: false,
            items: [{ key: "one", title: "First", group: "Category", suffix: "v2",
                details: [{ type: "action", action: "inspect", text: { text: "Inspect" }, payload: { id: "one" } }] },
                { key: "two", title: "Second", group: "Category" }],
            count_labels: { one: "library.count", many: "library.count" },
            row_actions: [{ action: "rename", icon: "edit", label: "Rename", inline_edit: true }],
        } as ListSetting);
        fixture.detectChanges();
        return fixture;
    }

    it("renders translated groups and generic details, and collapses their rows", () => {
        const fixture = createList();
        const root: HTMLElement = fixture.nativeElement;
        const actions: unknown[] = [];
        fixture.componentInstance.uiAction.subscribe(action => actions.push(action));
        expect(root.textContent).toContain("Library");
        expect(root.querySelector(".list-group-count")!.textContent).toContain("2 entries");
        expect(root.querySelector(".list-row-title")!.textContent).toContain("First v2");
        (root.querySelector("app-plugin-content button") as HTMLButtonElement).click();
        expect(actions).toEqual([{ action: "inspect", payload: { id: "one" } }]);
        (root.querySelector(".list-group") as HTMLButtonElement).click();
        fixture.detectChanges();
        expect(root.querySelectorAll(".list-row").length).toBe(0);
    });

    it("passes the edited title and row identity to the owner action", () => {
        const fixture = createList();
        const root: HTMLElement = fixture.nativeElement;
        const actions: unknown[] = [];
        fixture.componentInstance.listAction.subscribe(action => actions.push(action));
        (root.querySelector(".list-row-actions button") as HTMLButtonElement).click();
        fixture.detectChanges();
        const input = root.querySelector(".rename-input") as HTMLInputElement;
        input.value = "Renamed";
        input.dispatchEvent(new Event("input"));
        input.dispatchEvent(new KeyboardEvent("keyup", { key: "Enter" }));
        expect(actions).toEqual([{ action: "rename", rowKey: "one", value: "Renamed" }]);
    });

    it("renders a left checkbox, greys suspended modules and keeps the unchecked box orange", () => {
        const fixture = createList();
        const field = fixture.componentInstance.field;
        const module = {key: "beam", title: "Beam Laser", meta: "Long Range G5",
            checked: false, tone: "muted", checkbox_action: "set_module_enabled",
            checkbox_label: "Include module", checkbox_payload: {plan_id: "plan", step_id: "beam"}};
        fixture.componentRef.setInput("field", {...field, items: [module]});
        fixture.detectChanges();
        const root: HTMLElement = fixture.nativeElement;
        const input = root.querySelector<HTMLInputElement>(".row-checkbox")!;
        const title = root.querySelector<HTMLElement>(".list-row-title")!;
        expect(input.checked).toBeFalse();
        expect(root.querySelector(".list-row")?.classList.contains("row-suspended")).toBeTrue();
        expect(getComputedStyle(input).borderTopColor).toContain("255, 152, 0");
        expect(getComputedStyle(input).borderTopWidth).toBe("1px");
        expect(getComputedStyle(title).color).toBe("rgb(136, 136, 136)");
        const inputLeft = input.getBoundingClientRect().left;
        expect(inputLeft).toBeLessThan(title.getBoundingClientRect().left);
        expect(title.getBoundingClientRect().left - input.getBoundingClientRect().right).toBeLessThan(20);
        const actions: unknown[] = [];
        fixture.componentInstance.uiAction.subscribe(action => actions.push(action));
        input.click();
        expect(actions).toEqual([{action: "set_module_enabled", payload: {
            plan_id: "plan", step_id: "beam", enabled: true,
        }}]);
        // The server owns the state: retain the previous selection until it responds.
        expect(input.checked).toBeFalse();
        fixture.componentRef.setInput("field", {...field, items: [{...module, checked: true}]});
        fixture.detectChanges();
        expect(input.checked).toBeTrue();
        input.click();
        expect(actions[1]).toEqual({action: "set_module_enabled", payload: {
            plan_id: "plan", step_id: "beam", enabled: false,
        }});
        expect(input.checked).toBeTrue();
        fixture.destroy();
    });

    it("keeps the compact summary visible with details initially closed", () => {
        const fixture = createList();
        fixture.componentRef.setInput("field", {...fixture.componentInstance.field,
            details_collapsible: true,
            items: [{key: "one", title: "First",
                summary: [{type: "text", text: {text: "Modules 75%"}}],
                details: [{type: "text", text: {text: "Full progress"}}]}],
        });
        fixture.detectChanges();
        const root: HTMLElement = fixture.nativeElement;
        expect(root.querySelector(".list-row-text")!.textContent).toContain("Modules 75%");
        const details = root.querySelector("details")!;
        expect(details.open).toBeFalse();
        expect(details.textContent).toContain("Full progress");
        details.querySelector("summary")!.click();
        expect(details.open).toBeTrue();
        const sections = TestBed.inject(UISectionService);
        sections.apply(root, {request_id: "collapse-row", expanded: false, name: "First"},
            () => fixture.detectChanges());
        expect(details.open).toBeFalse();
        sections.apply(root, {request_id: "expand-row", expanded: true, name: "one"},
            () => fixture.detectChanges());
        expect(details.open).toBeTrue();
    });

    it("reveals a newly highlighted row in a collapsed group, then allows collapsing it again", () => {
        const fixture = createList();
        const root: HTMLElement = fixture.nativeElement;
        root.querySelector<HTMLButtonElement>(".list-group")!.click();
        fixture.detectChanges();
        expect(root.querySelectorAll(".list-row").length).toBe(0);
        const field = fixture.componentInstance.field;
        fixture.componentRef.setInput("field", {...field,
            items: field.items?.map(row => ({...row, highlighted: row.key === "one"})),
        });
        fixture.detectChanges();
        expect(root.querySelector(".list-row.highlighted .list-row-title")!.textContent).toContain("First");
        root.querySelector<HTMLButtonElement>(".list-group")!.click();
        fixture.detectChanges();
        expect(root.querySelectorAll(".list-row").length).toBe(0);
    });

    it("scrolls to the highlighted row when a hidden opt-in list becomes visible, without overriding manual scrolling", async () => {
        const fixture = TestBed.createComponent(SettingsFieldComponent);
        const container = document.createElement("div");
        container.className = "tab-content-container";
        container.style.cssText = "position:fixed;top:0;left:0;width:400px;height:180px;overflow:auto;display:none";
        document.body.appendChild(container);
        container.appendChild(fixture.nativeElement);
        const rows = Array.from({length: 30}, (_, i) => ({key: String(i), title: `Stop ${i}`, highlighted: i === 25}));
        try {
            fixture.componentRef.setInput("field", {key: "hops", type: "list", items: rows, scroll_to_highlighted: true});
            fixture.detectChanges();
            await new Promise(resolve => setTimeout(resolve, 100));
            expect(container.scrollTop).toBe(0);
            container.style.display = "block";
            await new Promise(resolve => setTimeout(resolve, 200));
            const row = container.querySelector<HTMLElement>(".list-row.highlighted")!;
            expect(container.scrollTop).toBeGreaterThan(0);
            expect(row.getBoundingClientRect().bottom).toBeLessThanOrEqual(container.getBoundingClientRect().bottom + 1);
            container.scrollTop = 0;
            fixture.componentRef.setInput("field", {key: "hops", type: "list", items: [...rows], scroll_to_highlighted: true});
            fixture.detectChanges();
            await new Promise(resolve => setTimeout(resolve, 100));
            expect(container.scrollTop).toBe(0);
            fixture.componentRef.setInput("field", {key: "hops", type: "list",
                items: rows.map((item, i) => ({...item, highlighted: i === 29})), scroll_to_highlighted: true});
            fixture.detectChanges();
            await new Promise(resolve => setTimeout(resolve, 200));
            expect(container.scrollTop).toBeGreaterThan(0);
        } finally {
            fixture.destroy();
            container.remove();
        }
    });

    it("does not scroll a highlighted list without the opt-in flag", async () => {
        const fixture = TestBed.createComponent(SettingsFieldComponent);
        const container = document.createElement("div");
        container.className = "tab-content-container";
        container.style.cssText = "position:fixed;top:0;left:0;width:400px;height:180px;overflow:auto";
        document.body.appendChild(container);
        container.appendChild(fixture.nativeElement);
        try {
            fixture.componentRef.setInput("field", {key: "hops", type: "list",
                items: Array.from({length: 30}, (_, i) => ({key: String(i), title: `Stop ${i}`, highlighted: i === 25}))});
            fixture.detectChanges();
            await new Promise(resolve => setTimeout(resolve, 150));
            expect(container.scrollTop).toBe(0);
        } finally {
            fixture.destroy();
            container.remove();
        }
    });

    it("keeps secondary actions in a menu and requires confirmation before deletion", async () => {
        const fixture = createList();
        const row = {key: "one", title: "First", params: {sessions: 2}};
        const remove = {action: "delete", icon: "delete", label: "Delete", secondary: true,
            danger: true, confirmation: "library.confirmDelete"};
        fixture.componentRef.setInput("field", {...fixture.componentInstance.field,
            items: [row], row_actions: [
                {action: "activate", icon: "play_arrow", label: "Activate"},
                {action: "rename", icon: "edit", label: "Rename", inline_edit: true, secondary: true},
                remove,
            ],
        });
        fixture.detectChanges();
        const root: HTMLElement = fixture.nativeElement;
        expect(root.querySelectorAll(".list-row-actions > button").length).toBe(2);
        const confirm = spyOn(TestBed.inject(ConfirmationDialogService), "openConfirmationDialog").and.returnValue(of(false));
        const emitted: unknown[] = [];
        fixture.componentInstance.listAction.subscribe(action => emitted.push(action));
        root.querySelector<HTMLButtonElement>('button[aria-label="More actions"]')!.click();
        fixture.detectChanges();
        await fixture.whenStable();
        const deleteButton = Array.from(document.querySelectorAll<HTMLButtonElement>("button[mat-menu-item]"))
            .find(button => button.textContent?.includes("Delete"))!;
        deleteButton.click();
        expect(confirm).toHaveBeenCalledWith(jasmine.objectContaining({message: "Delete First and 2 sessions?"}));
        expect(emitted).toEqual([]);
        confirm.and.returnValue(of(true));
        fixture.componentInstance.onListAction(remove, row);
        expect(emitted).toEqual([{action: "delete", rowKey: "one"}]);
    });
});
