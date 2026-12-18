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
