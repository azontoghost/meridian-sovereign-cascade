import { useEffect, useMemo, useState } from 'react';
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Activity, Download, Globe2, Layers, Network, ShieldAlert } from 'lucide-react';
import WorldCascadeMap, { BisEdge, MapSovereign } from './components/WorldCascadeMap';

interface SovereignEntry extends MapSovereign {
  spillover_r1_z: number;
  spillover_r2_z: number;
  network_spillover_geo_z: number;
  spread_chg_bps: number;
  fiscal_vulnerability: number;
  reserves_months: number;
}

interface LpRow {
  horizon: number;
  regime_pair: 'debt_regime' | 'shock_regime';
  regime: string;
  beta: number;
  se: number;
  ci_lower: number;
  ci_upper: number;
  p_value: number;
  wald_p: number;
  n_obs: number;
}

interface IvRow {
  horizon: number;
  estimator: 'ols' | 'lp_iv' | 'placebo_rf';
  beta: number;
  se: number;
  ci_lower: number;
  ci_upper: number;
  p_value: number;
  first_stage_f: number | null;
  ar_p_value: number | null;
  n_obs: number;
}

interface MultiverseRow {
  spec_id: number;
  drought_metric: string;
  debt_regime: string;
  network_weight: string;
  se_estimator: string;
  sample_scope: string;
  beta: number;
  se: number;
  ci_lower: number;
  ci_upper: number;
  p_value: number;
  n_obs: number;
}

interface NgfsTrajectoryPoint {
  year: number;
  emde_mean_spread_bps: number;
  emde_contagion_bps: number;
  global_mean_spread_bps: number;
}

interface NgfsRegimeData {
  label: string;
  peak_emde_spread_bps: number;
  cumulative_emde_spread_bps_yrs: number;
  mean_emde_contagion_bps: number;
  avoided_peak_bps: number;
  avoided_cumulative_bps: number;
  fiscal_savings_usd_bn: number;
  fiscal_savings_pct_gdp: number;
  trajectory: NgfsTrajectoryPoint[];
}

interface CascadeBundle {
  generatedAt: string;
  provenance?: {
    stage01?: { raw_coverage_pct?: Record<string, number>; spread_source_tiers?: Record<string, number> };
    stage02?: { compound_regime_episodes?: number; corr_drought_iv?: number };
  };
  rCascadeSummary: {
    n_rows: number;
    n_sovereigns: number;
    tail_dependence_chi: number;
    tail_dependence_chi_ci: [number, number];
    gpd: { method: string; threshold_u90: number; xi_shape: number; var_99: number; es_99: number; es_99_ci: [number, number] };
    network_diagnostics: { max_spectral_radius: number; spearman_bis_vs_geo: number };
    bis_top_edges: BisEdge[];
    sovereign_summary: SovereignEntry[];
  };
  stataLocalProjections: LpRow[];
  stataLpIv: IvRow[];
  multiverse32: MultiverseRow[];
  ngfsCounterfactuals: {
    scenarios: Record<string, { label: string; regimes: Record<string, NgfsRegimeData> }>;
  };
}

type TabKey = 'overview' | 'network' | 'lp_iv' | 'multiverse' | 'ngfs';

const CARD_STYLE: React.CSSProperties = {
  background: '#ffffff',
  border: '1px solid #d8d1c5',
  borderRadius: 8,
  padding: 16,
};

export default function App() {
  const [bundle, setBundle] = useState<CascadeBundle | null>(null);
  const [activeTab, setActiveTab] = useState<TabKey>('overview');

  // Overview state
  const [groupFilter, setGroupFilter] = useState<'ALL' | 'EMDE' | 'DM'>('ALL');
  const [mapMetric, setMapMetric] = useState<'network_spillover_z' | 'compound_shock_z' | 'sovereign_spread_bps'>('network_spillover_z');
  const [selectedIso, setSelectedIso] = useState<string | null>('MAR');

  // Network simulator state
  const [shockMagnitude, setShockMagnitude] = useState<number>(1.5);

  // LP & IV state
  const [lpMode, setLpMode] = useState<'debt' | 'shock' | 'iv'>('debt');

  // Multiverse filters
  const [mvFilter, setMvFilter] = useState<Record<string, string>>({
    drought_metric: 'ALL',
    debt_regime: 'ALL',
    network_weight: 'ALL',
    se_estimator: 'ALL',
    sample_scope: 'ALL',
  });

  // NGFS simulator state
  const [ngfsScenario, setNgfsScenario] = useState<string>('delayed_transition');
  const [ngfsPolicy, setNgfsPolicy] = useState<string>('targeted_debt_relief');
  const [showMethodDrawer, setShowMethodDrawer] = useState<boolean>(false);

  useEffect(() => {
    const base = import.meta.env.BASE_URL || './';
    fetch(`${base}data/cascade_bundle.json`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => setBundle(d))
      .catch(() => setBundle(null));
  }, []);

  const filteredSovereigns = useMemo(() => {
    if (!bundle) return [];
    const list = bundle.rCascadeSummary.sovereign_summary;
    return groupFilter === 'ALL' ? list : list.filter((s) => s.income_group === groupFilter);
  }, [bundle, groupFilter]);

  const networkNeighbors = useMemo(() => {
    if (!bundle || !selectedIso) return [];
    const edges = bundle.rCascadeSummary.bis_top_edges.filter(
      (e) => e.iso_from === selectedIso || e.iso_to === selectedIso,
    );
    const sovMap = new Map(bundle.rCascadeSummary.sovereign_summary.map((s) => [s.iso3, s]));
    return edges
      .map((e) => {
        const peerIso = e.iso_from === selectedIso ? e.iso_to : e.iso_from;
        const peer = sovMap.get(peerIso);
        const r1 = e.weight * shockMagnitude * 28.0;
        const r2 = e.weight * e.weight * shockMagnitude * 18.0;
        return {
          iso3: peerIso,
          country: peer?.country || peerIso,
          group: peer?.income_group || 'EMDE',
          weight: e.weight,
          r1_bps: Number(r1.toFixed(2)),
          r2_bps: Number(r2.toFixed(2)),
          total_bps: Number((r1 + r2).toFixed(2)),
        };
      })
      .sort((a, b) => b.total_bps - a.total_bps)
      .slice(0, 12);
  }, [bundle, selectedIso, shockMagnitude]);

  const lpChartData = useMemo(() => {
    if (!bundle) return [];
    if (lpMode === 'iv') {
      const horizons = [0, 1, 2, 3, 4];
      return horizons.map((h) => {
        const iv = bundle.stataLpIv.find((r) => r.horizon === h && r.estimator === 'lp_iv');
        const ols = bundle.stataLpIv.find((r) => r.horizon === h && r.estimator === 'ols');
        return {
          horizon: `h=${h}`,
          primary: iv?.beta ?? 0,
          primaryBand: [iv?.ci_lower ?? 0, iv?.ci_upper ?? 0],
          secondary: ols?.beta ?? 0,
          secondaryBand: [ols?.ci_lower ?? 0, ols?.ci_upper ?? 0],
        };
      });
    }
    const pair = lpMode === 'debt' ? 'debt_regime' : 'shock_regime';
    const rA = lpMode === 'debt' ? 'high_debt' : 'compound';
    const rB = lpMode === 'debt' ? 'low_debt' : 'normal';
    return [0, 1, 2, 3, 4].map((h) => {
      const a = bundle.stataLocalProjections.find((r) => r.horizon === h && r.regime_pair === pair && r.regime === rA);
      const b = bundle.stataLocalProjections.find((r) => r.horizon === h && r.regime_pair === pair && r.regime === rB);
      return {
        horizon: `h=${h}`,
        primary: a?.beta ?? 0,
        primaryBand: [a?.ci_lower ?? 0, a?.ci_upper ?? 0],
        secondary: b?.beta ?? 0,
        secondaryBand: [b?.ci_lower ?? 0, b?.ci_upper ?? 0],
        wald_p: a?.wald_p ?? 1,
      };
    });
  }, [bundle, lpMode]);

  const filteredMultiverse = useMemo(() => {
    if (!bundle) return [];
    return [...bundle.multiverse32]
      .filter((row) =>
        Object.entries(mvFilter).every(([k, v]) => v === 'ALL' || String(row[k as keyof MultiverseRow]) === v),
      )
      .sort((a, b) => a.beta - b.beta);
  }, [bundle, mvFilter]);

  const exportCsv = () => {
    if (!bundle) return;
    const sc = bundle.ngfsCounterfactuals.scenarios[ngfsScenario];
    const reg = sc?.regimes[ngfsPolicy];
    if (!reg) return;
    const lines = [
      'year,emde_mean_spread_bps,emde_contagion_bps,global_mean_spread_bps',
      ...reg.trajectory.map((t) => `${t.year},${t.emde_mean_spread_bps},${t.emde_contagion_bps},${t.global_mean_spread_bps}`),
    ];
    const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `meridian_${ngfsScenario}_${ngfsPolicy}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!bundle) {
    return (
      <div style={{ maxWidth: 1120, margin: '40px auto', padding: 24 }}>
        <div style={CARD_STYLE}>
          Run <code>.\run_pipeline.ps1 -Mode auto</code> to generate the interactive workbench data bundle.
        </div>
      </div>
    );
  }

  const firstStageF = bundle.stataLpIv.find((r) => r.estimator === 'lp_iv')?.first_stage_f ?? 0;
  const scObj = bundle.ngfsCounterfactuals.scenarios[ngfsScenario];
  const unmitReg = scObj?.regimes.unmitigated;
  const selReg = scObj?.regimes[ngfsPolicy];
  const ngfsTrajectory = (unmitReg?.trajectory || []).map((pt, i) => ({
    year: pt.year,
    unmitigated: pt.emde_mean_spread_bps,
    policy: selReg?.trajectory[i]?.emde_mean_spread_bps ?? pt.emde_mean_spread_bps,
    contagion: selReg?.trajectory[i]?.emde_contagion_bps ?? pt.emde_contagion_bps,
  }));

  const tabs: { key: TabKey; label: string; icon: typeof Globe2 }[] = [
    { key: 'overview', label: 'Overview & Cascade Map', icon: Globe2 },
    { key: 'network', label: 'BIS Creditor Network', icon: Network },
    { key: 'lp_iv', label: 'Nonlinear LP & IV', icon: Activity },
    { key: 'multiverse', label: '32-Spec Multiverse', icon: Layers },
    { key: 'ngfs', label: 'NGFS / IMF Simulator', icon: ShieldAlert },
  ];

  return (
    <div style={{ maxWidth: 1220, margin: '0 auto', padding: '20px 24px 48px' }}>
      <header style={{ borderBottom: '2px solid #9f1d35', paddingBottom: 14, marginBottom: 18 }}>
        <div style={{ fontSize: 11, fontWeight: 700, color: '#8c6b2a', letterSpacing: '0.08em' }}>
          MERIDIAN SOVEREIGN CASCADE · INTERACTIVE WORKBENCH v2.0
        </div>
        <h1 style={{ margin: '6px 0 4px', fontSize: 23, lineHeight: 1.25 }}>
          Compound Physical–Transition Climate Shocks &amp; Cascading Sovereign Debt Stress
        </h1>
        <div style={{ fontSize: 13, color: '#4a4640' }}>
          Samuel Asumadu Sarkodie · Independent Researcher ·{' '}
          <a href="mailto:asumadusarkodiesamuel@yahoo.com" style={{ color: '#1d4e89' }}>asumadusarkodiesamuel@yahoo.com</a> ·{' '}
          <a href="https://orcid.org/0000-0001-5035-5983" target="_blank" rel="noreferrer" style={{ color: '#1d4e89' }}>
            ORCID 0000-0001-5035-5983
          </a>
        </div>
      </header>

      <nav style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 18 }}>
        {tabs.map((t) => {
          const Icon = t.icon;
          const active = activeTab === t.key;
          return (
            <button
              key={t.key}
              onClick={() => setActiveTab(t.key)}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 7,
                padding: '8px 14px',
                borderRadius: 6,
                border: active ? '1px solid #9f1d35' : '1px solid #d8d1c5',
                background: active ? '#9f1d35' : '#ffffff',
                color: active ? '#ffffff' : '#1e293b',
                fontWeight: 600,
                fontSize: 13,
                cursor: 'pointer',
              }}
            >
              <Icon size={15} />
              {t.label}
            </button>
          );
        })}
      </nav>

      {activeTab === 'overview' && (
        <div style={{ display: 'grid', gap: 18 }}>
          <section style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(190px,1fr))', gap: 12 }}>
            <div style={CARD_STYLE}>
              <div style={{ fontSize: 12, color: '#5a544c' }}>Panel Coverage (1995–2024)</div>
              <div style={{ fontSize: 21, fontWeight: 700 }}>{bundle.rCascadeSummary.n_sovereigns} Economies · {bundle.rCascadeSummary.n_rows} Obs</div>
            </div>
            <div style={CARD_STYLE}>
              <div style={{ fontSize: 12, color: '#5a544c' }}>Tail Dependence χ(0.85)</div>
              <div style={{ fontSize: 21, fontWeight: 700, color: '#9f1d35' }}>
                {bundle.rCascadeSummary.tail_dependence_chi.toFixed(3)}
              </div>
              <div style={{ fontSize: 11, color: '#64748b' }}>
                95% CI [{bundle.rCascadeSummary.tail_dependence_chi_ci[0].toFixed(3)}, {bundle.rCascadeSummary.tail_dependence_chi_ci[1].toFixed(3)}]
              </div>
            </div>
            <div style={CARD_STYLE}>
              <div style={{ fontSize: 12, color: '#5a544c' }}>GPD 99% Expected Shortfall</div>
              <div style={{ fontSize: 21, fontWeight: 700 }}>{bundle.rCascadeSummary.gpd.es_99.toFixed(3)}</div>
              <div style={{ fontSize: 11, color: '#64748b' }}>VaR 99%: {bundle.rCascadeSummary.gpd.var_99.toFixed(3)}</div>
            </div>
            <div style={CARD_STYLE}>
              <div style={{ fontSize: 12, color: '#5a544c' }}>ENSO/IOD First-Stage F</div>
              <div style={{ fontSize: 21, fontWeight: 700, color: '#0f766e' }}>{Number(firstStageF).toFixed(2)}</div>
              <div style={{ fontSize: 11, color: '#64748b' }}>BIS vs Geo ρ: {bundle.rCascadeSummary.network_diagnostics.spearman_bis_vs_geo.toFixed(2)}</div>
            </div>
          </section>

          <section style={CARD_STYLE}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, marginBottom: 12 }}>
              <h2 style={{ margin: 0, fontSize: 16 }}>Global BIS Creditor-Overlap Contagion Map</h2>
              <div style={{ display: 'flex', gap: 8 }}>
                <select value={groupFilter} onChange={(e) => setGroupFilter(e.target.value as 'ALL' | 'EMDE' | 'DM')} style={{ padding: '5px 8px', borderRadius: 4, border: '1px solid #cbd5e1' }}>
                  <option value="ALL">All Economies (40)</option>
                  <option value="EMDE">EMDEs Only (30)</option>
                  <option value="DM">Advanced Economies (10)</option>
                </select>
                <select value={mapMetric} onChange={(e) => setMapMetric(e.target.value as typeof mapMetric)} style={{ padding: '5px 8px', borderRadius: 4, border: '1px solid #cbd5e1' }}>
                  <option value="network_spillover_z">BIS DebtRank Spillover</option>
                  <option value="compound_shock_z">Compound Shock Z</option>
                  <option value="sovereign_spread_bps">Mean Spread (bps)</option>
                </select>
              </div>
            </div>
            <WorldCascadeMap
              sovereigns={filteredSovereigns}
              edges={bundle.rCascadeSummary.bis_top_edges}
              metric={mapMetric}
              selectedIso={selectedIso}
              onSelectIso={(iso) => setSelectedIso(iso)}
            />
          </section>

          <section style={CARD_STYLE}>
            <h2 style={{ marginTop: 0, fontSize: 16 }}>Top 15 Sovereign Spillover Decomposition</h2>
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid #141414', textAlign: 'left' }}>
                    <th style={{ padding: 6 }}>Country</th>
                    <th style={{ padding: 6 }}>Group</th>
                    <th style={{ padding: 6, textAlign: 'right' }}>Debt / GDP</th>
                    <th style={{ padding: 6, textAlign: 'right' }}>Round-1</th>
                    <th style={{ padding: 6, textAlign: 'right' }}>Round-2</th>
                    <th style={{ padding: 6, textAlign: 'right' }}>DebtRank Total</th>
                    <th style={{ padding: 6, textAlign: 'right' }}>Mean Spread (bps)</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredSovereigns.slice(0, 15).map((s) => (
                    <tr key={s.iso3} style={{ borderBottom: '1px solid #eee' }}>
                      <td style={{ padding: 6, fontWeight: 600 }}>{s.country} ({s.iso3})</td>
                      <td style={{ padding: 6 }}>{s.income_group}</td>
                      <td style={{ padding: 6, textAlign: 'right' }}>{s.debt_gdp_pct.toFixed(1)}%</td>
                      <td style={{ padding: 6, textAlign: 'right' }}>{s.spillover_r1_z.toFixed(4)}</td>
                      <td style={{ padding: 6, textAlign: 'right' }}>{s.spillover_r2_z.toFixed(4)}</td>
                      <td style={{ padding: 6, textAlign: 'right', color: '#9f1d35', fontWeight: 700 }}>{s.network_spillover_z.toFixed(4)}</td>
                      <td style={{ padding: 6, textAlign: 'right' }}>{s.sovereign_spread_bps.toFixed(1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {activeTab === 'network' && (
        <div style={{ display: 'grid', gap: 18 }}>
          <section style={CARD_STYLE}>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 18, alignItems: 'center' }}>
              <div>
                <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>Shock Epicenter Sovereign</label>
                <select value={selectedIso || 'MAR'} onChange={(e) => setSelectedIso(e.target.value)} style={{ padding: '6px 10px', borderRadius: 4, border: '1px solid #cbd5e1' }}>
                  {bundle.rCascadeSummary.sovereign_summary.map((s) => (
                    <option key={s.iso3} value={s.iso3}>{s.country} ({s.iso3})</option>
                  ))}
                </select>
              </div>
              <div style={{ minWidth: 260 }}>
                <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>
                  Compound Shock Intensity: <b>{shockMagnitude.toFixed(1)}σ</b>
                </label>
                <input type="range" min={0.5} max={3.0} step={0.1} value={shockMagnitude} onChange={(e) => setShockMagnitude(Number(e.target.value))} style={{ width: '100%' }} />
              </div>
            </div>
          </section>

          <section style={CARD_STYLE}>
            <h2 style={{ marginTop: 0, fontSize: 16 }}>Top BIS Common-Creditor Spillover Counterparties from {selectedIso}</h2>
            <ResponsiveContainer width="100%" height={320}>
              <BarChart data={networkNeighbors}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="iso3" />
                <YAxis label={{ value: 'Transmitted Spread (bps)', angle: -90, position: 'insideLeft' }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="r1_bps" stackId="a" fill="#1d4e89" name="Round-1 Direct (bps)" />
                <Bar dataKey="r2_bps" stackId="a" fill="#9f1d35" name="Round-2 Feedback (bps)" />
              </BarChart>
            </ResponsiveContainer>
          </section>
        </div>
      )}

      {activeTab === 'lp_iv' && (
        <div style={{ display: 'grid', gap: 18 }}>
          <section style={{ ...CARD_STYLE, display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
            <span style={{ fontSize: 13, fontWeight: 600 }}>Specification View:</span>
            {[
              ['debt', 'High vs. Low Debt (Smooth Transition)'],
              ['shock', 'Compound vs. Single-Hazard Regime'],
              ['iv', 'ENSO/IOD LP-IV (2SLS) vs. OLS'],
            ].map(([k, lbl]) => (
              <button
                key={k}
                onClick={() => setLpMode(k as typeof lpMode)}
                style={{
                  padding: '6px 12px',
                  borderRadius: 5,
                  border: '1px solid #cbd5e1',
                  background: lpMode === k ? '#1d4e89' : '#f8fafc',
                  color: lpMode === k ? '#ffffff' : '#1e293b',
                  cursor: 'pointer',
                  fontSize: 12,
                  fontWeight: 600,
                }}
              >
                {lbl}
              </button>
            ))}
          </section>

          <section style={CARD_STYLE}>
            <h2 style={{ marginTop: 0, fontSize: 16 }}>Cumulative Sovereign Spread Impulse Responses (h = 0–4 Years)</h2>
            <ResponsiveContainer width="100%" height={350}>
              <ComposedChart data={lpChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="horizon" />
                <YAxis label={{ value: 'Cumulative Spread Δ (bps)', angle: -90, position: 'insideLeft' }} />
                <Tooltip />
                <Legend />
                <ReferenceLine y={0} stroke="#64748b" strokeDasharray="4 4" />
                <Area type="monotone" dataKey="primaryBand" fill="#9f1d35" fillOpacity={0.14} stroke="none" name="Primary 95% CI" />
                <Line type="monotone" dataKey="primary" stroke="#9f1d35" strokeWidth={2.5} dot={{ r: 4 }} name={lpMode === 'debt' ? 'High-Debt Regime' : lpMode === 'shock' ? 'Compound Regime' : 'ENSO/IOD LP-IV'} />
                <Line type="monotone" dataKey="secondary" stroke="#1d4e89" strokeWidth={2.0} strokeDasharray="5 3" dot={{ r: 4 }} name={lpMode === 'debt' ? 'Low-Debt Regime' : lpMode === 'shock' ? 'Single-Hazard Regime' : 'Baseline OLS'} />
              </ComposedChart>
            </ResponsiveContainer>
          </section>
        </div>
      )}

      {activeTab === 'multiverse' && (
        <div style={{ display: 'grid', gap: 18 }}>
          <section style={{ ...CARD_STYLE, display: 'flex', flexWrap: 'wrap', gap: 12 }}>
            {[
              ['drought_metric', 'Drought', ['ALL', 'spei12', 'spi12']],
              ['debt_regime', 'Debt Cutoff', ['ALL', 'smooth', 'hard60']],
              ['network_weight', 'Network', ['ALL', 'bis_cbs', 'geo_dist']],
              ['se_estimator', 'SEs', ['ALL', 'driscoll_kraay', 'twoway_cluster']],
              ['sample_scope', 'Sample', ['ALL', 'all_40', 'emde_only']],
            ].map(([field, lbl, opts]) => (
              <div key={String(field)}>
                <label style={{ fontSize: 11, fontWeight: 600, display: 'block', marginBottom: 3 }}>{lbl}</label>
                <select
                  value={mvFilter[String(field)]}
                  onChange={(e) => setMvFilter((prev) => ({ ...prev, [String(field)]: e.target.value }))}
                  style={{ padding: '5px 8px', borderRadius: 4, border: '1px solid #cbd5e1', fontSize: 12 }}
                >
                  {(opts as string[]).map((o) => (
                    <option key={o} value={o}>{o}</option>
                  ))}
                </select>
              </div>
            ))}
          </section>

          <section style={CARD_STYLE}>
            <h2 style={{ marginTop: 0, fontSize: 16 }}>
              Ordered Multiverse Curve ({filteredMultiverse.length} / 32 Specifications)
            </h2>
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={filteredMultiverse}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="spec_id" />
                <YAxis />
                <Tooltip />
                <ReferenceLine y={0} stroke="#475569" />
                <Bar dataKey="beta" fill="#9f1d35" name="2-Yr High-Debt Spread Effect (bps)" />
              </BarChart>
            </ResponsiveContainer>
          </section>
        </div>
      )}

      {activeTab === 'ngfs' && (
        <div style={{ display: 'grid', gap: 18 }}>
          <section style={{ ...CARD_STYLE, display: 'flex', flexWrap: 'wrap', gap: 14, alignItems: 'flex-end', justifyContent: 'space-between' }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 14 }}>
              <div>
                <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>NGFS Phase V Scenario</label>
                <select value={ngfsScenario} onChange={(e) => setNgfsScenario(e.target.value)} style={{ padding: '6px 10px', borderRadius: 4, border: '1px solid #cbd5e1' }}>
                  {Object.entries(bundle.ngfsCounterfactuals.scenarios).map(([k, v]) => (
                    <option key={k} value={k}>{v.label}</option>
                  ))}
                </select>
              </div>
              <div>
                <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>Policy Relief Regime</label>
                <select value={ngfsPolicy} onChange={(e) => setNgfsPolicy(e.target.value)} style={{ padding: '6px 10px', borderRadius: 4, border: '1px solid #cbd5e1' }}>
                  {Object.entries(scObj?.regimes || {}).map(([k, v]) => (
                    <option key={k} value={k}>{v.label}</option>
                  ))}
                </select>
              </div>
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <button onClick={exportCsv} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '7px 12px', borderRadius: 5, border: '1px solid #1d4e89', background: '#1d4e89', color: '#fff', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
                <Download size={14} /> Export Trajectory CSV
              </button>
              <button onClick={() => setShowMethodDrawer((v) => !v)} style={{ padding: '7px 12px', borderRadius: 5, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
                {showMethodDrawer ? 'Hide Methodology' : 'Methodology & Provenance'}
              </button>
            </div>
          </section>

          {selReg && (
            <section style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(190px,1fr))', gap: 12 }}>
              <div style={CARD_STYLE}>
                <div style={{ fontSize: 12, color: '#5a544c' }}>Peak EMDE Spread Shock</div>
                <div style={{ fontSize: 21, fontWeight: 700, color: '#9f1d35' }}>{selReg.peak_emde_spread_bps.toFixed(1)} bps</div>
              </div>
              <div style={CARD_STYLE}>
                <div style={{ fontSize: 12, color: '#5a544c' }}>Avoided Peak vs. Unmitigated</div>
                <div style={{ fontSize: 21, fontWeight: 700, color: '#0f766e' }}>{selReg.avoided_peak_bps.toFixed(1)} bps</div>
              </div>
              <div style={CARD_STYLE}>
                <div style={{ fontSize: 12, color: '#5a544c' }}>Cumulative Debt-Service Savings</div>
                <div style={{ fontSize: 21, fontWeight: 700 }}>${selReg.fiscal_savings_usd_bn.toFixed(1)}B</div>
              </div>
              <div style={CARD_STYLE}>
                <div style={{ fontSize: 12, color: '#5a544c' }}>Savings (% of EMDE GDP)</div>
                <div style={{ fontSize: 21, fontWeight: 700 }}>{selReg.fiscal_savings_pct_gdp.toFixed(2)}%</div>
              </div>
            </section>
          )}

          <section style={CARD_STYLE}>
            <h2 style={{ marginTop: 0, fontSize: 16 }}>EMDE Mean Spread Trajectory (2025–2035)</h2>
            <ResponsiveContainer width="100%" height={330}>
              <LineChart data={ngfsTrajectory}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="year" />
                <YAxis label={{ value: 'Mean EMDE Spread Shock (bps)', angle: -90, position: 'insideLeft' }} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="unmitigated" stroke="#9f1d35" strokeWidth={2.4} name="Unmitigated Baseline" />
                <Line type="monotone" dataKey="policy" stroke="#0f766e" strokeWidth={2.4} name={selReg?.label || 'Policy Regime'} />
                <Line type="monotone" dataKey="contagion" stroke="#1d4e89" strokeDasharray="5 3" strokeWidth={1.8} name="DebtRank Contagion Component" />
              </LineChart>
            </ResponsiveContainer>
          </section>

          {showMethodDrawer && (
            <section style={{ ...CARD_STYLE, background: '#faf8f5', fontSize: 13 }}>
              <strong>Data-Tier &amp; Model Provenance:</strong> Macro buffers combine IMF WEO gross debt (86.9% raw), WDI reserves (99.3%), OWID/WDI hydro shares (100%), and WDI energy imports (98.9%). Sovereign spreads combine 513 market 10-year OECD/ECB bond spreads and 687 Damodaran fundamental-anchored frontier spreads. Contagion weights derive from BIS Consolidated Banking Statistics (WS_CBS_PUB).
            </section>
          )}
        </div>
      )}
    </div>
  );
}
