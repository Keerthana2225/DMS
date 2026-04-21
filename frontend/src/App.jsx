import React, { useState, useEffect, useCallback } from 'react';
import {
  LayoutDashboard, FileText, Upload, FolderTree, Settings, X,
  Download, Loader2, Database, Zap, CheckCircle2, AlertCircle,
  ChevronRight, Eye, RefreshCw, Plus, Trash2, Edit3, Save,
  Shield, TrendingUp, FileX, Check, XCircle
} from 'lucide-react';

const API = 'http://127.0.0.1:8000';

// ─── Tiny helpers ────────────────────────────────────────────────────────────
const badge = (mode) => {
  const colors = {
    strict: 'bg-red-100 text-red-700',
    loose:  'bg-blue-100 text-blue-700',
    regex:  'bg-purple-100 text-purple-700',
    auto:   'bg-gray-100 text-gray-600',
    combo:  'bg-yellow-100 text-yellow-700',
  };
  return `px-2 py-0.5 rounded text-xs font-mono font-semibold ${colors[mode] || colors.auto}`;
};

const confidenceColor = (pct) => {
  if (pct >= 85) return 'text-green-600 bg-green-50 border-green-200';
  if (pct >= 65) return 'text-yellow-600 bg-yellow-50 border-yellow-200';
  return 'text-red-500 bg-red-50 border-red-200';
};

// ─── Stat Card ───────────────────────────────────────────────────────────────
function StatCard({ icon: Icon, label, value, color }) {
  return (
    <div className={`bg-white rounded-xl p-5 border shadow-sm flex items-center gap-4`}>
      <div className={`p-3 rounded-lg ${color}`}>
        <Icon size={22} className="text-white" />
      </div>
      <div>
        <div className="text-2xl font-bold text-gray-800">{value}</div>
        <div className="text-sm text-gray-500">{label}</div>
      </div>
    </div>
  );
}

// ─── Main App ─────────────────────────────────────────────────────────────────
export default function App() {
  const [page, setPage]           = useState('upload');
  const [activeTab, setActiveTab] = useState('');

  // Rules
  const [ruleTabs, setRuleTabs]       = useState([]);
  const [rules, setRules]             = useState([]);
  const [editingRule, setEditingRule] = useState(null);

  // Add rule modal
  const [showAddModal, setShowAddModal] = useState(false);
  const [newRule, setNewRule]           = useState({ keyword: '', mapped_value: '', match_mode: 'auto' });

  // File processing
  const [selectedFile, setSelectedFile] = useState(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [processedData, setProcessedData] = useState(null);
  const [downloadLink, setDownloadLink]   = useState(null);
  const [stats, setStats]                 = useState(null);
  const [targetCols, setTargetCols]       = useState([]);
  const [errorMsg, setErrorMsg]           = useState('');
  const [streamStatus, setStreamStatus]   = useState('');

  // Master sheet
  const [isSyncing, setIsSyncing]       = useState(false);
  const [masterPreview, setMasterPreview] = useState(null);
  const [masterRules, setMasterRules]     = useState([]);
  const [masterWarnings, setMasterWarnings] = useState([]);

  // Discovery
  const [isScanning, setIsScanning]       = useState(false);
  const [discoveredTokens, setDiscoveredTokens] = useState([]);
  const [tokenEdits, setTokenEdits]       = useState({});

  useEffect(() => { fetchCategories(); }, []);

  useEffect(() => {
    if (page === 'rules' && activeTab) fetchRules(activeTab);
  }, [page, activeTab]);

  // ── API calls ──────────────────────────────────────────────────────────────
  const fetchCategories = async () => {
    try {
      const res = await fetch(`${API}/api/categories`);
      const data = await res.json();
      setRuleTabs(data);
      if (data.length > 0 && !activeTab) setActiveTab(data[0]);
    } catch (e) { console.error(e); }
  };

  const fetchRules = async (cat) => {
    try {
      const res = await fetch(`${API}/api/rules/${encodeURIComponent(cat)}`);
      setRules(await res.json());
    } catch (e) { console.error(e); }
  };

  const handleAddRule = async () => {
    if (!newRule.keyword || !newRule.mapped_value) return;
    await fetch(`${API}/api/rules`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...newRule, category: activeTab })
    });
    setShowAddModal(false);
    setNewRule({ keyword: '', mapped_value: '', match_mode: 'auto' });
    fetchRules(activeTab);
  };

  const handleDeleteRule = async (id) => {
    await fetch(`${API}/api/rules/${id}`, { method: 'DELETE' });
    fetchRules(activeTab);
  };

  const handleUpdateRule = async (id, updates) => {
    await fetch(`${API}/api/rules/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(updates)
    });
    setEditingRule(null);
    fetchRules(activeTab);
  };

  // ── Master Sheet ───────────────────────────────────────────────────────────
  const handleMasterPreview = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    setIsSyncing(true);
    const fd = new FormData();
    fd.append('file', file);
    try {
      const res = await fetch(`${API}/api/master/preview`, { method: 'POST', body: fd });
      const data = await res.json();
      if (res.ok) {
        setMasterPreview(data);
        setMasterRules(data.rules);
        setMasterWarnings(data.warnings || []);
        setPage('master-preview');
      } else {
        alert('Preview failed: ' + data.detail);
      }
    } catch (err) { alert('Failed to connect.'); }
    finally { setIsSyncing(false); e.target.value = null; }
  };

  const handleMasterCommit = async () => {
    setIsSyncing(true);
    try {
      const res = await fetch(`${API}/api/master/commit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rules: masterRules, clear_existing: true })
      });
      const data = await res.json();
      if (res.ok) {
        alert(`✅ Saved ${data.saved} rules to database!`);
        setMasterPreview(null);
        setMasterRules([]);
        fetchCategories();
        setPage('rules');
      } else { alert('Commit failed: ' + data.detail); }
    } catch (err) { alert('Failed to connect.'); }
    finally { setIsSyncing(false); }
  };

  // ── File Processing ────────────────────────────────────────────────────────
  const handleProcessFile = async () => {
    if (!selectedFile) { setErrorMsg('Please select a file first.'); return; }
    setIsProcessing(true);
    setProcessedData(null);
    setStreamStatus('Initializing Stream...');
    setErrorMsg('');
    const fd = new FormData();
    fd.append('file', selectedFile);
    try {
      const res = await fetch(`${API}/api/process-excel`, { method: 'POST', body: fd });
      if (!res.ok) {
        let errStr = 'Unknown error';
        try { const errObj = await res.json(); errStr = errObj.detail || errStr; } catch(e){}
        setErrorMsg(`Backend error: ${errStr}`);
        setIsProcessing(false);
        return;
      }
      
      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let partial = "";
      
      // Navigate to 'files' page immediately to watch it populate!
      setPage('files');
      
      while (true) {
        const { value, done } = await reader.read();
        if (value) {
            partial += decoder.decode(value, { stream: true });
            const lines = partial.split('\n');
            partial = lines.pop(); // keep last incomplete line
            for (const line of lines) {
                if (!line.trim()) continue;
                try {
                    const d = JSON.parse(line);
                    if (d.type === 'progress') {
                        setStreamStatus(`Mapped ${d.completed} of ${d.total} API chunks... (${Math.round((d.completed/d.total)*100)}%)`);
                        setProcessedData(prev => {
                            const combined = [...(prev || []), ...d.new_rows];
                            // Keep max 100 rows in preview memory to prevent UI freezing
                            return combined.slice(-100); 
                        });
                    } else if (d.type === 'done') {
                        setStats(d.stats || null);
                        setTargetCols(d.target_columns || []);
                        const bytes = atob(d.excel_base64);
                        const arr = new Uint8Array(bytes.length);
                        for (let i = 0; i < bytes.length; i++) arr[i] = bytes.charCodeAt(i);
                        const blob = new Blob([arr], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
                        setDownloadLink(URL.createObjectURL(blob));
                        setStreamStatus(''); 
                        setIsProcessing(false);
                    }
                } catch(e) { console.error("JSON parse error on stream", line); }
            }
        }
        if (done) break;
      }
    } catch (err) {
      setErrorMsg('Cannot connect to the backend.');
      setIsProcessing(false);
    }
  };

  // ── Smart Discovery ────────────────────────────────────────────────────────
  const handleSmartScan = async () => {
    if (!selectedFile) { setErrorMsg('Please select a file before scanning.'); return; }
    setIsScanning(true);
    setErrorMsg('');
    const fd = new FormData();
    fd.append('file', selectedFile);
    try {
      const res = await fetch(`${API}/api/discover-tokens`, { method: 'POST', body: fd });
      const data = await res.json();
      if (res.ok) {
        setDiscoveredTokens(data.discovered_tokens);
        setPage('discovery');
      } else {
        setErrorMsg(`Scan error: ${data.detail || 'Unknown error'}`);
      }
    } catch (err) { setErrorMsg('Cannot connect to backend.'); }
    finally { setIsScanning(false); }
  };

  const handleAcceptSuggestion = async (item) => {
    const edit = tokenEdits[item.token];
    const sugg = item.suggestion;
    const category = edit?.category || sugg?.category;
    const mapped_value = edit?.mapped_value || sugg?.mapped_value;
    if (!category || !mapped_value) return alert('Fill in category and value first.');
    await fetch(`${API}/api/rules`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        category, keyword: item.token, mapped_value,
        match_mode: item.token.length < 5 ? 'strict' : 'loose'
      })
    });
    setDiscoveredTokens(prev => prev.filter(t => t.token !== item.token));
    fetchCategories();
  };

  const handleAcceptAll = async () => {
    const highConf = discoveredTokens.filter(
      t => t.suggestion && t.suggestion.confidence >= 80
    );
    for (const item of highConf) {
      await fetch(`${API}/api/rules`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          category: item.suggestion.category,
          keyword: item.token,
          mapped_value: item.suggestion.mapped_value,
          match_mode: item.token.length < 5 ? 'strict' : 'loose'
        })
      });
    }
    setDiscoveredTokens(prev => prev.filter(t => !t.suggestion || t.suggestion.confidence < 80));
    fetchCategories();
    alert(`✅ Accepted ${highConf.length} high-confidence suggestions!`);
  };

  const handleIgnoreToken = async (token) => {
    await fetch(`${API}/api/ignore-token`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token })
    });
    setDiscoveredTokens(prev => prev.filter(t => t.token !== token));
  };

  // ── Sidebar nav items ──────────────────────────────────────────────────────
  const navItems = [
    { id: 'upload',    icon: Upload,          label: 'Upload & Process' },
    { id: 'files',     icon: FileText,         label: 'Mapped Output' },
    { id: 'rules',     icon: Settings,         label: 'Mapping Rules' },
    { id: 'dashboard', icon: LayoutDashboard,  label: 'Dashboard' },
  ];

  const pageTitle = {
    upload:          'Upload & Process',
    files:           'Mapped Output',
    rules:           'Mapping Rules Engine',
    dashboard:       'Dashboard',
    'master-preview':'Master Sheet Preview',
    discovery:       'Smart Token Discovery',
  };

  // ── HIGH CONFIDENCE count ──────────────────────────────────────────────────
  const highConfCount = discoveredTokens.filter(t => t.suggestion && t.suggestion.confidence >= 80).length;

  return (
    <div className="flex h-screen bg-slate-50 font-sans">
      {/* ── SIDEBAR ──────────────────────────────────────────────────────── */}
      <aside className="w-64 bg-gradient-to-b from-[#1a3a7c] to-[#254BA0] text-white flex flex-col shadow-2xl z-10 flex-shrink-0">
        {/* Logo */}
        <div className="px-6 py-5 flex items-center gap-3 border-b border-white/10">
          <div className="w-9 h-9 bg-yellow-400 rounded-lg flex items-center justify-center shadow-lg">
            <FolderTree size={20} className="text-[#1a3a7c]" />
          </div>
          <div>
            <div className="font-bold text-lg leading-tight">DMS Mapper</div>
            <div className="text-[10px] text-blue-200 uppercase tracking-widest">Enterprise v2</div>
          </div>
        </div>

        {/* Nav */}
        <nav className="flex-1 p-4 space-y-1">
          {navItems.map(({ id, icon: Icon, label }) => (
            <button
              key={id}
              onClick={() => setPage(id)}
              className={`w-full flex items-center gap-3 px-4 py-2.5 rounded-lg text-sm font-medium transition-all
                ${page === id
                  ? 'bg-white text-[#1a3a7c] shadow-md'
                  : 'text-blue-100 hover:bg-white/10'}`}
            >
              <Icon size={18} />
              {label}
            </button>
          ))}
        </nav>

        {/* DB Sync button */}
        <div className="p-4 border-t border-white/10">
          <label
            htmlFor="masterUploadSidebar"
            className={`w-full flex items-center justify-center gap-2 py-2.5 rounded-lg text-sm font-semibold cursor-pointer transition
              ${isSyncing ? 'bg-white/10 text-white/50' : 'bg-yellow-400 text-yellow-900 hover:bg-yellow-300 shadow-md'}`}
          >
            {isSyncing
              ? <><Loader2 size={16} className="animate-spin" /> Syncing...</>
              : <><Database size={16} /> Sync Master Sheet</>}
          </label>
          <input id="masterUploadSidebar" type="file" accept=".xlsx,.xls" onChange={handleMasterPreview} className="hidden" />
        </div>
      </aside>

      {/* ── MAIN CONTENT ─────────────────────────────────────────────────── */}
      <div className="flex-1 flex flex-col overflow-hidden">

        {/* Header */}
        <header className="bg-white border-b border-slate-200 px-8 py-4 flex items-center justify-between shadow-sm flex-shrink-0">
          <h1 className="text-xl font-bold text-slate-800">
            {pageTitle[page] || page}
          </h1>
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <div className="w-2 h-2 rounded-full bg-green-500 animate-pulse" />
            API Connected
          </div>
        </header>

        <main className="flex-1 overflow-auto p-6">

          {/* ════════════════════════════════════════
              UPLOAD PAGE
          ════════════════════════════════════════ */}
          {page === 'upload' && (
            <div className="max-w-2xl mx-auto mt-4 space-y-6">
              {/* Drop zone */}
              <div className="bg-white rounded-2xl border-2 border-dashed border-slate-200 p-10 text-center shadow-sm hover:border-blue-400 transition-colors">
                <div className="w-16 h-16 bg-blue-50 rounded-2xl flex items-center justify-center mx-auto mb-4">
                  <Upload size={32} className="text-blue-500" />
                </div>
                <h2 className="text-xl font-bold text-slate-800 mb-1">Upload DMS File List</h2>
                <p className="text-slate-500 text-sm mb-6">
                  Upload your Excel file containing file paths in Sheet 1.<br />
                  Supports <span className="font-semibold">File Name</span>, <span className="font-semibold">File List</span>, or <span className="font-semibold">Main File Path</span> columns.
                </p>

                <label className="block">
                  <span className="inline-flex items-center gap-2 px-5 py-2.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-sm font-medium cursor-pointer transition">
                    <Upload size={16} /> Browse File
                  </span>
                  <input
                    type="file"
                    accept=".xlsx,.xls"
                    onChange={(e) => setSelectedFile(e.target.files[0])}
                    className="hidden"
                  />
                </label>

                {selectedFile && (
                  <div className="mt-4 inline-flex items-center gap-2 bg-blue-50 text-blue-700 px-4 py-2 rounded-lg text-sm font-medium">
                    <FileText size={16} />
                    {selectedFile.name}
                    <button onClick={() => setSelectedFile(null)}><X size={14} /></button>
                  </div>
                )}
              </div>

              {/* Action buttons */}
              <div className="grid grid-cols-2 gap-4">
                <button
                  onClick={handleSmartScan}
                  disabled={isScanning || !selectedFile}
                  className="flex items-center justify-center gap-2 py-3.5 rounded-xl font-semibold transition-all
                    bg-amber-400 hover:bg-amber-500 text-amber-900 shadow-md disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  {isScanning
                    ? <><Loader2 size={18} className="animate-spin" /> Scanning...</>
                    : <><Zap size={18} /> Smart Discover</>}
                </button>

                <button
                  onClick={handleProcessFile}
                  disabled={isProcessing || !selectedFile}
                  className="flex items-center justify-center gap-2 py-3.5 rounded-xl font-semibold transition-all
                    bg-[#254BA0] hover:bg-[#1a3a7c] text-white shadow-md disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  {isProcessing
                    ? <><Loader2 size={18} className="animate-spin" /> {streamStatus || 'Processing...'}</>
                    : <><ChevronRight size={18} /> Process File</>}
                </button>
              </div>

              {/* Tip */}
              {ruleTabs.length === 0 && (
                <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 flex gap-3">
                  <AlertCircle size={20} className="text-amber-500 flex-shrink-0 mt-0.5" />
                  <div className="text-sm text-amber-800">
                    <strong>No rules loaded yet.</strong> Click <em>"Sync Master Sheet"</em> in the sidebar
                    to upload your Excel Master Sheet and auto-generate all mapping rules.
                    You can still process a file — the output columns will be blank until rules are loaded.
                  </div>
                </div>
              )}

              {/* Error Banner */}
              {errorMsg && (
                <div className="bg-red-50 border border-red-300 rounded-xl p-4 flex items-start gap-3">
                  <XCircle size={20} className="text-red-500 flex-shrink-0 mt-0.5" />
                  <div className="flex-1 text-sm text-red-800">{errorMsg}</div>
                  <button onClick={() => setErrorMsg('')} className="text-red-400 hover:text-red-600 flex-shrink-0">
                    <X size={16} />
                  </button>
                </div>
              )}
            </div>
          )}

          {/* ════════════════════════════════════════
              MASTER SHEET PREVIEW PAGE
          ════════════════════════════════════════ */}
          {page === 'master-preview' && masterPreview && (
            <div className="max-w-5xl mx-auto space-y-5">
              {/* Summary bar */}
              <div className="bg-white rounded-xl border shadow-sm p-5 flex items-center justify-between">
                <div>
                  <h2 className="text-lg font-bold text-slate-800">Master Sheet Preview</h2>
                  <p className="text-sm text-slate-500 mt-1">
                    Found <strong>{masterPreview.total_rules}</strong> rules across{' '}
                    <strong>{Object.keys(masterPreview.column_map || {}).length}</strong> categories.
                    Review before committing to database.
                  </p>
                </div>
                <div className="flex gap-3">
                  <button
                    onClick={() => { setPage('upload'); setMasterPreview(null); }}
                    className="px-4 py-2 rounded-lg border text-slate-600 hover:bg-slate-50 text-sm font-medium"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={handleMasterCommit}
                    disabled={isSyncing}
                    className="px-5 py-2 bg-green-600 hover:bg-green-700 text-white rounded-lg text-sm font-semibold flex items-center gap-2 shadow-sm disabled:opacity-50"
                  >
                    {isSyncing ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />}
                    Confirm & Save to DB
                  </button>
                </div>
              </div>

              {/* Column mapping display */}
              <div className="bg-white rounded-xl border shadow-sm p-5">
                <h3 className="font-semibold text-slate-700 mb-3 flex items-center gap-2">
                  <ChevronRight size={16} /> Detected Column Mapping
                </h3>
                <div className="flex flex-wrap gap-3">
                  {Object.entries(masterPreview.column_map || {}).map(([orig, cat]) => (
                    <div key={orig} className="flex items-center gap-2 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-sm">
                      <span className="font-mono text-blue-700">{orig}</span>
                      <ChevronRight size={14} className="text-slate-400" />
                      <span className="font-semibold text-slate-800">{cat}</span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Warnings */}
              {masterWarnings.length > 0 && (
                <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 space-y-1">
                  <div className="font-semibold text-amber-800 text-sm mb-1">⚠️ Warnings</div>
                  {masterWarnings.map((w, i) => (
                    <div key={i} className="text-xs text-amber-700">{w}</div>
                  ))}
                </div>
              )}

              {/* Rules preview table */}
              <div className="bg-white rounded-xl border shadow-sm overflow-hidden">
                <div className="px-5 py-3 border-b border-slate-100 flex items-center justify-between">
                  <span className="font-semibold text-slate-700 text-sm">Rules Preview ({masterPreview.preview?.length})</span>
                </div>
                <div className="overflow-auto max-h-96">
                  <table className="min-w-full text-sm">
                    <thead className="bg-slate-50 text-slate-600 sticky top-0">
                      <tr>
                        <th className="px-4 py-3 text-left font-semibold">Source Column</th>
                        <th className="px-4 py-3 text-left font-semibold">Category</th>
                        <th className="px-4 py-3 text-left font-semibold">Keyword</th>
                        <th className="px-4 py-3 text-left font-semibold">Output Value</th>
                        <th className="px-4 py-3 text-left font-semibold">Match Mode</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {masterPreview.preview?.map((r, i) => (
                        <tr key={i} className="hover:bg-blue-50/30">
                          <td className="px-4 py-2.5 text-slate-500 font-mono text-xs">{r.original_header}</td>
                          <td className="px-4 py-2.5 font-semibold text-slate-800">{r.category}</td>
                          <td className="px-4 py-2.5 font-mono text-blue-700">{r.keyword}</td>
                          <td className="px-4 py-2.5 text-slate-700">{r.mapped_value}</td>
                          <td className="px-4 py-2.5"><span className={badge(r.match_mode)}>{r.match_mode}</span></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* ════════════════════════════════════════
              SMART DISCOVERY PAGE
          ════════════════════════════════════════ */}
          {page === 'discovery' && (
            <div className="max-w-5xl mx-auto space-y-5">
              {/* Header */}
              <div className="bg-white rounded-xl border shadow-sm p-5 flex items-center justify-between">
                <div>
                  <h2 className="text-lg font-bold text-slate-800 flex items-center gap-2">
                    <Zap size={20} className="text-amber-500" /> Smart Token Discovery
                  </h2>
                  <p className="text-sm text-slate-500 mt-1">
                    {discoveredTokens.length} unknown tokens found •{' '}
                    <strong className="text-green-700">{highConfCount} high-confidence suggestions</strong> (≥80%)
                  </p>
                </div>
                <div className="flex gap-3">
                  <button
                    onClick={() => { setPage('upload'); setDiscoveredTokens([]); }}
                    className="px-4 py-2 rounded-lg border text-slate-600 hover:bg-slate-50 text-sm font-medium"
                  >
                    ← Back
                  </button>
                  {highConfCount > 0 && (
                    <button
                      onClick={handleAcceptAll}
                      className="px-5 py-2 bg-green-600 hover:bg-green-700 text-white rounded-lg text-sm font-semibold flex items-center gap-2 shadow-sm"
                    >
                      <CheckCircle2 size={16} /> Accept All ≥80% ({highConfCount})
                    </button>
                  )}
                </div>
              </div>

              {/* Token cards */}
              {discoveredTokens.length === 0 ? (
                <div className="bg-white rounded-xl border p-12 text-center text-slate-400">
                  <CheckCircle2 size={48} className="mx-auto mb-3 text-green-400 opacity-60" />
                  <p>All tokens have been mapped or ignored.</p>
                  <button
                    onClick={() => setPage('upload')}
                    className="mt-4 px-5 py-2 bg-[#254BA0] text-white rounded-lg text-sm font-semibold hover:bg-blue-800"
                  >
                    Process File
                  </button>
                </div>
              ) : (
                <div className="bg-white rounded-xl border shadow-sm overflow-hidden">
                  <table className="min-w-full text-sm">
                    <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                      <tr>
                        <th className="px-5 py-3 text-left font-semibold">Unknown Token</th>
                        <th className="px-5 py-3 text-left font-semibold">Auto-Suggestion</th>
                        <th className="px-5 py-3 text-left font-semibold">Confidence</th>
                        <th className="px-5 py-3 text-left font-semibold">Override</th>
                        <th className="px-5 py-3 text-right font-semibold">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {discoveredTokens.map((item) => {
                        const sugg = item.suggestion;
                        const edit = tokenEdits[item.token] || {};
                        return (
                          <tr key={item.token} className="hover:bg-slate-50">
                            {/* Token */}
                            <td className="px-5 py-3">
                              <span className="font-mono font-bold text-[#254BA0]">{item.token}</span>
                              <div className="text-xs text-slate-400 mt-0.5">×{item.frequency} occurrences</div>
                            </td>
                            {/* Suggestion */}
                            <td className="px-5 py-3">
                              {sugg ? (
                                <div className="text-sm">
                                  <div className="font-semibold text-slate-800">{sugg.mapped_value}</div>
                                  <div className="text-xs text-slate-500">→ {sugg.category}</div>
                                </div>
                              ) : (
                                <span className="text-xs text-slate-400 italic">No suggestion — manual entry needed</span>
                              )}
                            </td>
                            {/* Confidence */}
                            <td className="px-5 py-3">
                              {sugg ? (
                                <span className={`text-xs font-bold px-2.5 py-1 rounded-full border ${confidenceColor(sugg.confidence)}`}>
                                  {sugg.confidence}%
                                </span>
                              ) : (
                                <span className="text-xs text-slate-300">—</span>
                              )}
                            </td>
                            {/* Manual override */}
                            <td className="px-5 py-3">
                              <div className="flex gap-2">
                                <input
                                  list="cat-options"
                                  placeholder={sugg?.category || 'Category...'}
                                  value={edit.category || ''}
                                  onChange={e => setTokenEdits(prev => ({ ...prev, [item.token]: { ...prev[item.token], category: e.target.value } }))}
                                  className="w-28 border border-slate-200 rounded px-2 py-1 text-xs focus:outline-none focus:border-blue-400"
                                />
                                <input
                                  type="text"
                                  placeholder={sugg?.mapped_value || 'Output value...'}
                                  value={edit.mapped_value || ''}
                                  onChange={e => setTokenEdits(prev => ({ ...prev, [item.token]: { ...prev[item.token], mapped_value: e.target.value } }))}
                                  className="w-32 border border-slate-200 rounded px-2 py-1 text-xs focus:outline-none focus:border-blue-400"
                                />
                                <datalist id="cat-options">
                                  {ruleTabs.map(t => <option key={t} value={t} />)}
                                  {['Module','Assembly_Line','Product','Customer','Document_Type'].map(c => <option key={c} value={c} />)}
                                </datalist>
                              </div>
                            </td>
                            {/* Actions */}
                            <td className="px-5 py-3 text-right space-x-2 whitespace-nowrap">
                              <button
                                onClick={() => handleIgnoreToken(item.token)}
                                className="text-slate-400 hover:text-red-500 transition p-1 rounded"
                                title="Permanently ignore"
                              >
                                <XCircle size={16} />
                              </button>
                              <button
                                onClick={() => handleAcceptSuggestion(item)}
                                disabled={!sugg && !edit.category}
                                className="bg-green-600 hover:bg-green-700 text-white text-xs font-semibold px-3 py-1.5 rounded-lg transition disabled:opacity-30 disabled:cursor-not-allowed"
                              >
                                <Check size={13} className="inline mr-1" />Save
                              </button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              {/* Done button */}
              {discoveredTokens.length > 0 && (
                <div className="text-right">
                  <button
                    onClick={handleProcessFile}
                    disabled={isProcessing}
                    className="px-6 py-3 bg-[#254BA0] hover:bg-[#1a3a7c] text-white rounded-xl font-semibold text-sm shadow-md transition disabled:opacity-50"
                  >
                    {isProcessing ? <><Loader2 size={16} className="animate-spin inline mr-2" />Processing...</> : 'Done — Process File →'}
                  </button>
                </div>
              )}
            </div>
          )}

          {/* ════════════════════════════════════════
              FILES PAGE
          ════════════════════════════════════════ */}
          {page === 'files' && (
            <div className="space-y-5">
              {/* Stats */}
              {stats && (
                <div className="grid grid-cols-4 gap-4">
                  <StatCard icon={FileText}     label="Total Files"     value={stats.total}                          color="bg-slate-500" />
                  <StatCard icon={CheckCircle2} label="Mapped (any col)" value={`${stats.mapped} (${stats.pct_mapped}%)`} color="bg-green-500" />
                  <StatCard icon={TrendingUp}   label="Fully Mapped"    value={`${stats.fully_mapped ?? 0} (${stats.pct_fully ?? 0}%)`}  color="bg-blue-500" />
                  <StatCard icon={FileX}        label="Unmapped"        value={stats.unmapped}                       color="bg-red-500" />
                </div>
              )}

              {/* Data table */}
              <div className="bg-white rounded-xl border shadow-sm overflow-hidden">
                {processedData ? (
                  <>
                    <div className="px-5 py-3 border-b border-slate-100 flex justify-between items-center bg-slate-50">
                      <span className="text-sm font-medium text-slate-600 flex items-center gap-2">
                        {isProcessing && <Loader2 size={16} className="animate-spin text-[#254BA0]" />}
                        {streamStatus ? streamStatus : "Live Preview (Last 100 rows). Download for full dataset."}
                      </span>
                      {downloadLink && (
                        <a
                          href={downloadLink}
                          download="DMS_Mapped_Output.xlsx"
                          className="flex items-center gap-2 px-4 py-2 bg-green-600 hover:bg-green-700 text-white text-sm font-bold rounded-lg shadow-sm transition"
                        >
                          <Download size={15} /> Download Excel
                        </a>
                      )}
                    </div>
                    <div className="overflow-auto max-h-[70vh]">
                      <table className="min-w-full text-xs">
                        <thead className="bg-[#254BA0] text-white sticky top-0">
                          <tr>
                            {Object.keys(processedData[0] || {}).map(k => (
                              <th key={k} className={`px-4 py-3 text-left font-semibold whitespace-nowrap ${targetCols.includes(k) ? 'bg-blue-600' : ''}`}>
                                {k}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {processedData.map((row, i) => (
                            <tr key={i} className="hover:bg-blue-50/40 transition-colors">
                              {Object.entries(row).map(([k, v], j) => (
                                <td key={j} className={`px-4 py-2.5 text-slate-700 ${v && targetCols.includes(k) ? 'text-green-700 font-medium' : ''}`}>
                                  {String(v)}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                ) : (
                  <div className="p-16 text-center text-slate-400">
                    <FileText size={48} className="mx-auto mb-4 opacity-30" />
                    <p>No data processed yet.</p>
                    <button
                      onClick={() => setPage('upload')}
                      className="mt-4 px-5 py-2 bg-[#254BA0] text-white rounded-lg text-sm font-semibold hover:bg-blue-800"
                    >
                      Go to Upload
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* ════════════════════════════════════════
              RULES ENGINE PAGE
          ════════════════════════════════════════ */}
          {page === 'rules' && (
            <div className="space-y-5">
              {/* Tabs */}
              <div className="bg-white rounded-xl border shadow-sm overflow-hidden">
                <div className="flex items-center justify-between px-5 py-3 border-b border-slate-100 bg-slate-50">
                  <div className="flex gap-1 overflow-x-auto">
                    {ruleTabs.length === 0
                      ? <span className="text-sm text-slate-400 italic py-1">No rules yet. Sync a Master Sheet.</span>
                      : ruleTabs.map(tab => (
                        <button
                          key={tab}
                          onClick={() => setActiveTab(tab)}
                          className={`px-4 py-1.5 rounded-lg text-sm font-medium whitespace-nowrap transition
                            ${activeTab === tab
                              ? 'bg-[#254BA0] text-white shadow-sm'
                              : 'text-slate-600 hover:bg-slate-200'}`}
                        >
                          {tab}
                        </button>
                      ))}
                  </div>
                  <button
                    onClick={() => setShowAddModal(true)}
                    disabled={!activeTab}
                    className="flex items-center gap-1.5 px-3 py-1.5 bg-[#254BA0] text-white rounded-lg text-sm font-medium hover:bg-blue-800 transition disabled:opacity-40 ml-4 flex-shrink-0"
                  >
                    <Plus size={14} /> Add Rule
                  </button>
                </div>

                {/* Rules table */}
                <div className="overflow-auto max-h-[70vh]">
                  <table className="min-w-full text-sm">
                    <thead className="bg-slate-50 text-slate-600 border-b border-slate-200 sticky top-0">
                      <tr>
                        <th className="px-5 py-3 text-left font-semibold">Keyword</th>
                        <th className="px-5 py-3 text-left font-semibold">Output Value</th>
                        <th className="px-5 py-3 text-left font-semibold">Match Mode</th>
                        <th className="px-5 py-3 text-left font-semibold">Priority</th>
                        <th className="px-5 py-3 text-left font-semibold">Scope</th>
                        <th className="px-5 py-3 text-right font-semibold">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {rules.length === 0
                        ? (
                          <tr><td colSpan={6} className="px-5 py-10 text-center text-slate-400 text-sm">
                            No rules in this category.
                          </td></tr>
                        )
                        : rules.map(rule => (
                          <tr key={rule.id} className="hover:bg-slate-50 group">
                            {editingRule === rule.id
                              ? (
                                // ── Inline Edit Row ──
                                <>
                                  <td className="px-5 py-2">
                                    <input defaultValue={rule.keyword} id={`kw-${rule.id}`}
                                      className="border border-blue-300 rounded px-2 py-1 text-sm w-full" />
                                  </td>
                                  <td className="px-5 py-2">
                                    <input defaultValue={rule.mapped_value} id={`mv-${rule.id}`}
                                      className="border border-blue-300 rounded px-2 py-1 text-sm w-full" />
                                  </td>
                                  <td className="px-5 py-2">
                                    <select defaultValue={rule.match_mode || 'auto'} id={`mm-${rule.id}`}
                                      className="border border-blue-300 rounded px-2 py-1 text-sm">
                                      {['auto','strict','loose','regex','combo'].map(m => (
                                        <option key={m} value={m}>{m}</option>
                                      ))}
                                    </select>
                                  </td>
                                  <td className="px-5 py-2">
                                    <input type="number" defaultValue={rule.priority || 0} id={`pr-${rule.id}`}
                                      className="border border-blue-300 rounded px-2 py-1 text-sm w-20" />
                                  </td>
                                  <td className="px-5 py-2">
                                    <input defaultValue={rule.unit_scope || 'ALL'} id={`sc-${rule.id}`}
                                      className="border border-blue-300 rounded px-2 py-1 text-sm w-24" />
                                  </td>
                                  <td className="px-5 py-2 text-right space-x-2">
                                    <button
                                      onClick={() => handleUpdateRule(rule.id, {
                                        keyword: document.getElementById(`kw-${rule.id}`).value,
                                        mapped_value: document.getElementById(`mv-${rule.id}`).value,
                                        match_mode: document.getElementById(`mm-${rule.id}`).value,
                                        priority: parseInt(document.getElementById(`pr-${rule.id}`).value),
                                        unit_scope: document.getElementById(`sc-${rule.id}`).value,
                                      })}
                                      className="text-green-600 hover:text-green-800 font-medium text-xs"
                                    >
                                      ✓ Save
                                    </button>
                                    <button onClick={() => setEditingRule(null)} className="text-slate-400 text-xs">Cancel</button>
                                  </td>
                                </>
                              )
                              : (
                                // ── Normal Row ──
                                <>
                                  <td className="px-5 py-3 font-mono text-blue-700 text-sm">{rule.keyword}</td>
                                  <td className="px-5 py-3 font-medium text-slate-800">{rule.mapped_value}</td>
                                  <td className="px-5 py-3"><span className={badge(rule.match_mode || 'auto')}>{rule.match_mode || 'auto'}</span></td>
                                  <td className="px-5 py-3 text-slate-500 text-xs">{rule.priority || 0}</td>
                                  <td className="px-5 py-3 text-slate-500 text-xs">{rule.unit_scope || 'ALL'}</td>
                                  <td className="px-5 py-3 text-right space-x-3 opacity-0 group-hover:opacity-100 transition">
                                    <button onClick={() => setEditingRule(rule.id)} className="text-blue-500 hover:text-blue-700">
                                      <Edit3 size={14} />
                                    </button>
                                    <button onClick={() => handleDeleteRule(rule.id)} className="text-red-500 hover:text-red-700">
                                      <Trash2 size={14} />
                                    </button>
                                  </td>
                                </>
                              )}
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* ════════════════════════════════════════
              DASHBOARD PAGE
          ════════════════════════════════════════ */}
          {page === 'dashboard' && (
            <div className="space-y-6 max-w-4xl mx-auto">
              <div className="grid grid-cols-3 gap-4">
                <StatCard icon={Database}     label="Rule Categories" value={ruleTabs.length}    color="bg-blue-500" />
                <StatCard icon={Shield}       label="Total Files"     value={stats?.total || 0}  color="bg-slate-500" />
                <StatCard icon={TrendingUp}   label="% Mapped"        value={stats ? `${stats.pct_mapped}%` : '—'} color="bg-green-500" />
              </div>

              <div className="bg-white rounded-xl border shadow-sm p-6">
                <h2 className="font-bold text-slate-800 mb-4">Active Rule Categories</h2>
                {ruleTabs.length === 0
                  ? <p className="text-slate-400 text-sm">No rules loaded. Sync your Master Sheet.</p>
                  : (
                    <div className="flex flex-wrap gap-2">
                      {ruleTabs.map(tab => (
                        <span key={tab} className="bg-blue-50 text-blue-700 border border-blue-200 px-3 py-1.5 rounded-lg text-sm font-medium">
                          {tab}
                        </span>
                      ))}
                    </div>
                  )}
              </div>

              <div className="bg-white rounded-xl border shadow-sm p-6">
                <h2 className="font-bold text-slate-800 mb-3">Quick Actions</h2>
                <div className="grid grid-cols-2 gap-3">
                  <button onClick={() => setPage('upload')} className="flex items-center gap-3 p-4 border border-slate-200 rounded-xl hover:bg-slate-50 text-left transition">
                    <Upload size={20} className="text-blue-500" />
                    <div><div className="font-semibold text-sm text-slate-800">Process File List</div><div className="text-xs text-slate-500">Upload your DMS Excel</div></div>
                  </button>
                  <label htmlFor="masterDash" className="flex items-center gap-3 p-4 border border-slate-200 rounded-xl hover:bg-slate-50 text-left transition cursor-pointer">
                    <Database size={20} className="text-green-500" />
                    <div><div className="font-semibold text-sm text-slate-800">Sync Master Sheet</div><div className="text-xs text-slate-500">Update mapping rules</div></div>
                    <input id="masterDash" type="file" accept=".xlsx,.xls" onChange={handleMasterPreview} className="hidden" />
                  </label>
                </div>
              </div>
            </div>
          )}

        </main>
      </div>

      {/* ── ADD RULE MODAL ────────────────────────────────────────────────── */}
      {showAddModal && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-sm flex items-center justify-center z-50">
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-md overflow-hidden">
            <div className="px-6 py-4 border-b flex justify-between items-center">
              <h3 className="font-bold text-slate-800">Add Rule → <span className="text-blue-600">{activeTab}</span></h3>
              <button onClick={() => setShowAddModal(false)}><X size={20} className="text-slate-400" /></button>
            </div>
            <div className="p-6 space-y-4">
              <div>
                <label className="text-xs font-semibold text-slate-600 mb-1 block">Keyword (path contains...)</label>
                <input
                  value={newRule.keyword}
                  onChange={e => setNewRule(p => ({ ...p, keyword: e.target.value }))}
                  placeholder="e.g., cal, calibration record"
                  className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-400 focus:ring-1 focus:ring-blue-200"
                />
              </div>
              <div>
                <label className="text-xs font-semibold text-slate-600 mb-1 block">Output Value</label>
                <input
                  value={newRule.mapped_value}
                  onChange={e => setNewRule(p => ({ ...p, mapped_value: e.target.value }))}
                  placeholder="e.g., Calibration Line, MAINTENANCE"
                  className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-400 focus:ring-1 focus:ring-blue-200"
                />
              </div>
              <div>
                <label className="text-xs font-semibold text-slate-600 mb-1 block">Match Mode</label>
                <select
                  value={newRule.match_mode}
                  onChange={e => setNewRule(p => ({ ...p, match_mode: e.target.value }))}
                  className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-400"
                >
                  <option value="auto">auto (engine decides)</option>
                  <option value="strict">strict (token boundary — for short codes like CAL)</option>
                  <option value="loose">loose (substring — for long terms)</option>
                  <option value="regex">regex (raw regex pattern)</option>
                  <option value="combo">combo (post-process combiner)</option>
                </select>
                <p className="text-xs text-slate-400 mt-1.5">
                  <strong>auto</strong>: keywords &lt;5 chars → strict; ≥5 chars → loose
                </p>
              </div>
            </div>
            <div className="px-6 py-4 bg-slate-50 border-t flex justify-end gap-3">
              <button onClick={() => setShowAddModal(false)} className="px-4 py-2 text-sm text-slate-600 hover:bg-slate-100 rounded-lg transition">Cancel</button>
              <button onClick={handleAddRule} className="px-5 py-2 bg-[#254BA0] text-white text-sm rounded-lg hover:bg-blue-800 font-medium transition shadow-sm">
                Save Rule
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}