// The SQL page's editor: CodeMirror, with coloured SQL and suggestions. It is imported only by the SQL
// page and only after that page is shown. Until it has loaded, or if it can't, the page has a plain
// text box instead.

import {
	acceptCompletion,
	autocompletion,
	type CompletionContext,
	closeBrackets,
	closeBracketsKeymap,
	completionKeymap,
} from "@codemirror/autocomplete";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { SQLDialect, sql } from "@codemirror/lang-sql";
import { bracketMatching, HighlightStyle, syntaxHighlighting } from "@codemirror/language";
import { EditorState } from "@codemirror/state";
import { EditorView, keymap } from "@codemirror/view";
import { tags } from "@lezer/highlight";
import { columnsIn, schemaOf } from "./sql-suggest";
import type { TableIndex } from "./table-data";

// the part of DuckDB's SQL that is useful for reading tables; anything else still runs
const DuckDB = SQLDialect.define({
	keywords:
		"all and any as asc between by case cast cross cube current desc describe distinct else end escape " +
		"except exclude exists explain false filter first following for from full group grouping having ilike in " +
		"inner intersect interval is join last lateral left like limit natural not null nulls offset on or " +
		"order outer over partition pivot preceding qualify range recursive replace right rollup row rows " +
		"sample select semi sets show similar summarize table then to true unbounded union unnest unpivot " +
		"using values when where window with within",
	types:
		"bigint boolean date decimal double float hugeint integer json real smallint text time timestamp " +
		"tinyint varchar",
	builtin:
		"abs any_value arg_max arg_min avg ceil coalesce concat contains count current_date date_diff " +
		"date_part date_trunc day dense_rank extract first_value floor greatest lag last_value lead least " +
		"length list ln log lower max median min mode month now ntile nullif percent_rank power quantile_cont " +
		"quarter rank regexp_matches regexp_replace round row_number split_part sqrt starts_with stddev " +
		"strftime string_agg strptime substring sum trim try_cast upper variance week year",
	doubleDollarQuotedStrings: true,
	caseInsensitiveIdentifiers: true,
	operatorChars: "*+-%<>!=&|~^/:",
});

// the site's own colours, mixed with the text colour so they are dark or light enough to read
const ink = (color: string) => `color-mix(in oklab, var(--${color}) 70%, var(--foreground))`;
const colours = HighlightStyle.define([
	{ tag: tags.keyword, color: "var(--brand)", fontWeight: "600" },
	{ tag: tags.standard(tags.name), color: ink("chart-2") },
	{ tag: tags.typeName, color: ink("chart-2") },
	{ tag: [tags.string, tags.special(tags.string)], color: ink("chart-1") },
	{ tag: [tags.number, tags.bool, tags.null], color: ink("chart-4") },
	{ tag: tags.comment, color: "var(--muted-foreground)", fontStyle: "italic" },
]);

const look = EditorView.theme({
	"&": { fontSize: "0.875rem" },
	"&.cm-focused": { outline: "none" },
	".cm-scroller": { fontFamily: "var(--font-mono)", lineHeight: "1.625", maxHeight: "32rem" },
	".cm-content": { padding: "1rem 0", minHeight: "15rem", caretColor: "var(--foreground)" },
	".cm-line": { padding: "0 1rem" },
	"&.cm-focused .cm-matchingBracket": { backgroundColor: "var(--muted)", outline: "1px solid var(--border)" },
	".cm-tooltip": {
		backgroundColor: "var(--popover)",
		color: "var(--popover-foreground)",
		border: "1px solid var(--border)",
		borderRadius: "0.75rem",
		boxShadow: "0 8px 24px rgb(0 0 0 / 0.12)",
	},
	".cm-tooltip.cm-tooltip-autocomplete > ul": {
		fontFamily: "var(--font-mono)",
		maxHeight: "16rem",
		borderRadius: "inherit",
	},
	".cm-tooltip.cm-tooltip-autocomplete > ul > li": { padding: "0.25rem 0.75rem" },
	".cm-tooltip.cm-tooltip-autocomplete > ul > li[aria-selected]": {
		backgroundColor: "var(--paper)",
		color: "var(--foreground)",
	},
	".cm-completionMatchedText": { textDecoration: "none", fontWeight: "700" },
	".cm-completionDetail": { color: "var(--muted-foreground)", fontStyle: "normal", marginLeft: "1rem" },
	".cm-tooltip.cm-completionInfo": {
		padding: "0.5rem 0.75rem",
		maxWidth: "18rem",
		fontFamily: "var(--font-sans)",
		fontSize: "0.8125rem",
	},
	// on a phone there is no room beside the list, and it would cover the suggestions
	"@media (max-width: 640px)": { ".cm-tooltip.cm-completionInfo": { display: "none" } },
});

export type SqlEditor = { setText(text: string): void; focus(at: number): void; destroy(): void };

/** Puts an editor in `parent`. `labelledBy` is the id of the element that names it. */
export function createSqlEditor(
	parent: HTMLElement,
	options: {
		text: string;
		index: TableIndex;
		labelledBy: string;
		onChange: (text: string) => void;
		onRun: () => void;
	},
): SqlEditor {
	const { index } = options;
	const columnSuggestions = (context: CompletionContext) => {
		const word = context.matchBefore(/\w*/);
		if (!word || (word.from === word.to && !context.explicit)) return null;
		// after a dot, the SQL package suggests that table's columns
		if (context.state.sliceDoc(word.from - 1, word.from) === ".") return null;
		return {
			from: word.from,
			options: columnsIn(context.state.doc.toString(), index),
			validFor: /^\w*$/,
		};
	};
	const view = new EditorView({
		parent,
		state: EditorState.create({
			doc: options.text,
			extensions: [
				// before the standard keys, which use Ctrl+Enter for a new line. Tab takes a suggestion
				// when the list is open and otherwise moves on, so the keyboard is never trapped here.
				keymap.of([
					{
						key: "Mod-Enter",
						run: () => {
							options.onRun();
							return true;
						},
					},
					{ key: "Tab", run: acceptCompletion },
				]),
				history(),
				bracketMatching(),
				closeBrackets(),
				autocompletion({ icons: false }),
				sql({ dialect: DuckDB, schema: schemaOf(index) }),
				DuckDB.language.data.of({ autocomplete: columnSuggestions }),
				syntaxHighlighting(colours),
				look,
				EditorView.lineWrapping,
				EditorView.contentAttributes.of({ "aria-labelledby": options.labelledBy }),
				keymap.of([...closeBracketsKeymap, ...completionKeymap, ...historyKeymap, ...defaultKeymap]),
				EditorView.updateListener.of((update) => {
					if (update.docChanged) options.onChange(update.state.doc.toString());
				}),
			],
		}),
	});
	return {
		setText: (text) => {
			if (text !== view.state.doc.toString())
				view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: text } });
		},
		focus: (at) => {
			view.focus();
			view.dispatch({ selection: { anchor: Math.min(at, view.state.doc.length) } });
		},
		destroy: () => view.destroy(),
	};
}
