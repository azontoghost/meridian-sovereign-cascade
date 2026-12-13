import { useEffect, useState } from 'react';

interface SovereignEntry {
  iso3: string;
  country: string;
  region: string;
  income_group: string;
  compound_shock_z: number;
  network_spillover_z: number;
  spread_chg_bps: number;
}

interface LpPoint {
  horizon: number;
  regime: 'normal' | 'compound';
  beta: number;
  se: number;
  p_value: number;
}

interface CascadeBundle {
  rCascadeSummary: {
    n_sovereigns: number;
    tail_dependence_chi: number;
    gpd: { method: string; es_99: number };
    sovereign_summary: SovereignEntry[];
  };
  stataLocalProjections: LpPoint[];
}

export default function App() {
  const [bundle, setBundle] = useState<CascadeBundle | null>(null);

  useEffect(() => {
    const base = import.meta.env.BASE_URL || './';
    fetch(`${base}data/cascade_bundle.json`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => setBundle(d))
      .catch(() => setBundle(null));
  }, []);

  return (
    <div style={{ maxWidth: 1080, margin: '0 auto', padding: '24px' }}>
      <header style={{ borderBottom: '2px solid #9f1d35', paddingBottom: 14, marginBottom: 20 }}>
        <div style={{ fontSize: 12, fontWeight: 700, color: '#8c6b2a', letterSpacing: '0.08em' }}>
          MERIDIAN SOVEREIGN CASCADE · MODEL #2 COMPANION
        </div>
        <h1 style={{ margin: '6px 0 4px', fontSize: 24 }}>
          Compound Physical–Transition Climate Shocks &amp; Cascading Sovereign Debt Stress
        </h1>
        <div style={{ fontSize: 13, color: '#4a4640' }}>
          Samuel Asumadu Sarkodie · Independent Researcher · ORCID: 0000-0001-5035-5983
        </div>
      </header>

      {!bundle ? (
        <div style={{ padding: 20, background: '#fff', border: '1px solid #d8d1c5', borderRadius: 6 }}>
          Run <code>.\run_pipeline.ps1</code> to populate <code>public/data/cascade_bundle.json</code>.
        </div>
      ) : (
        <div style={{ display: 'grid', gap: 20 }}>
          <section style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(200px,1fr))', gap: 12 }}>
            <div style={{ background: '#fff', padding: 14, border: '1px solid #d8d1c5', borderRadius: 6 }}>
              <div style={{ fontSize: 12, color: '#5a544c' }}>Sovereigns Covered</div>
              <div style={{ fontSize: 22, fontWeight: 700 }}>{bundle.rCascadeSummary.n_sovereigns} Economies</div>
            </div>
            <div style={{ background: '#fff', padding: 14, border: '1px solid #d8d1c5', borderRadius: 6 }}>
              <div style={{ fontSize: 12, color: '#5a544c' }}>Tail Dependence χ(0.85)</div>
              <div style={{ fontSize: 22, fontWeight: 700, color: '#9f1d35' }}>
                {bundle.rCascadeSummary.tail_dependence_chi.toFixed(3)}
              </div>
            </div>
            <div style={{ background: '#fff', padding: 14, border: '1px solid #d8d1c5', borderRadius: 6 }}>
              <div style={{ fontSize: 12, color: '#5a544c' }}>GPD 99% Expected Shortfall</div>
              <div style={{ fontSize: 22, fontWeight: 700 }}>{bundle.rCascadeSummary.gpd.es_99.toFixed(3)}</div>
            </div>
          </section>

          <section style={{ background: '#fff', padding: 16, border: '1px solid #d8d1c5', borderRadius: 6 }}>
            <h2 style={{ marginTop: 0, fontSize: 17 }}>Top 10 Sovereign Balance-Sheet Contagion Exposures</h2>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
              <thead>
                <tr style={{ borderBottom: '1px solid #141414', textAlign: 'left' }}>
                  <th style={{ padding: 6 }}>Country</th>
                  <th style={{ padding: 6 }}>Group</th>
                  <th style={{ padding: 6, textAlign: 'right' }}>Compound Z</th>
                  <th style={{ padding: 6, textAlign: 'right' }}>Network Spillover</th>
                  <th style={{ padding: 6, textAlign: 'right' }}>Mean Spread Δ (bps)</th>
                </tr>
              </thead>
              <tbody>
                {bundle.rCascadeSummary.sovereign_summary.slice(0, 10).map((s) => (
                  <tr key={s.iso3} style={{ borderBottom: '1px solid #eee' }}>
                    <td style={{ padding: 6 }}>{s.country} ({s.iso3})</td>
                    <td style={{ padding: 6 }}>{s.income_group}</td>
                    <td style={{ padding: 6, textAlign: 'right' }}>{s.compound_shock_z.toFixed(3)}</td>
                    <td style={{ padding: 6, textAlign: 'right', color: '#9f1d35', fontWeight: 600 }}>
                      {s.network_spillover_z.toFixed(3)}
                    </td>
                    <td style={{ padding: 6, textAlign: 'right' }}>{s.spread_chg_bps.toFixed(1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>
      )}
    </div>
  );
}
