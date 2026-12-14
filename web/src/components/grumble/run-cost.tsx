import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartCard, NumbersTable, Tip } from "#/components/grumble/chart-bits";
import { fmt } from "#/lib/format";
import { duration, type Run, runDisk, runSeconds } from "#/lib/status-data";

// What each run costs: minutes by part of the run, and disk use (#52). The API pull and the dbt
// build take nearly all the time, so they get their own colours; every other step is "other".
const PARTS = [
	{ key: "api", name: "API pull", color: "var(--chart-1)" },
	{ key: "build", name: "dbt build", color: "var(--chart-3)" },
	{ key: "other", name: "Other steps", color: "var(--chart-5)" },
] as const;

function minutes(run: Run, step: string) {
	return (run.steps.find((s) => s.step === step)?.seconds ?? 0) / 60;
}

export function RunCost({ runs }: { runs: Run[] }) {
	const rows = [...runs].reverse().map((run) => {
		const api = minutes(run, "api");
		const build = minutes(run, "build");
		return {
			run,
			day: run.started_at.slice(0, 10),
			label: `${fmt.shortDay(run.started_at.slice(0, 10))} ${run.started_at.slice(11, 16)}`,
			api,
			build,
			other: Math.max(0, runSeconds(run) / 60 - api - build),
			disk: runDisk(run),
		};
	});

	return (
		<ChartCard
			title="Time and disk per run"
			subtitle="Minutes each run took, by part of the run, oldest first. The table also lists what each run read from and wrote to disk, and the data folder's size afterwards (recorded from Dec 15, 2026)."
			table={
				<NumbersTable
					head={[
						"Run (UTC)",
						"Total",
						"API pull",
						"dbt build",
						"Read from disk",
						"Written to disk",
						"Data folder",
					]}
					rows={rows.map((r) => [
						r.label,
						duration(runSeconds(r.run)),
						duration(r.api * 60),
						duration(r.build * 60),
						r.disk ? fmt.bytes(r.disk.read) : "not recorded",
						r.disk ? fmt.bytes(r.disk.written) : "not recorded",
						r.run.data_bytes === null ? "not recorded" : fmt.bytes(r.run.data_bytes),
					])}
				/>
			}
		>
			<div className="h-64">
				<ResponsiveContainer width="100%" height="100%">
					<BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
						<CartesianGrid vertical={false} stroke="var(--border)" />
						<XAxis
							dataKey="label"
							tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
							tickLine={false}
							axisLine={{ stroke: "var(--border)" }}
							minTickGap={24}
						/>
						<YAxis
							tickFormatter={(m: number) => `${Math.round(m)} min`}
							tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
							tickLine={false}
							axisLine={false}
							width={52}
						/>
						<Tooltip
							cursor={{ fill: "var(--muted)" }}
							content={({ active, payload }) => {
								const r = payload?.[0]?.payload as (typeof rows)[number] | undefined;
								if (!active || !r) return null;
								return (
									<Tip
										label={`${r.label} UTC · ${duration(runSeconds(r.run))}`}
										rows={[
											...PARTS.map((p) => ({ name: p.name, value: duration(r[p.key] * 60), color: p.color })),
											...(r.run.data_bytes === null
												? []
												: [{ name: "Data folder", value: fmt.bytes(r.run.data_bytes) }]),
										]}
									/>
								);
							}}
						/>
						<Legend wrapperStyle={{ fontSize: 12 }} />
						{PARTS.map((p, i) => (
							<Bar
								key={p.key}
								dataKey={p.key}
								name={p.name}
								stackId="time"
								fill={p.color}
								radius={i === PARTS.length - 1 ? [4, 4, 0, 0] : 0}
								maxBarSize={28}
							/>
						))}
					</BarChart>
				</ResponsiveContainer>
			</div>
		</ChartCard>
	);
}
