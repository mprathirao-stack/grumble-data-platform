import { ArrowRight, Check, Layers, MoonStar, Sparkles } from "lucide-react";
import type { CSSProperties, ReactNode } from "react";
import { Backdrop } from "#/components/site/backdrop";
import { Eyebrow } from "#/components/site/eyebrow";
import { Section, SectionHeader } from "#/components/site/section";
import { TintedPanel } from "#/components/site/tinted-panel";
import { Button } from "#/components/ui/button";
import { stagger, useReveal } from "#/lib/motion";

// The starter home page, and the working example of the house design style (the `design` skill).
// Replace the words with your own; keep the patterns.

type LandingProps = {
	/** The headline. */
	message: string;
	description: string;
	/** A small line under the buttons, e.g. where the data came from. */
	footnote?: ReactNode;
};

export function Landing({ message, description, footnote }: LandingProps) {
	useReveal();
	return (
		<>
			<Hero message={message} description={description} footnote={footnote} />
			<HowItWorks />
			<Features />
			<Proof />
			<CallToAction />
		</>
	);
}

function Hero({ message, description, footnote }: LandingProps) {
	return (
		<section className="relative isolate overflow-hidden px-6 pt-16 pb-24 md:pt-24 md:pb-32">
			{/* Placeholder: replace with a backdrop drawn for this app (see the design skill). */}
			<Backdrop variant="rings" />
			<div className="mx-auto grid max-w-6xl items-center gap-12 lg:grid-cols-2">
				<div>
					<Eyebrow className="rise" style={stagger(0, 110, 160)}>
						Your new app
					</Eyebrow>
					<h1
						className="rise mt-4 text-balance font-medium text-4xl leading-[1.05] tracking-tight md:text-5xl lg:text-[3.5rem]"
						style={stagger(1, 110, 160)}
					>
						{message}
					</h1>
					<p
						className="rise mt-6 max-w-xl text-lg text-muted-foreground leading-relaxed md:text-xl"
						style={stagger(2, 110, 160)}
					>
						{description}
					</p>
					<div className="rise mt-8 flex flex-wrap gap-3" style={stagger(3, 110, 160)}>
						<Button asChild size="lg" className="group rounded-full px-6 font-semibold">
							<a href="#how-it-works">
								See how it works
								<ArrowRight className="transition-transform group-hover:translate-x-0.5" />
							</a>
						</Button>
						<Button asChild size="lg" variant="outline" className="rounded-full px-6 font-semibold">
							<a href="#features">What's inside</a>
						</Button>
					</div>
					{footnote && (
						<p className="rise mt-6 text-muted-foreground text-xs" style={stagger(4, 110, 160)}>
							{footnote}
						</p>
					)}
				</div>
				<ProductMock style={stagger(4, 110, 160)} />
			</div>
		</section>
	);
}

/** A mock of the product on the right of the hero: real-looking rows, not a stock picture. */
function ProductMock({ style }: { style: CSSProperties }) {
	const rows = [
		{ title: "Walk Rex", detail: "Meadow loop · 32 min", done: true },
		{ title: "Water the tomatoes", detail: "Garden · 5 min", done: false },
		{ title: "Read one chapter", detail: "Evening · 20 min", done: false },
	];
	return (
		<div className="rise rounded-[2rem] border bg-card p-3 shadow-brand/10 shadow-xl" style={style}>
			<div className="flex items-center justify-between px-3 pt-2 pb-3">
				<p className="font-semibold text-[13px]">Today</p>
				<p className="text-muted-foreground text-xs">3 things</p>
			</div>
			<ul className="space-y-2">
				{rows.map((row, i) => (
					<li
						key={row.title}
						className="relative flex items-center gap-3 rounded-2xl border bg-background p-4 transition-all hover:-translate-y-0.5 hover:shadow-md"
					>
						{i === 0 && (
							<span className="absolute -top-2.5 left-4 rounded-full bg-brand px-2.5 py-0.5 font-bold text-[10px] text-brand-foreground uppercase tracking-wider">
								Top pick
							</span>
						)}
						<span
							className={
								row.done
									? "flex size-6 items-center justify-center rounded-full bg-brand text-brand-foreground"
									: "size-6 rounded-full border-2"
							}
						>
							{row.done && <Check className="size-3.5" />}
						</span>
						<div>
							<p className="font-semibold text-sm">{row.title}</p>
							<p className="text-muted-foreground text-xs">{row.detail}</p>
						</div>
					</li>
				))}
			</ul>
		</div>
	);
}

function HowItWorks() {
	const steps = [
		{ title: "Write it down", body: "Add what matters today in a sentence.", tile: <MiniInput /> },
		{ title: "See it together", body: "Everything in one calm list, in order.", tile: <MiniList /> },
		{ title: "Tick it off", body: "Mark it done and watch the day fill up.", tile: <MiniDone /> },
	];
	return (
		<Section id="how-it-works" tone="muted">
			<SectionHeader
				eyebrow="How it works"
				title="Three steps, nothing more"
				lead="Each step shows a small piece of the real thing, not a stock icon."
			/>
			<div className="mt-14 grid gap-6 md:grid-cols-3">
				{steps.map((step, i) => (
					<div key={step.title} className="reveal" style={stagger(i)}>
						<div className="flex h-48 items-center justify-center rounded-2xl border bg-background p-6">
							{step.tile}
						</div>
						<div className="mt-5 flex items-center gap-3">
							<span className="flex size-7 items-center justify-center rounded-full bg-brand/10 font-bold text-brand text-xs">
								{i + 1}
							</span>
							<h3 className="font-semibold text-lg tracking-tight">{step.title}</h3>
						</div>
						<p className="mt-2 text-muted-foreground text-sm leading-relaxed">{step.body}</p>
					</div>
				))}
			</div>
		</Section>
	);
}

function MiniInput() {
	return (
		<div className="w-full rounded-xl border bg-card p-3 shadow-sm">
			<p className="text-muted-foreground text-xs">New item</p>
			<p className="mt-1 font-medium text-sm">
				Walk Rex
				<span className="ml-0.5 inline-block h-4 w-px translate-y-0.5 bg-brand" />
			</p>
		</div>
	);
}

function MiniList() {
	return (
		<div className="w-full space-y-2">
			{["w-3/4", "w-2/3", "w-1/2"].map((width) => (
				<div key={width} className="flex items-center gap-2 rounded-lg border bg-card p-2">
					<span className="size-3 rounded-full border-2" />
					<span className={`h-2 rounded-full bg-muted ${width}`} />
				</div>
			))}
		</div>
	);
}

function MiniDone() {
	return (
		<div className="flex flex-col items-center gap-3">
			<span className="flex size-14 items-center justify-center rounded-full bg-brand text-brand-foreground shadow-brand/30 shadow-lg">
				<Check className="size-7" />
			</span>
			<span className="rounded-full border bg-card px-3 py-1 font-semibold text-xs">3 of 3 done</span>
		</div>
	);
}

function Features() {
	return (
		<Section id="features">
			<SectionHeader
				eyebrow="What's inside"
				title="Built to be changed"
				lead="Every panel keeps one colour for one meaning, set once and inherited by its icon and artwork."
			/>
			<div className="mt-14 grid gap-5 md:grid-cols-3">
				<TintedPanel
					accent="chart-1"
					icon={<Sparkles className="size-5" />}
					title="Designed from the start"
					style={stagger(0)}
				>
					Type, spacing and motion follow one style, so new pages fit in without effort.
				</TintedPanel>
				<TintedPanel
					accent="chart-2"
					icon={<MoonStar className="size-5" />}
					title="Light and dark"
					style={stagger(1)}
				>
					Colours come from theme variables, so both modes work everywhere.
				</TintedPanel>
				<TintedPanel
					accent="chart-3"
					icon={<Layers className="size-5" />}
					title="Pieces to reuse"
					style={stagger(2)}
				>
					Sections, panels, backdrops and motion live in src/components/site.
				</TintedPanel>
			</div>
		</Section>
	);
}

function Proof() {
	const stats = [
		{ value: "5", label: "Ready-made page pieces" },
		{ value: "1", label: "Command to check everything" },
		{ value: "0", label: "Animation libraries needed" },
	];
	return (
		<Section tone="muted">
			<div className="grid gap-10 md:grid-cols-3">
				{stats.map((stat, i) => (
					<div key={stat.label} className="reveal" style={stagger(i)}>
						<p className="font-semibold text-3xl text-brand tabular-nums tracking-tight md:text-4xl">
							{stat.value}
						</p>
						<p className="mt-2 text-muted-foreground text-sm">{stat.label}</p>
					</div>
				))}
			</div>
		</Section>
	);
}

function CallToAction() {
	return (
		<Section>
			<div className="reveal relative isolate overflow-hidden rounded-[2.5rem] border border-brand/15 bg-brand/5 px-8 py-16 text-center md:px-16">
				<Backdrop variant="grid" />
				<h2 className="mx-auto max-w-2xl text-balance font-semibold text-3xl tracking-tight md:text-4xl">
					Make it yours
				</h2>
				<p className="mx-auto mt-4 max-w-xl text-muted-foreground leading-relaxed">
					Change the words in src/components/site/landing.tsx, and the accent colour (--brand) in
					src/styles.css.
				</p>
				<Button asChild size="lg" className="group mt-8 rounded-full px-7 font-semibold">
					<a href="#top">
						Back to the top
						<ArrowRight className="transition-transform group-hover:translate-x-0.5" />
					</a>
				</Button>
			</div>
		</Section>
	);
}
