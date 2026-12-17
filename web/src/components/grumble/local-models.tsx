import { Cpu } from "lucide-react";

const MODELS = [
	{ name: "Qwen4-35B-A3B", licence: "Apache 2.0", job: "Does the reading, writing and answering" },
	{ name: "Gemma 4 26B", licence: "Apache 2.0", job: "Checks what Qwen reads out of legal orders" },
	{ name: "bge-small-en-v1.5", licence: "MIT", job: "Compares meanings, for search and sorting" },
];

/** The AI quality page's note that every model here is self-hosted, why, and which ones they are. */
export function LocalModels() {
	return (
		<section
			aria-labelledby="local-models"
			className="mb-12 grid gap-8 rounded-3xl border border-brand/25 bg-brand/5 p-7 md:p-10 lg:grid-cols-2"
		>
			<div>
				<h2 id="local-models" className="flex items-center gap-3 font-medium text-2xl tracking-tight">
					<Cpu className="size-7 shrink-0 text-brand" aria-hidden="true" />
					The AI runs on the project's own machine
				</h2>
				<p className="mt-3 text-muted-foreground leading-relaxed">
					Every job on this page is done by open models that Grumble hosts itself. None of it goes through a
					paid AI service such as ChatGPT.
				</p>
				<ul className="mt-4 grid list-disc gap-1.5 pl-5 text-muted-foreground leading-relaxed">
					<li>The text the models read stays on the machine.</li>
					<li>There is no charge per request, so a test can be run again as often as needed.</li>
					<li>A model changes only when the project changes it, so scores stay comparable.</li>
				</ul>
				<p className="mt-4 text-[13px] text-muted-foreground leading-relaxed">
					The test questions and their right answers are the exception. An outside AI assistant wrote those,
					and it does none of the jobs.
				</p>
			</div>
			<dl className="divide-y self-start border-y">
				{MODELS.map((m) => (
					<div key={m.name} className="py-3">
						<dt className="font-semibold">{m.name}</dt>
						<dd className="text-muted-foreground text-sm">
							{m.job}. Open licence: {m.licence}.
						</dd>
					</div>
				))}
			</dl>
		</section>
	);
}
