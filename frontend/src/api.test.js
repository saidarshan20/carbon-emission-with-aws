import { afterEach, describe, expect, it, vi } from "vitest";
import { webcrypto } from "node:crypto";
const ok = (data) => ({ ok: true, json: async () => data });
afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  vi.resetModules();
});
async function load(mode) {
  vi.stubEnv("VITE_BACKEND_MODE", mode);
  vi.resetModules();
  return import("./api.js");
}

describe("AWS transport and local practice mode", () => {
  it("uploads to object storage, polls the run and downloads the original report", async () => {
    vi.stubGlobal("crypto", webcrypto);
    const file = new File(["activity"], "activity.csv", { type: "text/csv" });
    file.arrayBuffer = async () => new TextEncoder().encode("activity").buffer;
    const mock = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (url, options) => {
        if (url === "/api/runs")
          return ok({
            run: { run_id: "run-1" },
            upload: {
              url: "https://storage.example/upload",
              fields: { key: "upload-key", policy: "policy" },
            },
          });
        if (url === "https://storage.example/upload") return { ok: true };
        if (url === "/api/runs/run-1")
          return ok({ status: "COMPLETED", file_name: "activity.csv" });
        if (url === "/api/runs/run-1/report")
          return ok({ url: "https://storage.example/report" });
        if (url === "https://storage.example/report")
          return ok({
            run_id: "run-1",
            summary: { totals: { reference_co2_kg: "0.123456789" } },
          });
        throw new Error(`Unexpected request ${url}`);
      });
    const api = await load("demo");
    const result = await api.startCloudRun(file, true);
    expect(result.summary.totals.reference_co2_kg).toBe("0.123456789");
    const create = JSON.parse(
      mock.mock.calls.find(([url]) => url === "/api/runs")[1].body,
    );
    expect(create.sha256).toMatch(/^[a-f0-9]{64}$/);
    expect(create.allow_reference).toBe(true);
    const upload = mock.mock.calls.find(
      ([url]) => url === "https://storage.example/upload",
    )[1];
    expect(upload.body.get("file").name).toBe("activity.csv");
    expect(upload.headers).toBeUndefined();
  });

  it("shows server-side validation failure without requesting a report", async () => {
    const mock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(
        ok({ status: "FAILED", error: "CSV organization_id does not match" }),
      );
    const api = await load("demo");
    await expect(api.waitForRun("run-1")).rejects.toThrow("organization_id");
    expect(mock).toHaveBeenCalledTimes(1);
  });

  it("keeps a processing run available for later reopening after a polling timeout", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      ok({ status: "PROCESSING" }),
    );
    const api = await load("demo");
    await expect(
      api.waitForRun("run-1", { maxWaitMs: 1, pollMs: 2 }),
    ).rejects.toThrow("Saved runs");
  });

  it("requires sign-in for AWS mode and sends the token only to the application API", async () => {
    vi.stubEnv("VITE_COGNITO_CLIENT_ID", "public-client");
    const mock = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (url) => {
        if (url.startsWith("https://cognito-idp."))
          return ok({
            AuthenticationResult: { IdToken: "test-id-token", ExpiresIn: 3600 },
          });
        if (url === "/api/runs/run-1/report")
          return ok({ url: "https://storage.example/report" });
        if (url === "https://storage.example/report")
          return ok({ run_id: "run-1" });
        return ok({ status: "ok" });
      });
    const api = await load("aws");
    await expect(api.apiRequest("/api/health")).rejects.toThrow("expired");
    expect(mock).not.toHaveBeenCalled();
    await api.signIn("person@example.test", "password-is-not-logged");
    await api.getCloudReport("run-1");
    const appCall = mock.mock.calls.find(
      ([url]) => url === "/api/runs/run-1/report",
    );
    expect(appCall[1].headers.Authorization).toBe("Bearer test-id-token");
    const objectCall = mock.mock.calls.find(
      ([url]) => url === "https://storage.example/report",
    );
    expect(objectCall[1]).toBeUndefined();
    api.signOut();
    expect(api.signedIn()).toBe(false);
  });

  it("maps a temporary-password challenge to the correct Cognito action", async () => {
    vi.stubEnv("VITE_COGNITO_CLIENT_ID", "public-client");
    const mock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(
        ok({ AuthenticationResult: { IdToken: "new-token", ExpiresIn: 3600 } }),
      );
    const api = await load("aws");
    await api.setFirstPassword("person", "new password", "session-1");
    const sent = JSON.parse(mock.mock.calls[0][1].body);
    expect(sent.ChallengeName).toBe("NEW_PASSWORD_REQUIRED");
    expect(sent.Session).toBe("session-1");
    expect(api.signedIn()).toBe(true);
  });
});
