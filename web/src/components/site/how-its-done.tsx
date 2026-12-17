import type { ReactNode } from "react";
import { GitHubIcon } from "#/components/site/github-icon";
import { type CODE, onGitHub } from "#/lib/repo";

/** The technical side of a page or section, set apart from its plain-words introduction, with its code. */
export function HowItsDone({ children, code }: { children: ReactNode; code?: keyof typeof CODE }) {
	return (
		<div className="mt-5 border-brand/40 border-l-2 pl-4 text-[15px] text-muted-foreground leading-relaxed">
			<p>
				<span className="font-semibold text-foreground">How it's done: </span>
				{children}
			</p>
			{code && (
				<a
					href={onGitHub(code)}
					className="mt-2 inline-flex items-center gap-1.5 font-semibold text-brand text-sm underline-offset-4 hover:underline"
				>
					<GitHubIcon className="size-4" />
					{code === "about" ? "Read the guide on GitHub" : "See the code on GitHub"}
				</a>
			)}
		</div>
	);
}
