import type * as maplibregl from "maplibre-gl";
import { useEffect, useMemo, useRef, useState } from "react";
import { TerraDraw, TerraDrawRectangleMode } from "terra-draw";
import { TerraDrawMapLibreGLAdapter } from "terra-draw-maplibre-gl-adapter";
import type { Aoi, Ring } from "../aoi";
import { t, type Lang } from "../i18n";
import { AOI_COLOR } from "../theme";
import type { Places } from "../types";

interface Props {
  map: maplibregl.Map;
  places: Places;
  aoi: Aoi;
  onAoi: (aoi: Aoi) => void;
  /** True while a box is being drawn, so map clicks don't open popovers. */
  onDrawing: (drawing: boolean) => void;
  lang: Lang;
  /** The area's chip, first in the row. */
  children?: React.ReactNode;
}

/** Watched area: draw a box, or pick a kab/kota then a kecamatan; reset to all of Jabodetabek. */
export function AoiControl({ map, places, aoi, onAoi, onDrawing, lang, children }: Props) {
  const draw = useRef<TerraDraw | null>(null);
  const [drawing, setDrawing] = useState(false);
  const onAoiRef = useRef(onAoi);
  const onDrawingRef = useRef(onDrawing);
  useEffect(() => {
    onAoiRef.current = onAoi;
    onDrawingRef.current = onDrawing;
  });

  useEffect(() => {
    const d = new TerraDraw({
      adapter: new TerraDrawMapLibreGLAdapter({ map }),
      modes: [
        new TerraDrawRectangleMode({
          drawInteraction: "click-move-or-drag",
          styles: {
            fillColor: AOI_COLOR,
            fillOpacity: 0.08,
            outlineColor: AOI_COLOR,
            outlineWidth: 2,
          },
        }),
      ],
    });
    d.start();
    const stopDrawing = () => {
      d.clear();
      d.setMode("static");
      setDrawing(false);
      // After the map's own click for the last corner, so it doesn't open a popover.
      setTimeout(() => onDrawingRef.current(false), 0);
    };
    d.on("finish", (id, context) => {
      if (context.action !== "draw") return;
      const geometry = d.getSnapshotFeature(id)?.geometry;
      stopDrawing();
      if (geometry?.type === "Polygon" && geometry.coordinates[0]) {
        onAoiRef.current({ kind: "box", ring: geometry.coordinates[0] as Ring });
      }
    });
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && d.getMode() === "rectangle") stopDrawing();
    };
    window.addEventListener("keydown", onKey);
    draw.current = d;
    return () => {
      window.removeEventListener("keydown", onKey);
      // On unmount MapView may already have removed the map (its cleanup runs first); the
      // draw layers went with it, and stop() would throw on the missing sources.
      try {
        d.stop();
      } catch {
        /* nothing left to clean up */
      }
      draw.current = null;
    };
  }, [map]);

  const startDrawing = () => {
    draw.current?.clear();
    draw.current?.setMode("rectangle");
    setDrawing(true);
    onDrawing(true);
  };

  return (
    <div className="aoi-control" role="group" aria-label={t(lang, "aoi.title")}>
      {children}
      <button type="button" aria-pressed={drawing} onClick={startDrawing}>
        <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
          <rect
            x="2.5"
            y="3.5"
            width="11"
            height="9"
            fill="none"
            stroke="currentColor"
            strokeDasharray="2 2"
          />
        </svg>
        {t(lang, "aoi.draw")}
      </button>
      <AoiPicker places={places} aoi={aoi} onAoi={onAoi} lang={lang} />
    </div>
  );
}

/** Pick a kab/kota then a kecamatan, or reset to all of Jabodetabek. Needs no map, so the
 * phone sheet shows it too. */
export function AoiPicker({
  places,
  aoi,
  onAoi,
  lang,
}: {
  places: Places;
  aoi: Aoi;
  onAoi: (aoi: Aoi) => void;
  lang: Lang;
}) {
  const kabkota = useMemo(
    () => [...new Set(Object.values(places.kelurahan).map((p) => p[2]))].sort(),
    [places],
  );
  const pickedKab = aoi.kind === "kabkota" ? aoi.name : aoi.kind === "kecamatan" ? aoi.kabkota : "";
  const kecamatan = useMemo(
    () =>
      [
        ...new Set(
          Object.values(places.kelurahan)
            .filter((p) => p[2] === pickedKab)
            .map((p) => p[1]),
        ),
      ].sort(),
    [places, pickedKab],
  );

  return (
    <>
      <select
        aria-label={t(lang, "aoi.kabkota")}
        value={pickedKab}
        onChange={(e) =>
          onAoi(e.target.value ? { kind: "kabkota", name: e.target.value } : { kind: "all" })
        }
      >
        <option value="">{t(lang, "aoi.kabkota.all")}</option>
        {kabkota.map((k) => (
          <option key={k} value={k}>
            {k}
          </option>
        ))}
      </select>
      {pickedKab && (
        <select
          aria-label={t(lang, "aoi.kecamatan")}
          value={aoi.kind === "kecamatan" ? aoi.name : ""}
          onChange={(e) =>
            onAoi(
              e.target.value
                ? { kind: "kecamatan", kabkota: pickedKab, name: e.target.value }
                : { kind: "kabkota", name: pickedKab },
            )
          }
        >
          <option value="">{t(lang, "aoi.kecamatan.all")}</option>
          {kecamatan.map((k) => (
            <option key={k} value={k}>
              {k}
            </option>
          ))}
        </select>
      )}
      {aoi.kind !== "all" && (
        <button type="button" onClick={() => onAoi({ kind: "all" })}>
          {t(lang, "aoi.reset")}
        </button>
      )}
    </>
  );
}
