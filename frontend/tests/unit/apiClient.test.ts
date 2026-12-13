import { describe, expect, it } from "vitest";
import { ApiError } from "../../src/lib/apiClient";

describe("ApiError", () => {
  it("preserves HTTP status and structured error code", () => {
    const err = new ApiError(403, "TENANT_ACCESS_DENIED", "Forbidden");
    expect(err.status).toBe(403);
    expect(err.code).toBe("TENANT_ACCESS_DENIED");
    expect(err.message).toBe("Forbidden");
  });
});
