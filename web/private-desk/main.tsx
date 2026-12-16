// The maintainer's approval desk: the site's page with the real drafts. `grumble desk` builds it
// (vite.desk.config.ts) and serves it with src/grumble/desk_server.py. It is never deployed.
import "./zod-setup";

import { type FormEvent, StrictMode, useCallback, useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import { ApprovalDesk } from "#/components/grumble/desk";
import { ThemeToggle } from "#/components/theme-toggle";
import { Button } from "#/components/ui/button";
import { Input } from "#/components/ui/input";
import { Label } from "#/components/ui/label";
import { type DeskSource, Drafts } from "#/lib/desk";
import { applyTheme, isTheme } from "#/lib/theme";
import logo from "../public/brand/grumble-192.png";
import "./styles.css";

const saved = localStorage.getItem("theme");
applyTheme(isTheme(saved) ? saved : "system");

class SignedOut extends Error {}

async function ask(path: string, body?: unknown): Promise<unknown> {
	const response = await fetch(path, {
		method: body === undefined ? "GET" : "POST",
		headers: body === undefined ? {} : { "content-type": "application/json" },
		body: body === undefined ? undefined : JSON.stringify(body),
	}).catch(() => {
		throw new Error("The desk isn't answering. Is `grumble desk` still running?");
	});
	const reply = (await response.json()) as { message?: string };
	if (response.status === 401) throw new SignedOut(reply.message);
	if (!response.ok) throw new Error(reply.message ?? "That didn't work.");
	return reply;
}

function App() {
	const [signedIn, setSignedIn] = useState<boolean | null>(null);
	const [brief, setBrief] = useState("");
	const source = useMemo<DeskSource>(() => {
		async function signedInOnly<T>(work: Promise<T>) {
			try {
				return await work;
			} catch (error) {
				if (error instanceof SignedOut) setSignedIn(false);
				throw error;
			}
		}
		return {
			load: async () => {
				const found = Drafts.parse(await signedInOnly(ask("/api/desk")));
				setBrief(found.brief);
				return found.drafts;
			},
			decide: async (d) => void (await signedInOnly(ask("/api/decide", d))),
		};
	}, []);
	const check = useCallback(() => {
		ask("/api/desk").then(
			() => setSignedIn(true),
			() => setSignedIn(false),
		);
	}, []);
	useEffect(check, [check]);

	return (
		<>
			<header className="border-b">
				<div className="mx-auto flex max-w-6xl items-center gap-3 px-6 py-3">
					<img src={logo} alt="" width={32} height={32} className="size-8" />
					<span className="font-semibold text-lg tracking-tight">Grumble</span>
					<span className="rounded-full border px-3 py-0.5 text-muted-foreground text-sm">Private</span>
					<div className="ml-auto">
						<ThemeToggle />
					</div>
				</div>
			</header>
			<main className="mx-auto max-w-6xl px-6 py-12">
				<h1 className="font-medium text-4xl tracking-tight">Approval desk</h1>
				{signedIn === null && <p className="mt-6 text-muted-foreground">Loading…</p>}
				{signedIn === false && <SignIn done={() => setSignedIn(true)} />}
				{signedIn && (
					<>
						{brief && (
							<p className="mt-5 max-w-3xl whitespace-pre-wrap text-muted-foreground leading-relaxed">
								{brief}
							</p>
						)}
						<div className="mt-10">
							<h2 className="sr-only">Drafts</h2>
							<ApprovalDesk source={source} />
						</div>
					</>
				)}
			</main>
		</>
	);
}

function SignIn({ done }: { done: () => void }) {
	const [password, setPassword] = useState("");
	const [message, setMessage] = useState("");
	const [busy, setBusy] = useState(false);
	async function submit(event: FormEvent) {
		event.preventDefault();
		setBusy(true);
		setMessage("");
		try {
			await ask("/api/login", { password });
			done();
		} catch (error) {
			setMessage(error instanceof Error ? error.message : "That didn't work.");
			setBusy(false);
		}
	}
	return (
		<form onSubmit={submit} className="mt-8 grid max-w-sm gap-3">
			<Label htmlFor="password">Password</Label>
			<Input
				id="password"
				type="password"
				autoComplete="current-password"
				value={password}
				onChange={(e) => setPassword(e.target.value)}
				required
			/>
			{message && (
				<p role="alert" className="text-destructive text-sm">
					{message}
				</p>
			)}
			<Button type="submit" disabled={busy} className="justify-self-start">
				{busy ? "Checking…" : "Open the desk"}
			</Button>
		</form>
	);
}

const root = document.getElementById("desk");
if (root)
	createRoot(root).render(
		<StrictMode>
			<App />
		</StrictMode>,
	);
