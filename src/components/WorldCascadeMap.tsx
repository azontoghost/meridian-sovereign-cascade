import { useMemo, useState } from 'react';
import { geoEqualEarth, geoPath } from 'd3-geo';
import * as topojson from 'topojson-client';
import worldAtlas from 'world-atlas/countries-110m.json';

export interface MapSovereign {
  iso3: string;
  country: string;
  region: string;
  income_group: string;
  lat: number;
  lon: number;
  compound_shock_z: number;
  network_spillover_z: number;
  sovereign_spread_bps: number;
  debt_gdp_pct: number;
}

export interface BisEdge {
  iso_to: string;
  iso_from: string;
  weight: number;
}

interface Props {
  sovereigns: MapSovereign[];
  edges: BisEdge[];
  metric: 'network_spillover_z' | 'compound_shock_z' | 'sovereign_spread_bps';
  selectedIso: string | null;
  onSelectIso: (iso3: string) => void;
}

// ISO 3166-1 numeric codes matching world-atlas/countries-110m.json
const ISO3_TO_NUM: Record<string, string> = {
  ARG: '032', AUS: '036', BRA: '076', CAN: '124', CHL: '152', CHN: '156',
  COL: '170', CRI: '188', DEU: '276', ECU: '218', EGY: '818', ESP: '724',
  ETH: '231', GHA: '288', GRC: '300', HUN: '348', IDN: '360', IND: '356',
  ITA: '380', KEN: '404', KOR: '410', MAR: '504', MEX: '484', MYS: '458',
  NGA: '566', NOR: '578', NZL: '554', PAK: '586', PER: '604', PHL: '608',
  POL: '616', PRT: '620', PRY: '600', ROU: '642', THA: '764', TUR: '792',
  URY: '858', VNM: '704', ZAF: '710', ZMB: '894',
};

function interpolateColor(t: number): string {
  const clamped = Math.max(0, Math.min(1, t));
  // Soft warm cream -> amber -> deep crimson
  const r = Math.round(245 - clamped * (245 - 159));
  const g = Math.round(215 - clamped * (215 - 29));
  const b = Math.round(190 - clamped * (190 - 53));
  return `rgb(${r}, ${g}, ${b})`;
}

export default function WorldCascadeMap({ sovereigns, edges, metric, selectedIso, onSelectIso }: Props) {
  const [hovered, setHovered] = useState<MapSovereign | null>(null);
  const width = 840;
  const height = 420;

  const { landPaths, projection, posMap, maxVal, numToSov } = useMemo(() => {
    const proj = geoEqualEarth().fitExtent(
      [[14, 14], [width - 14, height - 14]],
      { type: 'Sphere' },
    );
    const pathGen = geoPath(proj);
    const topo = worldAtlas as unknown as {
      objects: { countries: Parameters<typeof topojson.feature>[1] };
    };
    const fc = topojson.feature(worldAtlas as never, topo.objects.countries) as unknown as {
      features: (GeoJSON.Feature & { id?: string | number })[];
    };

    const sovByNum = new Map<string, MapSovereign>();
    let mVal = 1e-6;
    const pMap = new Map<string, [number, number]>();
    for (const s of sovereigns) {
      const xy = proj([s.lon, s.lat]);
      if (xy) pMap.set(s.iso3, xy);
      if (s[metric] > mVal) mVal = s[metric];
      const numId = ISO3_TO_NUM[s.iso3];
      if (numId) sovByNum.set(numId, s);
    }

    const paths = fc.features.map((f, idx) => {
      const fid = String(f.id ?? '').padStart(3, '0');
      const sov = sovByNum.get(fid) || null;
      return { id: idx, d: pathGen(f) || '', sov };
    });

    return { landPaths: paths, projection: proj, posMap: pMap, maxVal: mVal, numToSov: sovByNum };
  }, [sovereigns, metric]);

  const outlinePath = useMemo(() => geoPath(projection)({ type: 'Sphere' }) || '', [projection]);
  void numToSov;

  return (
    <div style={{ position: 'relative', width: '100%' }}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        style={{ width: '100%', height: 'auto', display: 'block', background: '#fbfaf8', borderRadius: 6, border: '1px solid #e2ddd3' }}
      >
        <path d={outlinePath} fill="#f4f7fa" stroke="#cbd5e1" strokeWidth={1} />
        {landPaths.map((p) => {
          const isSel = p.sov && selectedIso === p.sov.iso3;
          const fill = p.sov ? interpolateColor(p.sov[metric] / maxVal) : '#e9edf2';
          return (
            <path
              key={p.id}
              d={p.d}
              fill={fill}
              stroke={isSel ? '#0f172a' : '#ffffff'}
              strokeWidth={isSel ? 1.5 : 0.5}
              style={{ cursor: p.sov ? 'pointer' : 'default', transition: 'fill 160ms ease' }}
              onMouseEnter={() => p.sov && setHovered(p.sov)}
              onMouseLeave={() => setHovered(null)}
              onClick={() => p.sov && onSelectIso(p.sov.iso3)}
            />
          );
        })}

        {edges.slice(0, 32).map((ed, idx) => {
          const p1 = posMap.get(ed.iso_from);
          const p2 = posMap.get(ed.iso_to);
          if (!p1 || !p2) return null;
          const isHighlight = selectedIso && (ed.iso_from === selectedIso || ed.iso_to === selectedIso);
          const mx = (p1[0] + p2[0]) / 2;
          const my = (p1[1] + p2[1]) / 2 - 24;
          return (
            <path
              key={idx}
              d={`M ${p1[0]} ${p1[1]} Q ${mx} ${my} ${p2[0]} ${p2[1]}`}
              fill="none"
              className={isHighlight ? 'arc-animated' : undefined}
              stroke={isHighlight ? '#9f1d35' : '#475569'}
              strokeWidth={isHighlight ? 2.0 : 0.6 + ed.weight * 3.5}
              strokeOpacity={isHighlight ? 0.9 : 0.22}
            />
          );
        })}

        {sovereigns.map((s) => {
          const xy = posMap.get(s.iso3);
          if (!xy) return null;
          const isSel = selectedIso === s.iso3;
          return (
            <circle
              key={s.iso3}
              cx={xy[0]}
              cy={xy[1]}
              r={isSel ? 5.5 : 3.2}
              fill={s.income_group === 'EMDE' ? '#9f1d35' : '#1d4e89'}
              stroke="#ffffff"
              strokeWidth={1.1}
              style={{ cursor: 'pointer' }}
              onMouseEnter={() => setHovered(s)}
              onMouseLeave={() => setHovered(null)}
              onClick={() => onSelectIso(s.iso3)}
            />
          );
        })}
      </svg>

      {hovered && (
        <div
          style={{
            position: 'absolute',
            top: 12,
            right: 12,
            background: '#ffffff',
            border: '1px solid #cbd5e1',
            borderRadius: 6,
            padding: '10px 12px',
            fontSize: 12,
            boxShadow: '0 4px 14px rgba(15,23,42,0.10)',
            minWidth: 205,
            pointerEvents: 'none',
          }}
        >
          <div style={{ fontWeight: 700, marginBottom: 4 }}>
            {hovered.country} ({hovered.iso3}) · {hovered.income_group === 'DM' ? 'AE' : 'EMDE'}
          </div>
          <div>DebtRank Spillover: <b>{hovered.network_spillover_z.toFixed(4)}</b></div>
          <div>Compound Shock Z: <b>{hovered.compound_shock_z.toFixed(3)}</b></div>
          <div>Mean Spread: <b>{hovered.sovereign_spread_bps.toFixed(1)} bps</b></div>
          <div>Debt / GDP: <b>{hovered.debt_gdp_pct.toFixed(1)}%</b></div>
        </div>
      )}
    </div>
  );
}
