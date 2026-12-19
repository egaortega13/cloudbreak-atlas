import { layers, namedFlavor } from "@protomaps/basemaps";
import type { FeatureCollection } from "geojson";
import * as maplibregl from "maplibre-gl";
import type { ExpressionSpecification, StyleSpecification } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { Protocol } from "pmtiles";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import type { Aoi } from "../aoi";
import { STATIC_BASE } from "../data";
import { t, type Lang } from "../i18n";
import {
  AOI_COLOR,
  CHROME,
  CONFIDENCE_OPACITY,
  SEVERITY_COLORS,
  STATUS_COLORS,
  VULN_COLORS,
  VULN_NODATA,
} from "../theme";
import type { Confidence, Places, StatusCode, VulnData, VulnRow } from "../types";
import { AoiControl } from "./AoiControl";
import { VulnLegend } from "./Legend";

// The bundle loses maplibre's own worker path (it is built at runtime); ship the file and point to it.
maplibregl.setWorkerUrl(workerUrl);

export const ATTRIBUTION =
  "© OpenStreetMap · Protomaps · Sentinel-2 cloudless by EOX · Copernicus GFM · NASA GPM IMERG · BMKG · PetaBencana.id · BPBD DKI Jakarta / Dinas SDA";
const EOX = "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2025_3857/default/g/{z}/{y}/{x}.jpg";
const GLYPHS = "https://protomaps.github.io/basemaps-assets/fonts/{fontstack}/{range}.pbf";
const SPRITE = "https://protomaps.github.io/basemaps-assets/sprites/v4/dark";
export const AOI: [number, number, number, number] = [106.3, -6.9, 107.3, -5.9];

let protocolAdded = false;
export function ensureProtocol() {
  if (protocolAdded) return;
  maplibregl.addProtocol("pmtiles", new Protocol().tile);
  protocolAdded = true;
}

const pmtiles = (name: string) =>
  `pmtiles://${new URL(`${STATIC_BASE}/${name}.pmtiles`, location.href).href}`;

const byIndex = (
  [c0, c1, c2, c3]: readonly [string, string, string, string],
  prop: ExpressionSpecification,
): ExpressionSpecification => ["match", prop, 1, c1, 2, c2, 3, c3, c0];

export function style(): StyleSpecification {
  const flavor = { ...namedFlavor("dark"), background: CHROME.bg, earth: "#10151b" };
  const status: ExpressionSpecification = ["coalesce", ["feature-state", "status"], 0];
  const confidence: ExpressionSpecification = ["coalesce", ["feature-state", "confidence"], 1];
  return {
    version: 8,
    glyphs: GLYPHS,
    sprite: SPRITE,
    sources: {
      protomaps: { type: "vector", url: pmtiles("basemap"), attribution: ATTRIBUTION },
      eox: { type: "raster", tiles: [EOX], tileSize: 256, maxzoom: 15 },
      kelurahan: { type: "vector", url: pmtiles("kelurahan"), promoteId: "code" },
      satellite: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      reports: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      gauges: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      aoi: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
    },
    layers: [
      ...layers("protomaps", flavor, { lang: "id" }).map((l) => ({
        ...l,
        metadata: { group: "basemap" },
      })),
      { id: "eox", type: "raster", source: "eox", layout: { visibility: "none" } },
      {
        id: "kelurahan-fill",
        type: "fill",
        source: "kelurahan",
        "source-layer": "kelurahan",
        paint: {
          "fill-color": byIndex(STATUS_COLORS, status),
          // Low confidence fades; "no indication" stays quiet but never disappears.
          "fill-opacity": [
            "*",
            [
              "match",
              confidence,
              0,
              CONFIDENCE_OPACITY[0],
              2,
              CONFIDENCE_OPACITY[2],
              CONFIDENCE_OPACITY[1],
            ],
            ["case", ["==", status, 0], 0.35, 1],
          ],
        },
      },
      {
        id: "kelurahan-vuln",
        type: "fill",
        source: "kelurahan",
        "source-layer": "kelurahan",
        layout: { visibility: "none" },
        paint: {
          "fill-color": byIndex(
            [VULN_NODATA, ...VULN_COLORS],
            ["coalesce", ["feature-state", "vuln"], 0],
          ),
          "fill-opacity": 0.8,
        },
      },
      {
        id: "kelurahan-line",
        type: "line",
        source: "kelurahan",
        "source-layer": "kelurahan",
        paint: { "line-color": CHROME.hairline, "line-width": 0.5 },
      },
      // A picked kab/kota or kecamatan: everything outside it is dimmed.
      {
        id: "aoi-dim",
        type: "fill",
        source: "kelurahan",
        "source-layer": "kelurahan",
        layout: { visibility: "none" },
        paint: { "fill-color": CHROME.bg, "fill-opacity": 0.6 },
      },
      {
        id: "aoi-line",
        type: "line",
        source: "aoi",
        filter: ["==", ["geometry-type"], "LineString"],
        paint: { "line-color": AOI_COLOR, "line-width": 2, "line-dasharray": [2, 2] },
      },
      {
        id: "aoi-corners",
        type: "symbol",
        source: "aoi",
        filter: ["==", ["geometry-type"], "Point"],
        layout: {
          "text-field": ["get", "label"],
          "text-font": ["Noto Sans Medium"],
          "text-size": 12,
          "text-offset": [0.8, -0.8],
        },
        paint: { "text-color": AOI_COLOR, "text-halo-color": CHROME.bg, "text-halo-width": 1.5 },
      },
      {
        id: "satellite-fill",
        type: "fill",
        source: "satellite",
        paint: { "fill-color": STATUS_COLORS[3], "fill-opacity": 0.55 },
      },
      {
        id: "gauges",
        type: "circle",
        source: "gauges",
        paint: {
          "circle-radius": 7,
          "circle-color": byIndex(SEVERITY_COLORS, ["get", "severity"]),
          "circle-stroke-color": CHROME.text,
          "circle-stroke-width": 2,
        },
      },
      {
        id: "reports",
        type: "circle",
        source: "reports",
        paint: {
          "circle-radius": 5,
          "circle-color": byIndex(SEVERITY_COLORS, ["get", "severity"]),
          "circle-stroke-color": CHROME.bg,
          "circle-stroke-width": 1.5,
        },
      },
    ],
  };
}

export type Mode = "map" | "satellite" | "vulnerability";

const fmt = (x: number, lang: Lang, digits: number) =>
  x.toLocaleString(lang === "id" ? "id-ID" : "en-US", { maximumFractionDigits: digits });

/** Breakdown popover body: relative class, the 4 Perka components, Perka class, poverty proxy. */
function vulnBody(name: string, row: VulnRow | undefined, lang: Lang): HTMLElement {
  const body = document.createElement("div");
  const add = (tag: string, text: string, cls?: string) => {
    const e = document.createElement(tag);
    e.textContent = text;
    if (cls) e.className = cls;
    body.append(e);
    return e;
  };
  add("strong", name);
  if (!row) {
    add("span", t(lang, "vuln.nodata"));
    return body;
  }
  const [rel, perka, score, ...rest] = row;
  const components = rest.slice(0, 4);
  const poverty = rest[4];
  add("span", t(lang, "vuln.relative", { cls: t(lang, `vuln.class.${rel}`) }));
  (["social", "economic", "physical", "environmental"] as const).forEach((key, i) => {
    const v = components[i] ?? null;
    const bar = document.createElement("div");
    bar.className = "vuln-bar";
    bar.dataset.testid = "vuln-bar";
    const label = document.createElement("span");
    label.textContent = t(lang, `vuln.${key}`);
    const track = document.createElement("i");
    const fill = document.createElement("b");
    fill.style.width = `${Math.round((v ?? 0) * 100)}%`;
    fill.style.background = VULN_COLORS[1];
    track.append(fill);
    const value = document.createElement("span");
    value.textContent = v === null ? "—" : fmt(v, lang, 2);
    bar.append(label, track, value);
    body.append(bar);
  });
  add(
    "span",
    t(lang, "vuln.perka", {
      cls: t(lang, `vuln.class.${perka}`),
      score: score === null ? "—" : fmt(score, lang, 2),
    }),
  );
  if (poverty !== null) add("span", t(lang, "vuln.poverty", { pct: fmt(poverty, lang, 1) }));
  return body;
}

interface Props {
  /** Status at the chosen hour; null = no run that hour (hatched "no data", never "safe"). */
  status: Record<string, [StatusCode, Confidence]> | null;
  reports: FeatureCollection;
  gauges: FeatureCollection;
  /** Satellite polygons exist only for the live hour; null elsewhere. */
  satellite: FeatureCollection | null;
  vuln: VulnData | null;
  mode: Mode;
  onMode: (mode: Mode) => void;
  /** False on phones, where the vulnerability legend sits in the bottom sheet instead. */
  overlayLegend: boolean;
  aoi: Aoi;
  onAoi: (aoi: Aoi) => void;
  /** Kelurahan in the AOI, shown on its chip. */
  aoiCount: number;
  places: Places;
  /** The selected feature: where it is, whether to fly there, and its popover body. */
  focus: Focus | null;
  /** A kelurahan was clicked (map and satellite modes). */
  onPick: (code: string, at: [number, number]) => void;
  /** The popover was closed (its button or Esc). */
  onClose: () => void;
  lang: Lang;
}

export interface Focus {
  key: string;
  at: [number, number];
  fly: boolean;
  content: ReactNode;
}

export function MapView(props: Props) {
  const { status, reports, gauges, satellite, vuln, mode, onMode, overlayLegend, lang } = props;
  const { focus } = props;
  const noData = status === null;
  const el = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<maplibregl.Map | null>(null);
  // The click handler is registered once; it reads the latest data through these refs.
  const vulnRef = useRef(vuln);
  const langRef = useRef(lang);
  const popupRef = useRef<maplibregl.Popup | null>(null);
  const pickRef = useRef(props.onPick);
  // While a box is drawn, map clicks place corners instead of opening popovers.
  const drawingRef = useRef(false);
  const closeRef = useRef(props.onClose);
  // One container, moved into each new popup; React renders the body into it.
  const [popBody] = useState(() => document.createElement("div"));
  useEffect(() => {
    pickRef.current = props.onPick;
    closeRef.current = props.onClose;
  });
  useEffect(() => {
    vulnRef.current = vuln;
    langRef.current = lang;
    popupRef.current?.remove();
  }, [vuln, lang]);

  useEffect(() => {
    if (!el.current) return;
    ensureProtocol();
    const m = new maplibregl.Map({
      container: el.current,
      style: style(),
      bounds: AOI,
      // On phones the bottom sheet covers 34vh of the map; keep the AOI above it.
      fitBoundsOptions: matchMedia("(max-width: 767px)").matches
        ? { padding: { top: 96, bottom: innerHeight * 0.34, left: 10, right: 10 } }
        : undefined,
      attributionControl: false,
    });
    m.addControl(
      new maplibregl.AttributionControl({ compact: true, customAttribution: ATTRIBUTION }),
    );
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    m.on("load", () => {
      // Start collapsed, as maplibre does after the first interaction.
      el.current
        ?.querySelector(".maplibregl-compact-show")
        ?.classList.remove("maplibregl-compact-show");
      setMap(m);
    });
    m.on("click", "kelurahan-fill", (e) => {
      const f = e.features?.[0];
      if (f && !drawingRef.current) pickRef.current(String(f.id), [e.lngLat.lng, e.lngLat.lat]);
    });
    m.on("click", "kelurahan-vuln", (e) => {
      const f = e.features?.[0];
      if (!f || drawingRef.current) return;
      const code = String(f.id);
      const name = String((f.properties as { name?: string }).name ?? code);
      popupRef.current?.remove();
      popupRef.current = new maplibregl.Popup({
        className: "map-popover vuln-popover",
        closeButton: true,
      })
        .setLngLat(e.lngLat)
        .setDOMContent(vulnBody(name, vulnRef.current?.kelurahan[code], langRef.current))
        .addTo(m);
    });
    return () => m.remove();
  }, []);

  // Hourly status and yearly vulnerability join the static tiles on the client via
  // feature-state (tiles never rebuilt). One effect: removeFeatureState clears both.
  useEffect(() => {
    if (!map) return;
    const at = (id: string) => ({ source: "kelurahan", sourceLayer: "kelurahan", id });
    map.removeFeatureState({ source: "kelurahan", sourceLayer: "kelurahan" });
    for (const [code, [s, confidence]] of Object.entries(status ?? {})) {
      map.setFeatureState(at(code), { status: s, confidence });
    }
    for (const [code, [relative]] of Object.entries(vuln?.kelurahan ?? {})) {
      map.setFeatureState(at(code), { vuln: relative });
    }
  }, [map, status, vuln]);

  useEffect(() => {
    if (!map) return;
    const empty: FeatureCollection = { type: "FeatureCollection", features: [] };
    const set = (name: string, fc: FeatureCollection) =>
      (map.getSource(name) as maplibregl.GeoJSONSource).setData(fc);
    set("reports", reports);
    set("gauges", gauges);
    set("satellite", satellite ?? empty);
  }, [map, reports, gauges, satellite]);

  useEffect(() => {
    if (!map) return;
    for (const layer of map.getStyle().layers) {
      const group = (layer.metadata as { group?: string } | undefined)?.group;
      if (group === "basemap" && !["background"].includes(layer.type)) {
        map.setLayoutProperty(layer.id, "visibility", mode === "satellite" ? "none" : "visible");
      }
    }
    map.setLayoutProperty("eox", "visibility", mode === "satellite" ? "visible" : "none");
    const vulnMode = mode === "vulnerability";
    // A breakdown left open would sit on top of the hazard layer; it is also in one language.
    popupRef.current?.remove();
    map.setLayoutProperty("kelurahan-vuln", "visibility", vulnMode ? "visible" : "none");
    // No run that hour: no status fill at all, so nothing reads as "no indication".
    const hidden = vulnMode || noData;
    map.setLayoutProperty("kelurahan-fill", "visibility", hidden ? "none" : "visible");
  }, [map, mode, noData]);

  const { aoi } = props;
  useEffect(() => {
    if (!map) return;
    const features: GeoJSON.Feature[] = [];
    if (aoi.kind === "box") {
      features.push({
        type: "Feature",
        geometry: { type: "LineString", coordinates: aoi.ring },
        properties: {},
      });
      aoi.ring.slice(0, 4).forEach((c, i) =>
        features.push({
          type: "Feature",
          geometry: { type: "Point", coordinates: c },
          properties: { label: "ABCD"[i] },
        }),
      );
    }
    (map.getSource("aoi") as maplibregl.GeoJSONSource).setData({
      type: "FeatureCollection",
      features,
    });
    const picked = aoi.kind === "kabkota" || aoi.kind === "kecamatan";
    map.setLayoutProperty("aoi-dim", "visibility", picked ? "visible" : "none");
    if (aoi.kind === "kabkota") {
      map.setFilter("aoi-dim", ["!=", ["get", "kabkota"], aoi.name]);
    } else if (aoi.kind === "kecamatan") {
      map.setFilter("aoi-dim", [
        "!",
        ["all", ["==", ["get", "kabkota"], aoi.kabkota], ["==", ["get", "kecamatan"], aoi.name]],
      ]);
    }
  }, [map, aoi]);

  const key = focus?.key ?? null;
  const [lng, lat] = focus?.at ?? [0, 0];
  const fly = focus?.fly ?? false;
  useEffect(() => {
    if (!map || key === null) return;
    const at: [number, number] = [lng, lat];
    if (fly) map.flyTo({ center: at, zoom: Math.max(map.getZoom(), 13), essential: true });
    // Two concentric rings mark the selected feature on the map.
    const ring = document.createElement("div");
    ring.className = "focus-ring";
    ring.dataset.testid = "ring-marker";
    const marker = new maplibregl.Marker({ element: ring }).setLngLat(at).addTo(map);
    const popup = new maplibregl.Popup({
      className: "map-popover",
      offset: 18,
      closeButton: true,
      closeOnClick: false,
      maxWidth: "300px",
    })
      .setLngLat(at)
      .setDOMContent(popBody)
      .addTo(map);
    const close = () => closeRef.current();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
    };
    popup.on("close", close);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      popup.off("close", close);
      popup.remove();
      marker.remove();
    };
  }, [map, key, lng, lat, fly, popBody]);

  return (
    <div className="map-wrap">
      <div ref={el} className="map" data-testid="map" />
      {status === null && mode !== "vulnerability" && (
        <div className="map-nodata" data-testid="map-nodata" role="status">
          <span>{t(lang, "scrub.missing")}</span>
        </div>
      )}
      <div className="map-toggle" role="group">
        {(["map", "satellite", "vulnerability"] as const).map((m) => (
          <button key={m} type="button" aria-pressed={mode === m} onClick={() => onMode(m)}>
            {t(lang, `map.${m}`)}
          </button>
        ))}
      </div>
      {mode === "vulnerability" && overlayLegend && <VulnLegend vuln={vuln} lang={lang} />}
      {focus && createPortal(focus.content, popBody)}
      {map && (
        <AoiControl
          map={map}
          places={props.places}
          aoi={aoi}
          onAoi={props.onAoi}
          onDrawing={(d) => {
            drawingRef.current = d;
          }}
          lang={lang}
        >
          {aoi.kind !== "all" && (
            <span className="aoi-chip" data-testid="aoi-label">
              <i aria-hidden="true" />
              {aoi.kind === "box" ? t(lang, "aoi.box") : aoi.name}
              <span className="muted">· {t(lang, "aoi.count", { n: props.aoiCount })}</span>
            </span>
          )}
        </AoiControl>
      )}
    </div>
  );
}
