import * as maplibregl from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import { t, type Lang } from "../i18n";
import type { Confidence, StatusCode } from "../types";
import { AOI, ATTRIBUTION, ensureProtocol, style } from "./MapView";

type Status = Record<string, [StatusCode, Confidence]> | null;

interface Side {
  label: string;
  status: Status;
}

/** Two status maps, one over the other; B shows right of the handle. Moving either moves both. */
export function SwipeMap({ a, b, lang }: { a: Side; b: Side; lang: Lang }) {
  const elA = useRef<HTMLDivElement>(null);
  const elB = useRef<HTMLDivElement>(null);
  const [maps, setMaps] = useState<[maplibregl.Map, maplibregl.Map] | null>(null);
  const [x, setX] = useState(50);

  useEffect(() => {
    if (!elA.current || !elB.current) return;
    ensureProtocol();
    const make = (container: HTMLDivElement, attribution: boolean) => {
      const m = new maplibregl.Map({
        container,
        style: style(),
        bounds: AOI,
        attributionControl: false,
        dragRotate: false,
        pitchWithRotate: false,
      });
      if (attribution) {
        m.addControl(
          new maplibregl.AttributionControl({ compact: true, customAttribution: ATTRIBUTION }),
        );
      }
      return m;
    };
    const ma = make(elA.current, false);
    const mb = make(elB.current, true);
    // Mirror the camera without echoing it back.
    let syncing = false;
    const follow = (from: maplibregl.Map, to: maplibregl.Map) => () => {
      if (syncing) return;
      syncing = true;
      to.jumpTo({ center: from.getCenter(), zoom: from.getZoom() });
      syncing = false;
    };
    ma.on("move", follow(ma, mb));
    mb.on("move", follow(mb, ma));
    let loaded = 0;
    const ready = () => {
      // Start the attribution collapsed, as maplibre does after the first interaction.
      elB.current
        ?.querySelector(".maplibregl-compact-show")
        ?.classList.remove("maplibregl-compact-show");
      loaded += 1;
      if (loaded === 2) setMaps([ma, mb]);
    };
    ma.on("load", ready);
    mb.on("load", ready);
    return () => {
      ma.remove();
      mb.remove();
    };
  }, []);

  useEffect(() => {
    if (!maps) return;
    [a.status, b.status].forEach((status, i) => {
      const m = maps[i];
      if (!m) return;
      m.removeFeatureState({ source: "kelurahan", sourceLayer: "kelurahan" });
      for (const [id, [s, confidence]] of Object.entries(status ?? {})) {
        m.setFeatureState(
          { source: "kelurahan", sourceLayer: "kelurahan", id },
          {
            status: s,
            confidence,
          },
        );
      }
      m.setLayoutProperty("kelurahan-fill", "visibility", status === null ? "none" : "visible");
    });
  }, [maps, a.status, b.status]);

  const onKey = (e: React.KeyboardEvent) => {
    const step: Record<string, number> = { ArrowLeft: -5, ArrowRight: 5, Home: -100, End: 100 };
    const d = step[e.key];
    if (d === undefined) return;
    e.preventDefault();
    setX((v) => Math.min(100, Math.max(0, v + d)));
  };
  const drag = (e: React.PointerEvent<HTMLDivElement>) => {
    const box = e.currentTarget.parentElement?.getBoundingClientRect();
    if (!box) return;
    setX(Math.min(100, Math.max(0, Math.round(((e.clientX - box.left) / box.width) * 100))));
  };

  const nodata = (side: Side, clip: string) =>
    side.status === null && (
      <div className="map-nodata" style={{ clipPath: clip }}>
        <span>{t(lang, "scrub.missing")}</span>
      </div>
    );

  return (
    <div className="swipe">
      <div ref={elA} className="swipe-map" data-testid="swipe-a" />
      <div
        ref={elB}
        className="swipe-map"
        data-testid="swipe-b"
        style={{ clipPath: `inset(0 0 0 ${x}%)` }}
      />
      {nodata(a, `inset(0 ${100 - x}% 0 0)`)}
      {nodata(b, `inset(0 0 0 ${x}%)`)}
      <span className="swipe-label left">A · {a.label}</span>
      <span className="swipe-label right">B · {b.label}</span>
      <div
        className="swipe-handle"
        role="slider"
        tabIndex={0}
        aria-label={t(lang, "compare.handle")}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={x}
        style={{ left: `${x}%` }}
        onKeyDown={onKey}
        onPointerDown={(e) => e.currentTarget.setPointerCapture(e.pointerId)}
        onPointerMove={(e) => {
          if (e.currentTarget.hasPointerCapture(e.pointerId)) drag(e);
        }}
      />
    </div>
  );
}
