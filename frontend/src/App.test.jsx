import { afterEach, describe, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import App from "./App.jsx";

const activity = {
  record_id: "TEST-1",
  facility_name: "Solar Rajasthan",
  facility_id: "solar-1",
  reporting_month: "2023-04",
  scope: "Scope 2",
  activity_code: "PURCHASED_GRID_ELECTRICITY",
  activity_quantity: "1000",
  activity_unit: "kWh",
  data_origin: "synthetic",
  qa_status: "test_only",
  emission_factor_key: "TEST-GRID",
};
function report() {
  return {
    run_id: "test-run",
    engine_version: "0.1.0",
    created_at: "2026-11-23T00:00:00Z",
    input_sha256: "input-hash",
    factor_catalog_sha256: "factor-hash",
    reference_preview_enabled: true,
    synthetic_record_count: 2,
    groups: {
      facility_id: [{ key: "solar-1", label: "Solar Rajasthan" }],
      reporting_month: [{ key: "2023-04" }],
    },
    results: [
      {
        activity,
        status: "calculated_reference",
        emissions_kg: "700",
        gas_basis: "CO2 only",
        messages: ["Unapproved reference"],
        factor: null,
        csv_record_number: 2,
      },
      {
        activity: {
          ...activity,
          record_id: "TEST-2",
          activity_code: "GENERATOR_DIESEL",
        },
        status: "factor_missing",
        emissions_kg: null,
        gas_basis: "CO2e",
        messages: ["Missing factor"],
        factor: null,
        csv_record_number: 3,
      },
    ],
  };
}
function setupFetch() {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (url) => ({
    ok: true,
    json: async () =>
      url.endsWith("/factors")
        ? { factors: [], sha256: "factor-hash" }
        : report(),
  }));
}
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("Local analysis workflow", () => {
  it("requires explicit reference opt-in and keeps missing emissions unknown", async () => {
    const fetchMock = setupFetch();
    render(<App />);
    const checkbox = screen.getByRole("checkbox", {
      name: /Enable experimental reference preview/i,
    });
    expect(checkbox).not.toBeChecked();
    fireEvent.click(checkbox);
    fireEvent.click(
      screen.getByRole("button", { name: /Explore the synthetic sample/i }),
    );
    await screen.findByText(/Reference preview was enabled for this run/);
    const sampleCall = fetchMock.mock.calls.find(([url]) =>
      url.endsWith("/sample"),
    );
    expect(sampleCall[1].body.get("allow_reference")).toBe("true");
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.getByText("50.0")).toBeInTheDocument();
    expect(screen.getByText(/Partial inventory/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Calculation status"), {
      target: { value: "factor_missing" },
    });
    expect(screen.queryByText("TEST-1")).not.toBeInTheDocument();
    expect(screen.getByText("TEST-2")).toBeInTheDocument();
  });

  it("sends an actual CSV upload with reference mode disabled by default", async () => {
    const fetchMock = setupFetch();
    render(<App />);
    const file = new File(["record_id\nTEST-1"], "activities.csv", {
      type: "text/csv",
    });
    fireEvent.change(screen.getByLabelText("Operational activity CSV"), {
      target: { files: [file] },
    });
    fireEvent.click(
      screen.getByRole("button", { name: /Validate & calculate/ }),
    );
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([url]) => url.endsWith("/calculate")),
      ).toBe(true),
    );
    const call = fetchMock.mock.calls.find(([url]) =>
      url.endsWith("/calculate"),
    );
    expect(call[1].body.get("file").name).toBe("activities.csv");
    expect(call[1].body.get("allow_reference")).toBe("false");
    await screen.findByText(/Reference preview was enabled for this run/);
  });

  it("shows actionable API errors and rejects unsupported file types", async () => {
    const mock = setupFetch();
    render(<App />);
    const input = screen.getByLabelText("Operational activity CSV");
    fireEvent.change(input, {
      target: { files: [new File(["data"], "wrong.xlsx")] },
    });
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Choose an operational activity CSV",
    );
    mock.mockImplementation(async () => ({
      ok: false,
      status: 422,
      json: async () => ({ detail: "Missing CSV columns: record_id" }),
    }));
    fireEvent.click(
      screen.getByRole("button", { name: /Explore the synthetic sample/i }),
    );
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Missing CSV columns: record_id",
      ),
    );
    expect(
      screen.getByRole("button", { name: /Explore the synthetic sample/i }),
    ).not.toBeDisabled();
  });
});
