import { useEffect, useRef } from 'react';
import { Download, X } from 'lucide-react';

export interface ScorecardData {
  iso3: string;
  country: string;
  incomeGroup: string;
  rank: number;
  debtGdp: number;
  reservesMonths: number;
  debtRank: number;
  compoundZ: number;
  peak2032Unmit: number;
  peak2032Relief: number;
}

interface Props {
  data: ScorecardData;
  onClose: () => void;
}

export default function ScorecardModal({ data, onClose }: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const w = 1200;
    const h = 630;
    ctx.fillStyle = '#fbfaf8';
    ctx.fillRect(0, 0, w, h);

    // Top crimson accent bar
    ctx.fillStyle = '#9f1d35';
    ctx.fillRect(0, 0, w, 12);

    // Kicker & Title
    ctx.fillStyle = '#8c6b2a';
    ctx.font = 'bold 18px system-ui, sans-serif';
    ctx.fillText('MERIDIAN SOVEREIGN CASCADE · COUNTRY CLIMATE-DEBT SCORECARD', 54, 62);

    ctx.fillStyle = '#141414';
    ctx.font = 'bold 46px system-ui, sans-serif';
    ctx.fillText(`${data.country} (${data.iso3})`, 54, 122);

    ctx.fillStyle = '#475569';
    ctx.font = '22px system-ui, sans-serif';
    ctx.fillText(
      `Classification: ${data.incomeGroup === 'DM' ? 'Advanced Economy' : 'EMDE'}  ·  Global BIS DebtRank: #${data.rank} of 40`,
      54,
      162,
    );

    // Four metric boxes
    const cards = [
      { label: 'BIS DebtRank Spillover', value: data.debtRank.toFixed(4), color: '#9f1d35' },
      { label: 'Public Debt / Reserves', value: `${data.debtGdp.toFixed(1)}% / ${data.reservesMonths.toFixed(1)}m`, color: '#1d4e89' },
      { label: '2032 Delayed Peak (Unmit.)', value: `${data.peak2032Unmit.toFixed(1)} bps`, color: '#b45309' },
      { label: 'Avoided w/ Relief + CRDC', value: `-${Math.max(0, data.peak2032Unmit - data.peak2032Relief).toFixed(1)} bps`, color: '#0f766e' },
    ];

    cards.forEach((c, idx) => {
      const col = idx % 2;
      const row = Math.floor(idx / 2);
      const x = 54 + col * 556;
      const y = 205 + row * 165;
      ctx.fillStyle = '#ffffff';
      ctx.strokeStyle = '#d8d1c5';
      ctx.lineWidth = 2;
      ctx.fillRect(x, y, 532, 140);
      ctx.strokeRect(x, y, 532, 140);

      ctx.fillStyle = '#5a544c';
      ctx.font = '20px system-ui, sans-serif';
      ctx.fillText(c.label, x + 24, y + 44);

      ctx.fillStyle = c.color;
      ctx.font = 'bold 42px system-ui, sans-serif';
      ctx.fillText(c.value, x + 24, y + 104);
    });

    // Footer attribution
    ctx.fillStyle = '#475569';
    ctx.font = '18px system-ui, sans-serif';
    ctx.fillText(
      'Samuel Asumadu Sarkodie · El99Link Research and Technologies LTD, Kumasi, Ghana · ORCID 0000-0001-5035-5983',
      54,
      576,
    );
    ctx.fillStyle = '#1d4e89';
    ctx.fillText('https://azontoghost.github.io/meridian-sovereign-cascade/', 54, 604);
  }, [data]);

  const downloadPng = () => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const link = document.createElement('a');
    link.download = `meridian_scorecard_${data.iso3}.png`;
    link.href = canvas.toDataURL('image/png');
    link.click();
  };

  return (
    <div style={{ position: 'fixed', inset: 0, background: 'rgba(15,23,42,0.55)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 50, padding: 20 }}>
      <div style={{ background: '#ffffff', borderRadius: 10, padding: 20, maxWidth: 740, width: '100%', boxShadow: '0 20px 50px rgba(0,0,0,0.25)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
          <strong style={{ fontSize: 16 }}>Shareable Country Climate-Debt Scorecard ({data.iso3})</strong>
          <button onClick={onClose} style={{ border: 'none', background: 'transparent', cursor: 'pointer', padding: 4 }}>
            <X size={18} />
          </button>
        </div>
        <canvas ref={canvasRef} width={1200} height={630} style={{ width: '100%', height: 'auto', borderRadius: 6, border: '1px solid #e2e8f0' }} />
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, marginTop: 14 }}>
          <button onClick={downloadPng} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 14px', borderRadius: 6, border: 'none', background: '#9f1d35', color: '#ffffff', fontWeight: 600, cursor: 'pointer' }}>
            <Download size={15} /> Download 1200×630 PNG
          </button>
        </div>
      </div>
    </div>
  );
}
