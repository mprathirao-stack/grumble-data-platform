import { expect, test } from "bun:test";
import { type Decision, type Draft, Evidence, exampleDesk, groups } from "./desk";

function memory(start: Record<string, string> = {}) {
	const kept = new Map(Object.entries(start));
	return {
		getItem: (k: string) => kept.get(k) ?? null,
		setItem: (k: string, v: string) => void kept.set(k, v),
	};
}
const on = (d: Draft, decision: Decision["decision"], more: Partial<Decision> = {}): Decision => ({
	id: d.id,
	seen: d.seen,
	decision,
	title: d.title,
	text: d.text,
	reason: "",
	wrong: false,
	...more,
});
const first = async (desk: ReturnType<typeof exampleDesk>) => (await desk.load())[0] as Draft;

test("a decision is kept in this browser and can be reset", async () => {
	const store = memory();
	const desk = exampleDesk(store);
	await desk.decide(on(await first(desk), "approved"));
	expect((await first(exampleDesk(store))).state).toBe("approved");
	desk.reset();
	expect((await first(exampleDesk(store))).state).toBe("waiting");
});

test("a fix replaces the wording and needs a change and a reason", async () => {
	const desk = exampleDesk(memory());
	const draft = await first(desk);
	expect(desk.decide(on(draft, "changed", { reason: "x" }))).rejects.toThrow("Nothing was changed");
	expect(desk.decide(on(draft, "changed", { text: "New" }))).rejects.toThrow("Give a reason");
	expect(desk.decide(on(draft, "changed", { text: " ", reason: "x" }))).rejects.toThrow("needs a title");
	await desk.decide(on(draft, "changed", { text: "New", reason: "The log says otherwise" }));
	expect(await first(desk)).toMatchObject({
		text: "New",
		state: "changed",
		reason: "The log says otherwise",
	});
});

test("an edited draft can't be approved as it was, and sending back needs a reason", async () => {
	const desk = exampleDesk(memory());
	const draft = await first(desk);
	expect(desk.decide(on(draft, "approved", { text: "New" }))).rejects.toThrow("Save your fix");
	expect(desk.decide(on(draft, "sent back"))).rejects.toThrow("Give a reason");
	expect((await first(desk)).state).toBe("waiting");
});

test("unreadable or blocked storage starts from the examples", async () => {
	expect((await first(exampleDesk(memory({ "desk-examples": "{" })))).state).toBe("waiting");
	const blocked = {
		getItem: () => {
			throw new Error("blocked");
		},
		setItem: () => {
			throw new Error("blocked");
		},
	};
	const desk = exampleDesk(blocked);
	await desk.decide(on(await first(desk), "approved"));
	expect((await first(desk)).state).toBe("approved");
});

test("a document's sections are listed together in reading order, other drafts by kind", async () => {
	const [incident, example] = (await exampleDesk(memory()).load()) as [Draft, Draft];
	const section = (id: string, title: string): Draft => ({ ...example, id, title });
	const found = groups([
		section("prd-132-not-in-scope", "Not in scope: Reader feedback"),
		incident,
		section("prd-132-problem", "Problem: Reader feedback"),
		section("prd-140-users", "Users: Another: thing"),
		example,
	]);
	expect(found.map((g) => [g.key, g.heading, g.rows.map((r) => r.label)])).toEqual([
		["prd-132", "Reader feedback", ["Problem", "Not in scope"]],
		["incident", "", [incident.title]],
		["prd-140", "Another: thing", ["Users"]],
		["prd", "", [example.title]],
	]);
});

test("only this project's own pages on GitHub become links in the evidence", () => {
	const from = (url: string) => Evidence.safeParse({ source: "Issue #7", url, text: "x" }).success;
	expect(from("https://github.com/mprathirao-stack/grumble-data-platform/issues/7")).toBe(true);
	expect(from("https://example.com/")).toBe(false);
	expect(from("javascript:alert(1)")).toBe(false);
});
