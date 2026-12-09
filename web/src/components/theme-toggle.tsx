import { Monitor, Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "#/components/ui/button";
import { applyTheme, isTheme, nextTheme, type Theme } from "#/lib/theme";

const ICONS = { light: Sun, dark: Moon, system: Monitor } as const;

export function ThemeToggle() {
	const [theme, setTheme] = useState<Theme>("system");

	useEffect(() => {
		const saved = localStorage.getItem("theme");
		if (isTheme(saved)) setTheme(saved);
		// React is running: buttons and forms work now. End-to-end tests wait for `html.hydrated`.
		document.documentElement.classList.add("hydrated");
	}, []);

	function cycle() {
		const next = nextTheme(theme);
		setTheme(next);
		localStorage.setItem("theme", next);
		applyTheme(next);
	}

	const Icon = ICONS[theme];
	return (
		<Button
			variant="ghost"
			size="icon"
			onClick={cycle}
			title={`Theme: ${theme}`}
			aria-label={`Theme: ${theme}. Click to change.`}
		>
			<Icon className="size-4" />
		</Button>
	);
}
