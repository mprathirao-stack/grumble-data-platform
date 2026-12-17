import { GitHubIcon } from "#/components/site/github-icon";
import { onGitHub, REPO } from "#/lib/repo";

const PARTS = [
	{
		name: "The guide",
		text: "Every part of the project and how the pieces fit together",
		href: onGitHub("about"),
	},
	{
		name: "The decisions",
		text: "What was chosen, what else was considered and why",
		href: onGitHub("decisions"),
	},
	{ name: "The daily run", text: "The steps that run every day, in order", href: onGitHub("pipeline") },
	{ name: "The tests", text: "The checks that run on every change to the code", href: onGitHub("tests") },
];

/** The home page's pointer to the repository, with the best places to start reading. */
export function CodeOnGitHub() {
	return (
		<div className="reveal mt-5 grid gap-8 rounded-3xl border border-brand/25 bg-brand/5 p-7 md:p-10 lg:grid-cols-2">
			<div>
				<h3 className="flex items-center gap-3 font-semibold text-2xl tracking-tight">
					<GitHubIcon className="size-8 shrink-0" />
					The code is on GitHub
				</h3>
				<p className="mt-3 text-muted-foreground leading-relaxed">
					Everything behind this site is public: the code, the tests, the plans and a record of each change.
					Most sections and pages here also link to the file that does the work.
				</p>
				<a
					href={REPO}
					className="mt-6 inline-flex items-center gap-2 rounded-full bg-primary px-5 py-2.5 font-semibold text-[13px] text-primary-foreground transition hover:opacity-90 focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2 focus-visible:ring-offset-background"
				>
					<GitHubIcon className="size-4" />
					Open the repository
				</a>
			</div>
			<ul className="divide-y border-y">
				{PARTS.map((p) => (
					<li key={p.name} className="py-3">
						<a href={p.href} className="font-semibold text-brand underline-offset-4 hover:underline">
							{p.name}
						</a>
						<p className="text-muted-foreground text-sm">{p.text}</p>
					</li>
				))}
			</ul>
		</div>
	);
}
