import { ComponentFixture, TestBed } from "@angular/core/testing";
import { BehaviorSubject } from "rxjs";
import { GenUiRenderComponent } from "./gen-ui-render.component";
import { GenUiService } from "../../services/gen-ui.service";

describe("GenUiRenderComponent", () => {
    let fixture: ComponentFixture<GenUiRenderComponent>;

    beforeEach(async () => {
        await TestBed.configureTestingModule({
            imports: [GenUiRenderComponent],
            providers: [{
                provide: GenUiService,
                useValue: { uiCode$: new BehaviorSubject<string | null>(null), uiState$: new BehaviorSubject<any>(null) },
            }],
        }).compileComponents();
        fixture = TestBed.createComponent(GenUiRenderComponent);
        fixture.nativeElement.style.cssText = "position: fixed; width: 400px; height: 300px;";
        document.body.appendChild(fixture.nativeElement);
        fixture.detectChanges();
    });

    afterEach(() => fixture.nativeElement.remove());

    it("lets generated full-height layouts reach the bottom of the overlay", async () => {
        (fixture.componentInstance as any).rebuildSandbox("const App = () => null;");
        const doc = fixture.nativeElement.querySelector("iframe").contentDocument as Document;
        const deadline = Date.now() + 10000;
        while (!doc.getElementById("app-root") && Date.now() < deadline) {
            await new Promise(resolve => setTimeout(resolve, 50));
        }
        expect(doc.getElementById("app-root")!.getBoundingClientRect().height).toBe(300);
    });
});
