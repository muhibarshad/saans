import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderWithIntl } from "@/test/render";

import { AqiCard } from "./aqi-card";

const current = {
  city: "lahore",
  pm25: 182.4,
  aqi: 245,
  category: "Very Unhealthy",
  observed_at: "2026-12-13T09:00:00Z",
  source: "OpenAQ",
  n_sensors: 12,
};
const NOW = new Date("2026-12-13T09:25:00Z").getTime();

describe("AqiCard", () => {
  it("shows the AQI, category, freshness and advice", () => {
    renderWithIntl(<AqiCard current={current} cityName="Lahore" advice="Stay indoors." now={NOW} />);
    expect(screen.getByLabelText("AQI 245")).toHaveTextContent("245");
    expect(screen.getByText("Very Unhealthy")).toBeInTheDocument();
    expect(screen.getByText(/Updated 25 min ago/)).toBeInTheDocument();
    expect(screen.getByText("Stay indoors.")).toBeInTheDocument();
  });

  it("uses the category colour as background", () => {
    renderWithIntl(<AqiCard current={current} cityName="Lahore" now={NOW} />);
    const card = screen.getByTestId("aqi-card");
    expect(card).toHaveAttribute("data-category", "Very Unhealthy");
    expect(card).toHaveStyle({ backgroundColor: "#7b2f84", color: "#ffffff" });
  });

  it("renders Urdu labels inside an RTL container", () => {
    renderWithIntl(<AqiCard current={current} cityName="لاہور" now={NOW} />, "ur");
    expect(screen.getByText("انتہائی مضرِ صحت")).toBeInTheDocument();
    expect(screen.getByTestId("aqi-card").closest("[dir]")).toHaveAttribute("dir", "rtl");
  });
});
