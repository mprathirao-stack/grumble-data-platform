// The records keep the name the local server answered to, which is a nickname. Readers should see which
// model it was.
const NAMES: Record<string, string> = {
	"qwen-fast": "Qwen4-35B-A3B",
	"gemma-26b-batch": "Gemma 4 26B",
};

/** The model's own name, for the name a record was saved with. */
export const modelName = (recorded: string) => NAMES[recorded] ?? recorded;
