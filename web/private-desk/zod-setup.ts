import { z } from "zod";

// Loaded before any schema: zod would otherwise test whether it may build code from text, which the
// page's security policy blocks.
z.config({ jitless: true });
