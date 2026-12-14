import { describe, expect, test } from "bun:test";
import { shortName, tidyName } from "./names";

describe("tidyName", () => {
	test("leaves names already in mixed case alone", () => {
		expect(tidyName("PNC Bank N.A.")).toBe("PNC Bank N.A.");
	});
	test("title-cases names in capitals, keeping short words lower and initials upper", () => {
		expect(tidyName("BANK OF AMERICA, NATIONAL ASSOCIATION")).toBe("Bank of America, National Association");
		expect(tidyName("CITIBANK, N.A.")).toBe("Citibank, N.A.");
		expect(tidyName("U.S. BANCORP")).toBe("U.S. Bancorp");
		expect(tidyName("M&T BANK CORPORATION")).toBe("M&T Bank Corporation");
		expect(tidyName("JPMORGAN CHASE & CO.")).toBe("JPMorgan Chase & Co.");
		expect(tidyName("TD BANK US HOLDING COMPANY")).toBe("TD Bank US Holding Company");
	});
	test("moves a trailing ', THE' to the front", () => {
		expect(tidyName("CHARLES SCHWAB CORPORATION, THE")).toBe("The Charles Schwab Corporation");
		expect(tidyName("Northern Trust Company, The")).toBe("The Northern Trust Company");
	});
});

describe("shortName", () => {
	test("drops legal endings", () => {
		expect(shortName("BANK OF AMERICA, NATIONAL ASSOCIATION")).toBe("Bank of America");
		expect(shortName("JPMORGAN CHASE & CO.")).toBe("JPMorgan Chase");
		expect(shortName("SANTANDER HOLDINGS USA, INC.")).toBe("Santander Holdings USA");
		expect(shortName("CAPITAL ONE FINANCIAL CORPORATION")).toBe("Capital One");
		expect(shortName("PNC Bank N.A.")).toBe("PNC Bank");
		expect(shortName("KEYCORP")).toBe("Keycorp");
	});
});
