import { expect, test } from "bun:test";
import { modelName } from "./model-name";

test("a server's nickname is shown as the model's own name", () => {
	expect(modelName("qwen-fast")).toBe("Qwen4-35B-A3B");
	expect(modelName("BAAI/bge-small-en-v1.5")).toBe("BAAI/bge-small-en-v1.5");
});
