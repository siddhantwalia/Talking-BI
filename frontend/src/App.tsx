import React, { useState, useEffect, useRef } from 'react';
import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8080';
import PlotlyReact from 'react-plotly.js';
import {
  Send,
  LayoutDashboard,
  History as HistoryIcon,
  Database,
  TrendingUp,
  Sparkles,
  Table as TableIcon,
  ArrowRight,
  Upload,
  User,
  Bot,
  Link,
  Trash2,
} from 'lucide-react';

const Plot = (PlotlyReact as any).default ?? PlotlyReact;

// --- Interfaces ---
interface DashboardSlot {
  slot: number;
  recommended_type: string;
  x_field: string;
  y_categorical_field?: string; // For 2D Heatmaps
  y_field?: string;
  y_fields?: string[];
  title: string;
  reason: string;
}

interface DashboardSpec {
  dashboard_strategy?: string;
  chart_slots: DashboardSlot[];
  narrative?: {
    headline: string;
    risk: string;
    opportunity: string;
    recommended_action: string;
  };
}

interface Insights {
  insights: {
    descriptive: string;
    diagnostic: string;
    predictive: string;
    prescriptive: string;
    evaluative: string;
    exploratory: string;
  };
  top_insight: string;
  voice_narration: string;
}

interface AnalysisResult {
  type?: 'chat' | 'analysis';
  response?: string;
  query: string;
  query_plan?: any;
  dashboard?: DashboardSpec;
  insights?: Insights;
  raw_data?: any[];
}

interface ChatMessage {
  id: number;
  query: string;
  result: AnalysisResult;
  insightTab: keyof Insights['insights'];
}

type AppView = 'explorer' | 'sources' | 'history';

const CHART_COLORS = ['#6366f1', '#818cf8', '#c084fc', '#f472b6', '#fbbf24', '#34d399'];
const HEATMAP_COLORSCALE = 'Viridis';

export default function App() {
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [queryHistory, setQueryHistory] = useState<string[]>([]);
  const [datasets, setDatasets] = useState<string[]>([]);
  const [currentView, setCurrentView] = useState<AppView>('explorer');

  // Connection State
  const [connType, setConnType] = useState('sql');
  const [connString, setConnString] = useState('');
  const [targetTable, setTargetTable] = useState('');
  const [targetDB, setTargetDB] = useState('');
  const [targetColl, setTargetColl] = useState('');
  const [activeConnInfo, setActiveConnInfo] = useState<string | null>("Default CSV (Sales)");

  const chatBottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const saved = localStorage.getItem('talkbi_history');
    if (saved) setQueryHistory(JSON.parse(saved));
    fetchDatasets();
  }, []);

  // Auto-scroll to latest message
  useEffect(() => {
    chatBottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const fetchDatasets = async () => {
    try {
      const response = await axios.get(`${API_BASE}/datasets`);
      setDatasets(response.data.datasets);
    } catch (err) {
      console.error('Failed to fetch datasets:', err);
    }
  };

  const handleConnStringChange = (val: string) => {
    setConnString(val);
    try {
      const url = new URL(val);
      const dbName = url.pathname.split('/').pop();
      if (dbName && !targetTable && !targetDB) {
        setTargetTable(dbName);
        setTargetDB(dbName);
      }
      const params = new URLSearchParams(url.search);
      const table = params.get('table');
      const coll = params.get('collection');
      if (table) setTargetTable(table);
      if (coll) setTargetColl(coll);
    } catch (e) { /* not a full URL yet */ }
  };

  const handleDBConnect = async () => {
    setLoading(true);
    try {
      const payload = {
        type: connType,
        connection_string: connString,
        table_name: targetTable || undefined,
        database: targetDB || undefined,
        collection: targetColl || undefined
      };
      await axios.post(`${API_BASE}/connect`, payload);
      const info = connType === 'sql' ? `SQL: ${targetTable}` : `Mongo: ${targetColl}`;
      setActiveConnInfo(info);
      alert(`${connType.toUpperCase()} connected successfully!`);
      setCurrentView('explorer');
    } catch (err: any) {
      const detail = err.response?.data?.detail || 'Check terminal for details.';
      alert(`Connection failed: ${detail}`);
    } finally {
      setLoading(false);
    }
  };

  const handleFileUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    const formData = new FormData();
    formData.append('file', file);
    setLoading(true);
    try {
      await axios.post(`${API_BASE}/upload`, formData);
      alert('Dataset uploaded successfully!');
      fetchDatasets();
    } catch (err) {
      alert('Upload failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleClearChat = async () => {
    try {
      await axios.post(`${API_BASE}/clear_history`);
    } catch (e) { /* best effort */ }
    setMessages([]);
  };

  const handleSubmit = async (e?: React.FormEvent, overrideQuery?: string) => {
    if (e) e.preventDefault();
    const finalQuery = overrideQuery || query;
    if (!finalQuery.trim() || loading) return;

    setLoading(true);
    setCurrentView('explorer');
    try {
      const response = await axios.post(`${API_BASE}/query`, { query: finalQuery });
      const result: AnalysisResult = response.data;
      const newMsg: ChatMessage = {
        id: Date.now(),
        query: finalQuery,
        result,
        insightTab: 'descriptive',
      };
      setMessages(prev => [...prev, newMsg]);
      const newHistory = [finalQuery, ...queryHistory.filter(h => h !== finalQuery)].slice(0, 10);
      setQueryHistory(newHistory);
      localStorage.setItem('talkbi_history', JSON.stringify(newHistory));
      setQuery('');
    } catch (err) {
      alert('Analysis failed. Check terminal for details.');
    } finally {
      setLoading(false);
    }
  };

  const setInsightTab = (id: number, tab: keyof Insights['insights']) => {
    setMessages(prev => prev.map(m => m.id === id ? { ...m, insightTab: tab } : m));
  };

  const renderChart = (slot: DashboardSlot, rawData: any[]) => {
    const yFields = slot.y_fields || (slot.y_field ? [slot.y_field] : []);
    if (!rawData.length) return null;

    const type = slot.recommended_type.toLowerCase();

    // 1. Heatmap (2D Category vs Record Value)
    if (type === 'heatmap' && yFields.length >= 1) {
      // Use x_field for X, y_categorical_field (if any) for Y, and yFields[0] for intensity
      // For simple 1D, use x_field vs yFields[0]
      const yCat = slot.y_categorical_field || slot.x_field;
      return [{
        x: rawData.map(d => d[slot.x_field]),
        y: rawData.map(d => d[yCat]),
        z: rawData.map(d => d[yFields[0]]),
        type: 'heatmap',
        colorscale: HEATMAP_COLORSCALE,
        reversescale: true,
      }];
    }

    // 2. Treemap
    if (type === 'treemap' && yFields.length >= 1) {
      return [{
        type: 'treemap',
        labels: rawData.map(d => d[slot.x_field]),
        parents: rawData.map(() => ''), // Single-level treemap
        values: rawData.map(d => d[yFields[0]]),
        marker: { colorscale: 'Viridis' },
        textinfo: "label+value+percent parent"
      }];
    }

    // 3. Scatter/Bubble
    if (type === 'scatter' && yFields.length >= 1) {
      return [{
        x: rawData.map(d => d[slot.x_field]),
        y: rawData.map(d => d[yFields[0]]),
        mode: 'markers',
        name: yFields[0],
        marker: { color: CHART_COLORS[0], size: 10, opacity: 0.7 },
      }];
    }

    // 4. Pie/Donut
    if (type === 'pie' || type === 'donut') {
      return [{
        labels: rawData.map(d => d[slot.x_field]),
        values: rawData.map(d => d[yFields[0]]),
        type: 'pie',
        hole: type === 'donut' ? 0.4 : 0,
        marker: { colors: CHART_COLORS },
      }];
    }

    // 5. Horizontal Bar
    if (type === 'horizontal-bar' && yFields.length >= 1) {
      return yFields.map((field, idx) => ({
        x: rawData.map(d => d[field]),
        y: rawData.map(d => d[slot.x_field]),
        type: 'bar',
        orientation: 'h',
        name: field,
        marker: { color: CHART_COLORS[idx % CHART_COLORS.length] },
      }));
    }

    // 6. Generic (Bar/Line/Area)
    if (yFields.length > 0) {
      return yFields.map((field, idx) => ({
        x: rawData.map(d => d[slot.x_field]),
        y: rawData.map(d => d[field]),
        type: type === 'area' ? 'scatter' : type,
        fill: type === 'area' ? 'tozeroy' : undefined,
        name: field,
        marker: { color: CHART_COLORS[idx % CHART_COLORS.length] },
        line: { width: type === 'line' ? 3 : 1 },
      }));
    }

    return null;
  };

  const renderMessage = (msg: ChatMessage) => {
    const { result } = msg;

    if (result.type === 'chat') {
      return (
        <div key={msg.id} style={{ display: 'flex', flexDirection: 'column', gap: '16px', maxWidth: '800px', margin: '0 auto' }}>
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '12px', alignItems: 'flex-start' }}>
            <div style={{ padding: '14px 18px', background: 'rgba(99, 102, 241, 0.15)', border: '1px solid rgba(99,102,241,0.3)', borderRadius: '16px 16px 4px 16px' }}>{msg.query}</div>
            <div style={{ padding: '8px', background: 'rgba(255,255,255,0.08)', borderRadius: '50%' }}><User size={18} /></div>
          </div>
          <div style={{ display: 'flex', gap: '12px', alignItems: 'flex-start' }}>
            <div style={{ padding: '8px', background: 'rgba(99,102,241,0.2)', borderRadius: '50%' }}><Bot size={18} className="text-indigo-400" /></div>
            <div style={{ padding: '16px 20px', background: 'rgba(255,255,255,0.03)', border: '1px solid var(--border-glass)', borderRadius: '4px 16px 16px 16px' }}>{result.response}</div>
          </div>
        </div>
      );
    }

    const chartSlots = result.dashboard?.chart_slots || [];
    const insightKeys = Object.keys(result.insights?.insights || {}) as Array<keyof Insights['insights']>;

    return (
      <div key={msg.id} style={{ display: 'flex', flexDirection: 'column', gap: '16px', maxWidth: '1000px', margin: '0 auto' }}>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '12px' }}>
          <div style={{ padding: '14px 18px', background: 'rgba(99, 102, 241, 0.15)', border: '1px solid rgba(99,102,241,0.3)', borderRadius: '16px 16px 4px 16px' }}>{msg.query}</div>
          <div style={{ padding: '8px', background: 'rgba(255,255,255,0.08)', borderRadius: '50%', alignSelf:'flex-start' }}><User size={18} /></div>
        </div>

        <div style={{ display: 'flex', gap: '12px' }}>
          <div style={{ padding: '8px', background: 'rgba(99,102,241,0.2)', borderRadius: '50%', alignSelf:'flex-start' }}><Bot size={18} className="text-indigo-400" /></div>
          <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: '16px' }}>
            <div className="insight-hub" style={{ borderLeft: '4px solid var(--accent-primary)' }}>
              <h4 style={{ color: 'var(--accent-secondary)', fontSize: '0.75rem', fontWeight: 800 }}>Executive Summary</h4>
              <p style={{ fontSize: '1rem', fontWeight: 500 }}>{result.insights?.top_insight}</p>
            </div>

            {chartSlots.length > 0 && (
              <div className="dashboard-grid">
                {chartSlots.map((slot, idx) => {
                  const traces = renderChart(slot, result.raw_data || []);
                  if (!traces) return null;
                  return (
                    <div key={idx} className="dashboard-slot" style={{ minHeight: '350px' }}>
                      <div className="slot-header">
                        <span style={{ fontWeight: 600 }}>{slot.title}</span>
                        <span style={{ fontSize: '0.65rem', opacity: 0.5, textTransform: 'uppercase' }}>{slot.recommended_type}</span>
                      </div>
                      <div style={{ flex: 1 }}>
                        <Plot
                          data={traces as any}
                          layout={{
                            autosize: true,
                            paper_bgcolor: 'rgba(0,0,0,0)',
                            plot_bgcolor: 'rgba(0,0,0,0)',
                            barmode: 'group',
                            showlegend: traces.length > 1 || slot.recommended_type === 'pie',
                            margin: { t: 30, r: 16, b: 50, l: 50 },
                            font: { color: '#9ca3af', size: 10 },
                            template: 'plotly_dark',
                            legend: { orientation: 'h', y: -0.2 },
                            xaxis: { automargin: true, gridcolor: 'rgba(255,255,255,0.05)' },
                            yaxis: { automargin: true, gridcolor: 'rgba(255,255,255,0.05)' },
                          }}
                          style={{ width: '100%', height: '100%' }}
                          config={{ responsive: true, displayModeBar: false }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            {insightKeys.length > 0 && (
              <div className="insight-hub">
                <div className="tabs-header">
                  {insightKeys.map(tab => (
                    <button key={tab} className={`tab-btn ${msg.insightTab === tab ? 'active' : ''}`} onClick={() => setInsightTab(msg.id, tab)}>
                      {tab}
                    </button>
                  ))}
                </div>
                <p style={{ color: 'var(--text-secondary)', lineHeight: 1.7, padding: '16px 20px', fontSize: '0.9rem' }}>
                  {result.insights?.insights[msg.insightTab]}
                </p>
              </div>
            )}
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="logo" onClick={() => setCurrentView('explorer')} style={{ cursor: 'pointer' }}>
          <TrendingUp className="text-indigo-500" />
          <span>TalkBI</span>
        </div>

        <nav style={{ flex: 1 }}>
          <div className={`nav-item ${currentView === 'explorer' ? 'active' : ''}`} onClick={() => setCurrentView('explorer')}>
            <LayoutDashboard size={20} /><span>Explorer</span>
          </div>
          <div className={`nav-item ${currentView === 'sources' ? 'active' : ''}`} onClick={() => setCurrentView('sources')}>
            <Database size={20} /><span>Data Sources</span>
          </div>
          <div className={`nav-item ${currentView === 'history' ? 'active' : ''}`} onClick={() => setCurrentView('history')}>
            <HistoryIcon size={20} /><span>History</span>
          </div>
        </nav>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', marginTop: 'auto' }}>
          <label className="nav-item" style={{ cursor: 'pointer' }}>
            <Upload size={18} /><span>Upload CSV</span>
            <input type="file" accept=".csv" onChange={handleFileUpload} style={{ display: 'none' }} />
          </label>
          {messages.length > 0 && (
            <div className="nav-item" onClick={handleClearChat} style={{ cursor: 'pointer', color: '#f87171' }}>
              <Trash2 size={18} /><span>Clear Chat</span>
            </div>
          )}
        </div>
      </aside>

      <main className="main-content">
        <header className="top-bar">
          <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
            <h2 style={{ fontSize: '1.2rem', fontWeight: 600 }}>Intelligence Hub</h2>
            {activeConnInfo && (
              <div style={{ fontSize: '0.7rem', padding: '4px 10px', background: 'rgba(79, 70, 229, 0.1)', border: '1px solid rgba(79, 70, 229, 0.3)', borderRadius: '12px', color: 'var(--accent-secondary)', display: 'flex', alignItems: 'center', gap: '6px', fontWeight: 600 }}>
                <div style={{ width: '6px', height: '6px', background: 'var(--accent-secondary)', borderRadius: '6px', animation: 'pulse 2s infinite' }} />
                LIVE: {activeConnInfo}
              </div>
            )}
          </div>
        </header>

        <div className="content-area" style={{ overflowY: 'auto' }}>
          {currentView === 'explorer' && (
            <>
              {messages.length === 0 && !loading && (
                <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', opacity: 0.6 }}>
                  <Sparkles size={64} style={{ marginBottom: '24px', color: 'var(--accent-primary)' }} />
                  <h3 style={{ fontSize: '1.5rem', marginBottom: '8px' }}>Global Intelligence Explorer</h3>
                  <p style={{ color: 'var(--text-secondary)' }}>Ask a question about your data to begin.</p>
                </div>
              )}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '32px', padding: '24px 0' }}>
                {messages.map(msg => renderMessage(msg))}
                <div ref={chatBottomRef} />
              </div>
            </>
          )}

          {currentView === 'sources' && (
            <div style={{ display: 'grid', gridTemplateColumns: '1.2fr 0.8fr', gap: '32px' }}>
              <div>
                <h3 style={{ marginBottom: '24px' }}>Ingested CSV Datasets</h3>
                <div style={{ display: 'grid', gap: '12px' }}>
                  {datasets.map(name => (
                    <div key={name} className="dashboard-slot" style={{ minHeight: 'auto', padding: '16px' }}>
                      <div style={{ display: 'flex', gap: '16px', alignItems: 'center' }}>
                        <TableIcon size={24} className="text-indigo-400" />
                        <span style={{ fontSize: '1rem', flex: 1 }}>{name}</span>
                        <button onClick={() => handleSubmit(undefined, `Analyze ${name}`)} className="send-btn" style={{ padding: '8px' }}><ArrowRight size={18} /></button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
              <div style={{ background: 'rgba(255,255,255,0.02)', border: '1px solid var(--border-glass)', borderRadius: '16px', padding: '24px' }}>
                <h3 style={{ marginBottom: '20px', display: 'flex', alignItems: 'center', gap: '12px' }}><Link size={20} className="text-indigo-400" /> Link Database</h3>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
                  <input type="text" placeholder="e.g. postgres://.../db?table=name" value={connString} onChange={e => handleConnStringChange(e.target.value)} style={{ padding: '12px', border: '1px solid var(--border-glass)' }} />
                  {connType === 'sql' ? (
                    <input type="text" placeholder="Table Name" value={targetTable} onChange={e => setTargetTable(e.target.value)} style={{ padding: '12px', border: '1px solid var(--border-glass)' }} />
                  ) : (
                    <>
                      <input type="text" placeholder="Database Name" value={targetDB} onChange={e => setTargetDB(e.target.value)} style={{ padding: '12px', border: '1px solid var(--border-glass)' }} />
                      <input type="text" placeholder="Collection Name" value={targetColl} onChange={e => setTargetColl(e.target.value)} style={{ padding: '12px', border: '1px solid var(--border-glass)' }} />
                    </>
                  )}
                  <button onClick={handleDBConnect} disabled={loading} className="send-btn" style={{ padding: '14px' }}>
                    {loading ? 'Connecting...' : 'Link Instance'}
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>

        <footer className="chat-footer">
          <form className="input-container" onSubmit={handleSubmit}>
            <input
              type="text"
              placeholder={loading ? 'Analyzing...' : 'Ask your assistant... (e.g. "show me a heatmap of sales by region")'}
              value={query}
              onChange={e => setQuery(e.target.value)}
              disabled={loading}
            />
            <button type="submit" className="send-btn" disabled={loading || !query.trim()}>
              {loading ? '...' : <Send size={18} />}
            </button>
          </form>
        </footer>
      </main>
    </div>
  );
}
