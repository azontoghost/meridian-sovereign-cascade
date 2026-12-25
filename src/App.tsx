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
import { Activity, Check, Copy, Download, Globe2, Layers, Network, Share2, ShieldAlert, Sparkles } from 'lucide-react';
import WorldCascadeMap, { BisEdge, MapSovereign } from './components/WorldCascadeMap';
import ScorecardModal, { ScorecardData } from './components/ScorecardModal';

interface SovereignEntry extends MapSovereign {
  spillover_r1_z: number;
  spillover_r2_z: number;
  network_spillover_geo_z: number;
  spread_chg_bps: number;
  fiscal_vulnerability: number;
  reserves_months: number;
  hydro_share?: number;
  fossil_import_share?: number;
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
  estimator: 'ols' | 'lp_iv' | 'lp_iv_high_debt' | 'lp_iv_low_debt' | 'placebo_rf';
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
  emde_mean_debt_pct?: number;
  global_mean_spread_bps: number;
}

interface CreditorLossItem {
  creditor_iso2: string;
  creditor_name: string;
  claims_usd_bn: number;
  mtm_loss_usd_bn: number;
}

interface NgfsRegimeData {
  label: string;
  peak_emde_spread_bps: number;
  cumulative_emde_spread_bps_yrs: number;
  mean_emde_contagion_bps: number;
  terminal_emde_debt_pct?: number;
  avoided_debt_pp?: number;
  avoided_peak_bps: number;
  avoided_cumulative_bps: number;
  fiscal_savings_usd_bn: number;
  fiscal_savings_pct_gdp: number;
  top_creditor_losses?: CreditorLossItem[];
  trajectory: NgfsTrajectoryPoint[];
}

interface CascadeBundle {
  generatedAt: string;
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
    doom_loop_enabled?: boolean;
    country_ngfs_2032?: Record<string, Record<string, number>>;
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

const BIBTEX_CITATION = `@software{sarkodie2026meridian,
  author = {Sarkodie, Samuel Asumadu},
  title = {Meridian Sovereign Cascade: Compound Physical-Transition Climate Shocks and Sovereign Debt Stress},
  year = {2026},
  version = {2.0.0},
  publisher = {Zenodo},
  doi = {10.5281/zenodo.25467419},
  url = {https://doi.org/10.5281/zenodo.25467419}
}`;

export default function App() {
  const params = useMemo(() => new URLSearchParams(window.location.search), []);
  const isEmbed = params.get('embed') === '1';

  const [bundle, setBundle] = useState<CascadeBundle | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<TabKey>((params.get('tab') as TabKey) || 'overview');
  const [groupFilter, setGroupFilter] = useState<'ALL' | 'EMDE' | 'DM'>('ALL');
  const [mapMetric, setMapMetric] = useState<'network_spillover_z' | 'compound_shock_z' | 'sovereign_spread_bps'>('network_spillover_z');
  const [selectedIso, setSelectedIso] = useState<string>(params.get('iso') || 'MAR');
  const [compareIso, setCompareIso] = useState<string>(params.get('compare') || 'BRA');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [shockMagnitude, setShockMagnitude] = useState<number>(1.5);
  const [lpMode, setLpMode] = useState<'debt' | 'shock' | 'iv' | 'iv_state'>('debt');
  const [mvFilter, setMvFilter] = useState<Record<string, string>>({
    drought_metric: 'ALL',
    debt_regime: 'ALL',
    network_weight: 'ALL',
    se_estimator: 'ALL',
    sample_scope: 'ALL',
  });
  const [ngfsScenario, setNgfsScenario] = useState<string>(params.get('scenario') || 'delayed_transition');
  const [reserveSlider, setReserveSlider] = useState<number>(Number(params.get('reserves') ?? 2.0));
  const [crdcSlider, setCrdcSlider] = useState<number>(Number(params.get('crdc') ?? 100));
  const [haircutSlider, setHaircutSlider] = useState<number>(Number(params.get('haircut') ?? 20));
  const [showMethodDrawer, setShowMethodDrawer] = useState<boolean>(false);
  const [copiedBib, setCopiedBib] = useState<boolean>(false);
  const [scorecardTarget, setScorecardTarget] = useState<ScorecardData | null>(null);

  useEffect(() => {
    const base = import.meta.env.BASE_URL || './';
    fetch(`${base}data/cascade_bundle.json`)
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status} loading data bundle`);
        const raw = await r.text();
        const sanitized = raw.replace(/:\s*-?(?:NaN|Infinity)\b/g, ': null');
        return JSON.parse(sanitized) as CascadeBundle;
      })
      .then((d) => {
        setBundle(d);
        setLoadError(null);
      })
      .catch((err: unknown) => {
        setBundle(null);
        setLoadError(err instanceof Error ? err.message : 'Unable to parse workbench data bundle.');
      });
  }, []);

  // Sync interactive state to URL query parameters for shareable deep links
  useEffect(() => {
    const next = new URLSearchParams(window.location.search);
    next.set('tab', activeTab);
    next.set('iso', selectedIso);
    next.set('compare', compareIso);
    next.set('scenario', ngfsScenario);
    next.set('reserves', String(reserveSlider));
    next.set('crdc', String(crdcSlider));
    next.set('haircut', String(haircutSlider));
    window.history.replaceState(null, '', `${window.location.pathname}?${next.toString()}`);
  }, [activeTab, selectedIso, compareIso, ngfsScenario, reserveSlider, crdcSlider, haircutSlider]);

  const applyPreset = (preset: 'doom_loop' | 'morocco_brazil' | 'relief') => {
    if (preset === 'doom_loop') {
      setActiveTab('ngfs');
      setNgfsScenario('delayed_transition');
      setReserveSlider(0);
      setCrdcSlider(0);
      setHaircutSlider(0);
    } else if (preset === 'morocco_brazil') {
      setActiveTab('overview');
      setSelectedIso('MAR');
      setCompareIso('BRA');
      setMapMetric('network_spillover_z');
    } else {
      setActiveTab('ngfs');
      setNgfsScenario('delayed_transition');
      setReserveSlider(2.0);
      setCrdcSlider(100);
      setHaircutSlider(20);
    }
  };

  const copyBibtex = () => {
    navigator.clipboard?.writeText(BIBTEX_CITATION);
    setCopiedBib(true);
    setTimeout(() => setCopiedBib(false), 1800);
  };

  const filteredSovereigns = useMemo(() => {
    if (!bundle) return [];
    const q = searchQuery.trim().toLowerCase();
    return bundle.rCascadeSummary.sovereign_summary.filter((s) => {
      if (groupFilter !== 'ALL' && s.income_group !== groupFilter) return false;
      if (q && !s.country.toLowerCase().includes(q) && !s.iso3.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [bundle, groupFilter, searchQuery]);

  const sovMap = useMemo(() => {
    if (!bundle) return new Map<string, SovereignEntry>();
    return new Map(bundle.rCascadeSummary.sovereign_summary.map((s) => [s.iso3, s]));
  }, [bundle]);

  const networkNeighbors = useMemo(() => {
    if (!bundle || !selectedIso) return [];
    const edges = bundle.rCascadeSummary.bis_top_edges.filter(
      (e) => e.iso_from === selectedIso || e.iso_to === selectedIso,
    );
    return edges
      .map((e) => {
        const peerIso = e.iso_from === selectedIso ? e.iso_to : e.iso_from;
        const peer = sovMap.get(peerIso);
        const r1 = e.weight * shockMagnitude * 28.0;
        const r2 = e.weight * e.weight * shockMagnitude * 18.0;
        return {
          iso3: peerIso,
          country: peer?.country || peerIso,
          weight: e.weight,
          r1_bps: Number(r1.toFixed(2)),
          r2_bps: Number(r2.toFixed(2)),
          total_bps: Number((r1 + r2).toFixed(2)),
        };
      })
      .sort((a, b) => b.total_bps - a.total_bps)
      .slice(0, 12);
  }, [bundle, selectedIso, shockMagnitude, sovMap]);

  const lpChartData = useMemo(() => {
    if (!bundle) return [];
    if (lpMode === 'iv' || lpMode === 'iv_state') {
      const estA = lpMode === 'iv' ? 'lp_iv' : 'lp_iv_high_debt';
      const estB = lpMode === 'iv' ? 'ols' : 'lp_iv_low_debt';
      return [0, 1, 2, 3, 4].map((h) => {
        const a = bundle.stataLpIv.find((r) => r.horizon === h && r.estimator === estA);
        const b = bundle.stataLpIv.find((r) => r.horizon === h && r.estimator === estB);
        return {
          horizon: `h=${h}`,
          primary: a?.beta ?? 0,
          primaryBand: [a?.ci_lower ?? 0, a?.ci_upper ?? 0],
          secondary: b?.beta ?? 0,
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

  // Continuous browser-side policy interpolation over calibrated NGFS counterfactuals
  const customSim = useMemo(() => {
    if (!bundle) return null;
    const scObj = bundle.ngfsCounterfactuals.scenarios[ngfsScenario];
    if (!scObj) return null;
    const unmit = scObj.regimes.unmitigated;
    const rst = scObj.regimes.imf_rst_buffer;
    const crdc = scObj.regimes.crdc_standstill;
    const rel = scObj.regimes.targeted_debt_relief;
    if (!unmit || !rst || !crdc || !rel) return null;

    // Fractional policy intensity (0..1)
    const wRst = Math.min(1.5, reserveSlider / 2.0);
    const wCrdc = crdcSlider / 100.0;
    const wHair = Math.min(1.5, haircutSlider / 20.0);

    const rstGain = (unmit.peak_emde_spread_bps - rst.peak_emde_spread_bps) * wRst;
    const crdcGain = (unmit.peak_emde_spread_bps - crdc.peak_emde_spread_bps) * wCrdc;
    const hairGain = (crdc.peak_emde_spread_bps - rel.peak_emde_spread_bps) * wHair;

    // Dampened additive combination capped at 72% peak reduction
    const totalAvoidedPeak = Math.min(
      unmit.peak_emde_spread_bps * 0.72,
      rstGain * 0.45 + crdcGain * 0.68 + hairGain * 0.85,
    );
    const scaleFactor = Math.max(0.28, 1.0 - totalAvoidedPeak / Math.max(1, unmit.peak_emde_spread_bps));

    const trajectory = unmit.trajectory.map((pt) => ({
      year: pt.year,
      unmitigated: pt.emde_mean_spread_bps,
      simulated: Number((pt.emde_mean_spread_bps * scaleFactor).toFixed(2)),
      contagion: Number((pt.emde_contagion_bps * scaleFactor).toFixed(2)),
    }));

    const simPeak = Number((unmit.peak_emde_spread_bps * scaleFactor).toFixed(1));
    const maxSavings = rel.fiscal_savings_usd_bn || 1;
    const maxAvoided = rel.avoided_peak_bps || 1;
    const simSavingsB = Number(((totalAvoidedPeak / maxAvoided) * maxSavings).toFixed(1));
    const simSavingsPct = Number(((totalAvoidedPeak / maxAvoided) * rel.fiscal_savings_pct_gdp).toFixed(2));
    const simAvoidedDebt = Number(((totalAvoidedPeak / maxAvoided) * (rel.avoided_debt_pp || 0)).toFixed(2));

    const creditorLosses = (unmit.top_creditor_losses || []).slice(0, 8).map((c) => ({
      creditor: c.creditor_iso2,
      name: c.creditor_name,
      unmitigated: c.mtm_loss_usd_bn,
      mitigated: Number((c.mtm_loss_usd_bn * scaleFactor).toFixed(2)),
    }));

    return {
      label: scObj.label,
      simPeak,
      avoidedPeak: Number(totalAvoidedPeak.toFixed(1)),
      simSavingsB,
      simSavingsPct,
      simAvoidedDebt,
      trajectory,
      creditorLosses,
    };
  }, [bundle, ngfsScenario, reserveSlider, crdcSlider, haircutSlider]);

  const openScorecard = (iso: string) => {
    if (!bundle) return;
    const list = bundle.rCascadeSummary.sovereign_summary;
    const rankIdx = list.findIndex((s) => s.iso3 === iso);
    const sov = list[rankIdx];
    if (!sov) return;
    const ng2032 = bundle.ngfsCounterfactuals.country_ngfs_2032?.[iso];
    setScorecardTarget({
      iso3: sov.iso3,
      country: sov.country,
      incomeGroup: sov.income_group,
      rank: rankIdx + 1,
      debtGdp: sov.debt_gdp_pct,
      reservesMonths: sov.reserves_months,
      debtRank: sov.network_spillover_z,
      compoundZ: sov.compound_shock_z,
      peak2032Unmit: ng2032?.unmitigated ?? 95.0,
      peak2032Relief: ng2032?.targeted_debt_relief ?? 40.0,
    });
  };

  const exportCsv = () => {
    if (!customSim) return;
    const lines = [
      'year,unmitigated_bps,simulated_bps,contagion_bps',
      ...customSim.trajectory.map((t) => `${t.year},${t.unmitigated},${t.simulated},${t.contagion}`),
    ];
    const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `meridian_${ngfsScenario}_res${reserveSlider}_crdc${crdcSlider}_hc${haircutSlider}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!bundle) {
    return (
      <div style={{ maxWidth: 1120, margin: '40px auto', padding: 24 }}>
        <div style={CARD_STYLE}>
          {loadError ? (
            <span>Failed to load workbench data bundle: <code>{loadError}</code></span>
          ) : (
            <span>Loading Sovereign Contagion Workbench data bundle... (for local development, run <code>.\run_pipeline.ps1 -Mode auto</code>).</span>
          )}
        </div>
      </div>
    );
  }

  const firstStageF = bundle.stataLpIv.find((r) => r.estimator === 'lp_iv')?.first_stage_f ?? 0;
  const sovA = sovMap.get(selectedIso);
  const sovB = sovMap.get(compareIso);

  const tabs: { key: TabKey; label: string; icon: typeof Globe2 }[] = [
    { key: 'overview', label: 'Overview & Choropleth', icon: Globe2 },
    { key: 'network', label: 'BIS Creditor Network', icon: Network },
    { key: 'lp_iv', label: 'Nonlinear LP & IV', icon: Activity },
    { key: 'multiverse', label: '32-Spec Multiverse', icon: Layers },
    { key: 'ngfs', label: 'NGFS / IMF Simulator', icon: ShieldAlert },
  ];

  return (
    <div style={{ maxWidth: 1240, margin: '0 auto', padding: isEmbed ? '12px' : '20px 24px 48px' }}>
      {!isEmbed && (
        <header style={{ borderBottom: '2px solid #9f1d35', paddingBottom: 14, marginBottom: 14, display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12, alignItems: 'flex-end' }}>
          <div>
            <div style={{ fontSize: 11, fontWeight: 700, color: '#8c6b2a', letterSpacing: '0.08em' }}>
              MERIDIAN SOVEREIGN CASCADE · INTERACTIVE WORKBENCH v2.1
            </div>
            <h1 style={{ margin: '6px 0 4px', fontSize: 23, lineHeight: 1.25 }}>
              Compound Physical–Transition Climate Shocks &amp; Cascading Sovereign Debt Stress
            </h1>
            <div style={{ fontSize: 13, color: '#4a4640' }}>
              Samuel Asumadu Sarkodie · El99Link Research and Technologies LTD, Kumasi, Ghana ·{' '}
              <a href="mailto:asumadusarkodiesamuel@yahoo.com" style={{ color: '#1d4e89' }}>asumadusarkodiesamuel@yahoo.com</a> ·{' '}
              <a href="https://orcid.org/0000-0001-5035-5983" target="_blank" rel="noreferrer" style={{ color: '#1d4e89' }}>
                ORCID 0000-0001-5035-5983
              </a>
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button onClick={copyBibtex} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '7px 12px', borderRadius: 6, border: '1px solid #d8d1c5', background: '#fff', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
              {copiedBib ? <Check size={14} color="#0f766e" /> : <Copy size={14} />}
              {copiedBib ? 'BibTeX Copied' : 'Copy Citation'}
            </button>
            <button onClick={() => openScorecard(selectedIso)} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '7px 12px', borderRadius: 6, border: '1px solid #9f1d35', background: '#9f1d35', color: '#fff', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
              <Share2 size={14} /> Country Scorecard ({selectedIso})
            </button>
          </div>
        </header>
      )}

      {!isEmbed && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center', marginBottom: 14, padding: '8px 12px', background: '#ffffff', border: '1px solid #e2ddd3', borderRadius: 8 }}>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, fontWeight: 700, color: '#8c6b2a' }}>
            <Sparkles size={14} /> Guided Policy Stories:
          </span>
          <button onClick={() => applyPreset('doom_loop')} style={{ padding: '4px 10px', borderRadius: 99, border: '1px solid #cbd5e1', background: '#f8fafc', fontSize: 12, cursor: 'pointer' }}>
            2032 Delayed Transition Doom-Loop
          </button>
          <button onClick={() => applyPreset('morocco_brazil')} style={{ padding: '4px 10px', borderRadius: 99, border: '1px solid #cbd5e1', background: '#f8fafc', fontSize: 12, cursor: 'pointer' }}>
            Morocco–Brazil Common-Creditor Cascade
          </button>
          <button onClick={() => applyPreset('relief')} style={{ padding: '4px 10px', borderRadius: 99, border: '1px solid #cbd5e1', background: '#f8fafc', fontSize: 12, cursor: 'pointer' }}>
            How CRDC + 20% Relief Halves Stress
          </button>
        </div>
      )}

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
              <div style={{ fontSize: 20, fontWeight: 700 }}>{bundle.rCascadeSummary.n_sovereigns} Economies · {bundle.rCascadeSummary.n_rows} Obs</div>
            </div>
            <div style={CARD_STYLE}>
              <div style={{ fontSize: 12, color: '#5a544c' }}>Tail Dependence χ(0.85)</div>
              <div style={{ fontSize: 20, fontWeight: 700, color: '#9f1d35' }}>{bundle.rCascadeSummary.tail_dependence_chi.toFixed(3)}</div>
              <div style={{ fontSize: 11, color: '#64748b' }}>
                95% CI [{bundle.rCascadeSummary.tail_dependence_chi_ci[0].toFixed(3)}, {bundle.rCascadeSummary.tail_dependence_chi_ci[1].toFixed(3)}]
              </div>
            </div>
            <div style={CARD_STYLE}>
              <div style={{ fontSize: 12, color: '#5a544c' }}>GPD 99% Expected Shortfall</div>
              <div style={{ fontSize: 20, fontWeight: 700 }}>{bundle.rCascadeSummary.gpd.es_99.toFixed(3)}</div>
              <div style={{ fontSize: 11, color: '#64748b' }}>VaR 99%: {bundle.rCascadeSummary.gpd.var_99.toFixed(3)}</div>
            </div>
            <div style={CARD_STYLE}>
              <div style={{ fontSize: 12, color: '#5a544c' }}>ENSO/IOD First-Stage F</div>
              <div style={{ fontSize: 20, fontWeight: 700, color: '#0f766e' }}>{Number(firstStageF).toFixed(2)}</div>
              <div style={{ fontSize: 11, color: '#64748b' }}>BIS vs Geo ρ: {bundle.rCascadeSummary.network_diagnostics.spearman_bis_vs_geo.toFixed(2)}</div>
            </div>
          </section>

          <section style={CARD_STYLE}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, marginBottom: 12 }}>
              <h2 style={{ margin: 0, fontSize: 16 }}>Global Equal Earth Choropleth &amp; BIS Creditor Arcs</h2>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <input
                  type="search"
                  placeholder="Search country or ISO3..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  style={{ padding: '5px 9px', borderRadius: 4, border: '1px solid #cbd5e1', fontSize: 12 }}
                />
                <select value={groupFilter} onChange={(e) => setGroupFilter(e.target.value as 'ALL' | 'EMDE' | 'DM')} style={{ padding: '5px 8px', borderRadius: 4, border: '1px solid #cbd5e1', fontSize: 12 }}>
                  <option value="ALL">All Economies (40)</option>
                  <option value="EMDE">EMDEs Only (30)</option>
                  <option value="DM">Advanced Economies (10)</option>
                </select>
                <select value={mapMetric} onChange={(e) => setMapMetric(e.target.value as typeof mapMetric)} style={{ padding: '5px 8px', borderRadius: 4, border: '1px solid #cbd5e1', fontSize: 12 }}>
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

          {sovA && sovB && (
            <section style={CARD_STYLE}>
              <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10, alignItems: 'center', marginBottom: 10 }}>
                <h2 style={{ margin: 0, fontSize: 16 }}>Side-by-Side Sovereign Comparison</h2>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                  <select value={selectedIso} onChange={(e) => setSelectedIso(e.target.value)} style={{ padding: '4px 8px', borderRadius: 4, border: '1px solid #cbd5e1', fontSize: 12 }}>
                    {bundle.rCascadeSummary.sovereign_summary.map((s) => <option key={s.iso3} value={s.iso3}>{s.country} ({s.iso3})</option>)}
                  </select>
                  <span style={{ fontSize: 12, color: '#64748b' }}>vs.</span>
                  <select value={compareIso} onChange={(e) => setCompareIso(e.target.value)} style={{ padding: '4px 8px', borderRadius: 4, border: '1px solid #cbd5e1', fontSize: 12 }}>
                    {bundle.rCascadeSummary.sovereign_summary.map((s) => <option key={s.iso3} value={s.iso3}>{s.country} ({s.iso3})</option>)}
                  </select>
                </div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(240px,1fr))', gap: 12, fontSize: 13 }}>
                {[sovA, sovB].map((s) => (
                  <div key={s.iso3} style={{ padding: 12, background: '#faf8f5', borderRadius: 6, border: '1px solid #e2ddd3' }}>
                    <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 6 }}>{s.country} ({s.iso3}) · {s.income_group === 'DM' ? 'AE' : 'EMDE'}</div>
                    <div>Debt / GDP: <b>{s.debt_gdp_pct.toFixed(1)}%</b> · Reserves: <b>{s.reserves_months.toFixed(1)}m</b></div>
                    <div>BIS DebtRank: <b style={{ color: '#9f1d35' }}>{s.network_spillover_z.toFixed(4)}</b></div>
                    <div>Mean Spread: <b>{s.sovereign_spread_bps.toFixed(1)} bps</b></div>
                    <div>2032 Delayed Peak: <b>{(bundle.ngfsCounterfactuals.country_ngfs_2032?.[s.iso3]?.unmitigated ?? 0).toFixed(1)} bps</b></div>
                  </div>
                ))}
              </div>
            </section>
          )}

          <section style={CARD_STYLE}>
            <h2 style={{ marginTop: 0, fontSize: 16 }}>Sovereign Spillover Decomposition ({filteredSovereigns.length} Shown)</h2>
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
                    <th style={{ padding: 6, textAlign: 'right' }}>Scorecard</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredSovereigns.slice(0, 15).map((s) => (
                    <tr key={s.iso3} style={{ borderBottom: '1px solid #eee' }}>
                      <td style={{ padding: 6, fontWeight: 600 }}>{s.country} ({s.iso3})</td>
                      <td style={{ padding: 6 }}>{s.income_group === 'DM' ? 'AE' : 'EMDE'}</td>
                      <td style={{ padding: 6, textAlign: 'right' }}>{s.debt_gdp_pct.toFixed(1)}%</td>
                      <td style={{ padding: 6, textAlign: 'right' }}>{s.spillover_r1_z.toFixed(4)}</td>
                      <td style={{ padding: 6, textAlign: 'right' }}>{s.spillover_r2_z.toFixed(4)}</td>
                      <td style={{ padding: 6, textAlign: 'right', color: '#9f1d35', fontWeight: 700 }}>{s.network_spillover_z.toFixed(4)}</td>
                      <td style={{ padding: 6, textAlign: 'right' }}>
                        <button onClick={() => openScorecard(s.iso3)} style={{ padding: '3px 8px', fontSize: 11, borderRadius: 4, border: '1px solid #cbd5e1', background: '#fff', cursor: 'pointer' }}>
                          PNG Card
                        </button>
                      </td>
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
          <section style={{ ...CARD_STYLE, display: 'flex', flexWrap: 'wrap', gap: 18, alignItems: 'center' }}>
            <div>
              <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>Shock Epicenter Sovereign</label>
              <select value={selectedIso} onChange={(e) => setSelectedIso(e.target.value)} style={{ padding: '6px 10px', borderRadius: 4, border: '1px solid #cbd5e1' }}>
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
          </section>

          <section style={CARD_STYLE}>
            <h2 style={{ marginTop: 0, fontSize: 16 }}>Top BIS Common-Creditor Spillover Counterparties from {selectedIso}</h2>
            <ResponsiveContainer width="100%" height={330}>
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
              ['iv', 'Unconditional ENSO/IOD LP-IV vs. OLS'],
              ['iv_state', 'State-Dependent LP-IV (High vs. Low Debt)'],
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
                <Line type="monotone" dataKey="primary" stroke="#9f1d35" strokeWidth={2.5} dot={{ r: 4 }} name={lpMode === 'debt' ? 'High-Debt Regime' : lpMode === 'shock' ? 'Compound Regime' : lpMode === 'iv_state' ? 'High-Debt LP-IV' : 'ENSO/IOD LP-IV'} />
                <Line type="monotone" dataKey="secondary" stroke="#1d4e89" strokeWidth={2.0} strokeDasharray="5 3" dot={{ r: 4 }} name={lpMode === 'debt' ? 'Low-Debt Regime' : lpMode === 'shock' ? 'Single-Hazard Regime' : lpMode === 'iv_state' ? 'Low-Debt LP-IV' : 'Baseline OLS'} />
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
                  {(opts as string[]).map((o) => <option key={o} value={o}>{o}</option>)}
                </select>
              </div>
            ))}
          </section>

          <section style={CARD_STYLE}>
            <h2 style={{ marginTop: 0, fontSize: 16 }}>Ordered Multiverse Curve ({filteredMultiverse.length} / 32 Specifications)</h2>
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

      {activeTab === 'ngfs' && customSim && (
        <div style={{ display: 'grid', gap: 18 }}>
          <section style={{ ...CARD_STYLE, display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(210px,1fr))', gap: 16, alignItems: 'center' }}>
            <div>
              <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>NGFS Phase V Scenario</label>
              <select value={ngfsScenario} onChange={(e) => setNgfsScenario(e.target.value)} style={{ width: '100%', padding: '6px 10px', borderRadius: 4, border: '1px solid #cbd5e1' }}>
                {Object.entries(bundle.ngfsCounterfactuals.scenarios).map(([k, v]) => (
                  <option key={k} value={k}>{v.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>
                IMF RST Reserve Buffer: <b>+{reserveSlider.toFixed(1)} mo.</b>
              </label>
              <input type="range" min={0} max={4} step={0.5} value={reserveSlider} onChange={(e) => setReserveSlider(Number(e.target.value))} style={{ width: '100%' }} />
            </div>
            <div>
              <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>
                CRDC Standstill Coverage: <b>{crdcSlider}%</b>
              </label>
              <input type="range" min={0} max={100} step={10} value={crdcSlider} onChange={(e) => setCrdcSlider(Number(e.target.value))} style={{ width: '100%' }} />
            </div>
            <div>
              <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>
                Targeted Debt Haircut: <b>{haircutSlider}%</b>
              </label>
              <input type="range" min={0} max={35} step={5} value={haircutSlider} onChange={(e) => setHaircutSlider(Number(e.target.value))} style={{ width: '100%' }} />
            </div>
          </section>

          <section style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(180px,1fr))', gap: 12 }}>
            <div style={CARD_STYLE}>
              <div style={{ fontSize: 12, color: '#5a544c' }}>Simulated Peak Spread</div>
              <div style={{ fontSize: 21, fontWeight: 700, color: '#9f1d35' }}>{customSim.simPeak.toFixed(1)} bps</div>
            </div>
            <div style={CARD_STYLE}>
              <div style={{ fontSize: 12, color: '#5a544c' }}>Avoided Peak Stress</div>
              <div style={{ fontSize: 21, fontWeight: 700, color: '#0f766e' }}>-{customSim.avoidedPeak.toFixed(1)} bps</div>
            </div>
            <div style={CARD_STYLE}>
              <div style={{ fontSize: 12, color: '#5a544c' }}>Fiscal Savings (2025–2035)</div>
              <div style={{ fontSize: 21, fontWeight: 700 }}>${customSim.simSavingsB.toFixed(1)}B ({customSim.simSavingsPct.toFixed(2)}% GDP)</div>
            </div>
            <div style={CARD_STYLE}>
              <div style={{ fontSize: 12, color: '#5a544c' }}>Doom-Loop Debt Avoided</div>
              <div style={{ fontSize: 21, fontWeight: 700, color: '#1d4e89' }}>-{customSim.simAvoidedDebt.toFixed(2)} pp</div>
            </div>
          </section>

          <section style={CARD_STYLE}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
              <h2 style={{ margin: 0, fontSize: 16 }}>EMDE Mean Spread Trajectory ({customSim.label}, 2025–2035)</h2>
              <div style={{ display: 'flex', gap: 8 }}>
                <button onClick={exportCsv} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '6px 11px', borderRadius: 5, border: '1px solid #1d4e89', background: '#1d4e89', color: '#fff', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
                  <Download size={14} /> Export CSV
                </button>
                <button onClick={() => setShowMethodDrawer((v) => !v)} style={{ padding: '6px 11px', borderRadius: 5, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
                  {showMethodDrawer ? 'Hide Notes' : 'Methodology'}
                </button>
              </div>
            </div>
            <ResponsiveContainer width="100%" height={310}>
              <LineChart data={customSim.trajectory}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="year" />
                <YAxis label={{ value: 'Mean EMDE Spread Shock (bps)', angle: -90, position: 'insideLeft' }} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="unmitigated" stroke="#9f1d35" strokeWidth={2.4} name="Unmitigated Baseline" />
                <Line type="monotone" dataKey="simulated" stroke="#0f766e" strokeWidth={2.4} name="Live Policy Mix" />
                <Line type="monotone" dataKey="contagion" stroke="#1d4e89" strokeDasharray="5 3" strokeWidth={1.8} name="DebtRank Contagion" />
              </LineChart>
            </ResponsiveContainer>
          </section>

          {customSim.creditorLosses.length > 0 && (
            <section style={CARD_STYLE}>
              <h2 style={{ marginTop: 0, fontSize: 16 }}>BIS Creditor-Bank Mark-to-Market Sovereign Exposure Losses ($B)</h2>
              <ResponsiveContainer width="100%" height={270}>
                <BarChart data={customSim.creditorLosses}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="creditor" />
                  <YAxis label={{ value: 'MTM Loss ($B)', angle: -90, position: 'insideLeft' }} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="unmitigated" fill="#9f1d35" name="Unmitigated Loss ($B)" />
                  <Bar dataKey="mitigated" fill="#0f766e" name="With Live Policy Mix ($B)" />
                </BarChart>
              </ResponsiveContainer>
            </section>
          )}

          {showMethodDrawer && (
            <section style={{ ...CARD_STYLE, background: '#faf8f5', fontSize: 13 }}>
              <strong>Endogenous Doom-Loop &amp; BIS Creditor Loss Notes:</strong> Dynamic simulations feed annual spread shocks back into sovereign debt-to-GDP ($35\%$ annual rollover share), shifting economies along the smooth-transition logistic curve. Creditor-bank mark-to-market losses apply a $5.5$-year modified duration to BIS ultimate-risk sovereign bond exposures.
            </section>
          )}
        </div>
      )}

      {scorecardTarget && <ScorecardModal data={scorecardTarget} onClose={() => setScorecardTarget(null)} />}
    </div>
  );
}
