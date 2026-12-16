import { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import type { SqlEditor } from "#/lib/sql-editor";
import type { TableIndex } from "#/lib/table-data";
import { cn } from "#/lib/utils";

const frame =
	"mt-2 w-full overflow-hidden rounded-2xl border bg-card font-mono text-sm leading-relaxed shadow-sm";

/** Where the query is written: a plain text box at once, and the editor with colours and suggestions
 * when it has loaded. If it can't load, the text box stays and everything still works. */
export function SqlBox({
	value,
	onChange,
	onRun,
	index,
}: {
	value: string;
	onChange: (sql: string) => void;
	onRun: () => void;
	index: TableIndex;
}) {
	const [ready, setReady] = useState(false);
	const place = useRef<HTMLDivElement>(null);
	const plain = useRef<HTMLTextAreaElement>(null);
	const editor = useRef<SqlEditor | null>(null);
	// the editor is made once, so it reads the newest values from here
	const latest = useRef({ value, onChange, onRun });
	latest.current = { value, onChange, onRun };

	useEffect(() => {
		let live = true;
		import("#/lib/sql-editor")
			.then(({ createSqlEditor }) => {
				if (!live || !place.current) return;
				const made = createSqlEditor(place.current, {
					text: latest.current.value,
					index,
					labelledBy: "sql-label",
					onChange: (text) => latest.current.onChange(text),
					onRun: () => latest.current.onRun(),
				});
				editor.current = made;
				// someone may already be typing in the text box: carry on at the same place
				const typingAt = document.activeElement === plain.current ? plain.current?.selectionStart : null;
				flushSync(() => setReady(true)); // in one step, so there are never two boxes
				if (typeof typingAt === "number") requestAnimationFrame(() => made.focus(typingAt));
			})
			.catch((error: unknown) => console.warn("the SQL editor didn't load; using a plain text box", error));
		return () => {
			live = false;
			editor.current?.destroy();
			editor.current = null;
			setReady(false);
		};
	}, [index]);
	useEffect(() => editor.current?.setText(value), [value]); // an example was chosen

	return (
		<>
			<span id="sql-label" className="font-medium text-[13px] text-muted-foreground">
				SQL
			</span>
			{!ready && (
				<textarea
					ref={plain}
					aria-labelledby="sql-label"
					value={value}
					onChange={(e) => onChange(e.target.value)}
					onKeyDown={(e) => {
						if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
							e.preventDefault();
							onRun();
						}
					}}
					spellCheck={false}
					className={cn(
						frame,
						"block min-h-[17rem] p-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand",
					)}
				/>
			)}
			<div
				ref={place}
				className={cn(frame, "focus-within:ring-2 focus-within:ring-brand", !ready && "hidden")}
			/>
		</>
	);
}
