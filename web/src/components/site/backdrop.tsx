import { cn } from "#/lib/utils";

type BackdropProps = {
	/** rings: concentric circles with a soft bloom · grid: a dot grid fading at the edges · mesh: blurred blobs ·
	 * postmark: Grumble's own: a round postmark and the wavy cancellation lines a post office stamps on mail */
	variant?: "rings" | "grid" | "mesh" | "postmark";
	className?: string;
};

/**
 * Decoration drawn in code, behind a hero or panel. Put it inside a `relative isolate` parent.
 * It takes the brand colour (text-brand) at low opacity, so it suits light and dark mode.
 */
export function Backdrop({ variant = "rings", className }: BackdropProps) {
	return (
		<div
			aria-hidden="true"
			className={cn("pointer-events-none absolute inset-0 -z-10 overflow-hidden text-brand", className)}
		>
			{variant === "rings" && (
				<>
					<div className="absolute top-1/4 right-[-10%] size-[28rem] rounded-full bg-brand/15 blur-3xl" />
					<svg
						aria-hidden="true"
						className="absolute top-1/2 right-[-20%] size-[56rem] -translate-y-1/2 opacity-20"
						viewBox="0 0 800 800"
						fill="none"
					>
						<defs>
							<linearGradient id="backdrop-rings" x1="0" y1="0" x2="1" y2="1">
								<stop offset="0" stopColor="currentColor" stopOpacity="0.2" />
								<stop offset="1" stopColor="currentColor" stopOpacity="1" />
							</linearGradient>
						</defs>
						{[110, 180, 250, 320, 390].map((r) => (
							<circle key={r} cx="400" cy="400" r={r} stroke="url(#backdrop-rings)" strokeWidth="1.5" />
						))}
					</svg>
				</>
			)}
			{variant === "postmark" && (
				<>
					<div className="absolute top-1/3 right-[-6%] size-[26rem] rounded-full bg-brand/12 blur-3xl" />
					<svg
						aria-hidden="true"
						className="absolute top-1/2 right-[-14%] h-[34rem] w-[60rem] -translate-y-1/2 opacity-25"
						viewBox="0 0 960 540"
						fill="none"
						stroke="currentColor"
						strokeLinecap="round"
					>
						<circle cx="300" cy="270" r="150" strokeWidth="2" />
						<circle cx="300" cy="270" r="128" strokeWidth="1" />
						{[0, 1, 2, 3, 4, 5].map((i) => (
							<path
								key={i}
								className="draw"
								style={{ "--delay": `${i * 120}ms` }}
								vectorEffect="non-scaling-stroke"
								strokeWidth="1.75"
								d={`M 470 ${180 + i * 36} q 30 -18 60 0 t 60 0 t 60 0 t 60 0 t 60 0 t 60 0 t 60 0`}
							/>
						))}
					</svg>
				</>
			)}
			{variant === "grid" && (
				<div
					className="absolute inset-0 opacity-25"
					style={{
						backgroundImage: "radial-gradient(currentColor 1px, transparent 1px)",
						backgroundSize: "22px 22px",
						maskImage: "radial-gradient(ellipse 70% 60% at 50% 40%, black, transparent)",
					}}
				/>
			)}
			{variant === "mesh" && (
				<>
					<div className="absolute -top-24 left-[10%] size-80 rounded-full bg-brand/20 blur-3xl" />
					<div className="absolute top-10 right-[15%] size-72 rounded-full bg-chart-2/15 blur-3xl" />
					<div className="absolute bottom-0 left-[35%] size-96 rounded-full bg-chart-1/15 blur-3xl" />
				</>
			)}
		</div>
	);
}
