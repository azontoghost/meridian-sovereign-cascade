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

export default function WorldCascadeMap({ sovereigns, edges, metric, selectedIso, onSelectIso }: Props) {
  const [hovered, setHovered] = useState<MapSovereign | null>(null);

  const width = 820;
  const height = 410;

  const { landPaths, projection, posMap, maxVal } = useMemo(() => {
    const proj = geoEqualEarth().fitExtent(
      [
        [14, 14],
        [width - 14, height - 14],
      ],
      { type: 'Sphere' },
    );
    const pathGen = geoPath(proj);
    const topo = worldAtlas as unknown as {
      objects: { countries: Parameters<typeof topojson.feature>[1] };
    };
    const fc = topojson.feature(worldAtlas as never, topo.objects.countries) as unknown as {
      features: GeoJSON.Feature[];
    };
    const paths = fc.features.map((f, idx) => ({
      id: idx,
      d: pathGen(f) || '',
    }));

    const pMap = new Map<string, [number, number]>();
    let mVal = 1e-6;
    for (const s of sovereigns) {
      const xy = proj([s.lon, s.lat]);
      if (xy) pMap.set(s.iso3, xy);
      if (s[metric] > mVal) mVal = s[metric];
    }
    return { landPaths: paths, projection: proj, posMap: pMap, maxVal: mVal };
  }, [sovereigns, metric]);

  const outlinePath = useMemo(() => {
    const pathGen = geoPath(projection);
    return pathGen({ type: 'Sphere' }) || '';
  }, [projection]);

  return (
    <div style={{ position: 'relative', width: '100%' }}>
      <svg viewBox={`0 0 ${width} ${height}`} style={{ width: '100%', height: 'auto', display: 'block', background: '#fbfaf8', borderRadius: 6, border: '1px solid #e2ddd3' }}>
        <path d={outlinePath} fill="#f4f7fa" stroke="#cbd5e1" strokeWidth={1} />
        {landPaths.map((p) => (
          <path key={p.id} d={p.d} fill="#e8edf2" stroke="#ffffff" strokeWidth={0.5} />
        ))}

        {edges.slice(0, 30).map((ed, idx) => {
          const p1 = posMap.get(ed.iso_from);
          const p2 = posMap.get(ed.iso_to);
          if (!p1 || !p2) return null;
          const isHighlight = selectedIso && (ed.iso_from === selectedIso || ed.iso_to === selectedIso);
          const mx = (p1[0] + p2[0]) / 2;
          const my = (p1[1] + p2[1]) / 2 - 22;
          return (
            <path
              key={idx}
              d={`M ${p1[0]} ${p1[1]} Q ${mx} ${my} ${p2[0]} ${p2[1]}`}
              fill="none"
              stroke={isHighlight ? '#9f1d35' : '#64748b'}
              strokeWidth={isHighlight ? 1.8 : 0.7 + ed.weight * 4}
              strokeOpacity={isHighlight ? 0.85 : 0.25}
            />
          );
        })}

        {sovereigns.map((s) => {
          const xy = posMap.get(s.iso3);
          if (!xy) return null;
          const ratio = Math.max(0.15, s[metric] / maxVal);
          const r = 4.5 + ratio * 9.5;
          const isSel = selectedIso === s.iso3;
          const fill = s.income_group === 'EMDE' ? '#9f1d35' : '#1d4e89';
          return (
            <g
              key={s.iso3}
              style={{ cursor: 'pointer' }}
              onMouseEnter={() => setHovered(s)}
              onMouseLeave={() => setHovered(null)}
              onClick={() => onSelectIso(s.iso3)}
            >
              <circle
                cx={xy[0]}
                cy={xy[1]}
                r={r}
                fill={fill}
                fillOpacity={0.86}
                stroke={isSel ? '#0f172a' : '#ffffff'}
                strokeWidth={isSel ? 2.2 : 1.0}
              />
            </g>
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
            boxShadow: '0 4px 12px rgba(15,23,42,0.08)',
            minWidth: 195,
          }}
        >
          <div style={{ fontWeight: 700, marginBottom: 4 }}>
            {hovered.country} ({hovered.iso3}) · {hovered.income_group}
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
