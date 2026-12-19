// Dark spatial chrome (PRD §10) and the hazard ramp, used ONLY for hazard/status/severity.
export const CHROME = {
  bg: "#0b0f14",
  panel: "#11161d",
  raised: "#151b23",
  hairline: "#232b36",
  text: "#e6edf3",
  muted: "#8b98a5",
  focus: "#5cc8ff",
} as const;

// Ordered blue -> yellow -> orange -> red. Validated with the dataviz skill's
// validate_palette.js (--mode dark --surface #0b0f14), 2026-12-19:
//   CVD separation PASS (worst adjacent ΔE 14.2 deutan), normal-vision floor PASS (17.6),
//   contrast vs surface PASS (all >= 3:1), chroma PASS. Lightness band FAIL on #fbb315 only
//   (it is the skill's own status "warning" step). Mitigation, mandatory everywhere:
//   colour never stands alone — every status/severity carries an icon + text label.
export const STATUS_COLORS = ["#3d7fd0", "#fbb315", "#ec6a32", "#c42060"] as const;
export const SEVERITY_COLORS = STATUS_COLORS;
export const STATUS_ICONS = ["○", "◔", "◑", "●"] as const;

/** Fill opacity by confidence: Low reads as faint, never as "safe". */
export const CONFIDENCE_OPACITY = [0.25, 0.45, 0.65] as const;

// Vulnerability (relative class 1-3): one violet hue, dark -> light, never the hazard ramp.
// validate_palette.js --mode dark --surface #0b0f14 --ordinal, 2026-12-19: ALL CHECKS PASS
// (monotone lightness, adjacent dL >= 0.06, light end 2.20:1 vs surface, hue spread 11 deg).
export const VULN_COLORS = ["#4b3f8f", "#8a6fd6", "#cdb8ff"] as const;
/** Kelurahan with no vulnerability row: neutral, never a class colour. */
export const VULN_NODATA = "#2a313b";

// Gauge siaga (BPBD's scale: 1 is worst) on the same ramp, keyed by siaga number.
// validate_palette.js "#c42060,#ec6a32,#fbb315,#3d7fd0" --mode dark --surface #151b23,
// 2026-12-20: CVD PASS (worst 14.2 deutan), normal-vision PASS (17.6), contrast PASS,
// chroma PASS; lightness band FAIL on #fbb315 only, as above (tooltips name the siaga).
export const SIAGA_COLORS = {
  1: STATUS_COLORS[3],
  2: STATUS_COLORS[2],
  3: STATUS_COLORS[1],
  4: STATUS_COLORS[0],
} as const;
/** Unknown siaga: context grey, dashed, so it never passes for a level. */
export const SIAGA_UNKNOWN = CHROME.muted;
/** Rain bars: a quiet blue; rain is context for the status, not itself a hazard class. */
export const RAIN_COLOR = "#5b8fd6";

/** The watched area (AOI) outline: cyan, outside the hazard ramp, dashed. */
export const AOI_COLOR = "#22d3ee";
