import Aurora from "./bits/Aurora";
import { useTheme } from "../store/theme";

// Colours for the animated background behind hero panels: soft forest and sand on the light theme,
// a deep emerald glow on the dark one. "dark" forces the glow, for panels that are always dark.
const STOPS = {
  light: ["#a9d3b9", "#f0dcae", "#c7e3d3"],
  dark: ["#0b4a30", "#3ddc97", "#12566e"],
};

export default function HeroAurora({ tone }: { tone?: "dark" }) {
  const theme = useTheme((s) => s.theme);
  const look = tone ?? theme;
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 -z-10">
      <Aurora colorStops={STOPS[look]} lightMode={look === "light"} amplitude={1.1} blend={0.55} speed={0.5} opacity={look === "light" ? 0.75 : 0.95} />
    </div>
  );
}
