"""
XRPL Bot Web Dashboard
Run with: python dashboard.py
Then open: http://localhost:5000
"""

from flask import Flask, jsonify, render_template_string
import json, os, re
from datetime import datetime

app = Flask(__name__)

HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>XRPL Bot Dashboard</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: #0d1117; color: #e6edf3; font-family: 'Segoe UI', monospace; }
  header { background: #161b22; border-bottom: 1px solid #30363d; padding: 16px 32px; display: flex; align-items: center; gap: 16px; }
  header h1 { font-size: 1.2rem; font-weight: 600; color: #58a6ff; }
  .dot { width: 10px; height: 10px; border-radius: 50%; background: #3fb950; box-shadow: 0 0 8px #3fb950; animation: pulse 2s infinite; }
  @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:0.4} }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; padding: 24px 32px; }
  .card { background: #161b22; border: 1px solid #30363d; border-radius: 10px; padding: 20px; }
  .card .label { font-size: 0.75rem; color: #8b949e; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 6px; }
  .card .value { font-size: 1.6rem; font-weight: 700; }
  .card .sub   { font-size: 0.8rem; color: #8b949e; margin-top: 4px; }
  .green  { color: #3fb950; }
  .red    { color: #f85149; }
  .blue   { color: #58a6ff; }
  .yellow { color: #d29922; }
  .section { padding: 0 32px 24px; }
  .section h2 { font-size: 0.85rem; color: #8b949e; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 12px; border-bottom: 1px solid #21262d; padding-bottom: 8px; }
  table { width: 100%; border-collapse: collapse; font-size: 0.85rem; }
  th { text-align: left; padding: 8px 12px; color: #8b949e; font-weight: 500; border-bottom: 1px solid #21262d; }
  td { padding: 8px 12px; border-bottom: 1px solid #161b22; }
  tr:hover td { background: #1c2128; }
  .badge { display: inline-block; padding: 2px 8px; border-radius: 12px; font-size: 0.72rem; font-weight: 600; }
  .badge-buy  { background: #0d4a1e; color: #3fb950; }
  .badge-sell { background: #4a0d0d; color: #f85149; }
  .badge-hold { background: #2d2a1e; color: #d29922; }
  .log-box { background: #0d1117; border: 1px solid #21262d; border-radius: 8px; padding: 16px; font-size: 0.78rem; font-family: monospace; height: 280px; overflow-y: auto; line-height: 1.6; }
  .log-box .ts  { color: #58a6ff; }
  .log-box .buy { color: #3fb950; }
  .log-box .sell{ color: #f85149; }
  .log-box .warn{ color: #d29922; }
  .bar-wrap { background: #21262d; border-radius: 4px; height: 8px; margin-top: 8px; }
  .bar { height: 8px; border-radius: 4px; transition: width 0.5s; }
  footer { text-align: center; padding: 16px; color: #30363d; font-size: 0.75rem; }
</style>
</head>
<body>
<header>
  <div class="dot" id="statusDot"></div>
  <h1>⚡ XRPL Market-Making Bot</h1>
  <span style="color:#8b949e;font-size:0.8rem;margin-left:auto" id="lastUpdate">–</span>
</header>

<div class="grid">
  <div class="card">
    <div class="label">XRP Balance</div>
    <div class="value blue" id="balance">–</div>
    <div class="sub" id="balanceSub">–</div>
  </div>
  <div class="card">
    <div class="label">P&amp;L (session)</div>
    <div class="value" id="pnl">–</div>
    <div class="sub" id="pnlPct">–</div>
  </div>
  <div class="card">
    <div class="label">Current Pair</div>
    <div class="value yellow" id="pair">–</div>
    <div class="sub" id="midPrice">–</div>
  </div>
  <div class="card">
    <div class="label">Total Cycles</div>
    <div class="value" id="cycles">–</div>
    <div class="sub" id="openOrders">–</div>
  </div>
  <div class="card">
    <div class="label">RSI</div>
    <div class="value" id="rsi">–</div>
    <div class="sub" id="rsiLabel">–</div>
    <div class="bar-wrap"><div class="bar" id="rsiBar" style="width:50%;background:#58a6ff"></div></div>
  </div>
  <div class="card">
    <div class="label">Signal</div>
    <div class="value" id="signal">–</div>
    <div class="sub" id="spread">–</div>
  </div>
  <div class="card">
    <div class="label">Trailing Stop</div>
    <div class="value" id="trailStop">–</div>
    <div class="sub" id="trailEntry">–</div>
  </div>
  <div class="card">
    <div class="label">Take Profit</div>
    <div class="value" id="takeProfit">–</div>
    <div class="sub" id="takeProfitEntry">–</div>
  </div>
</div>

<div class="section">
  <h2>Recent Trades</h2>
  <table>
    <thead><tr><th>Time</th><th>Type</th><th>Price</th><th>Size (XRP)</th><th>P&amp;L</th></tr></thead>
    <tbody id="tradeTable"><tr><td colspan="5" style="color:#8b949e;text-align:center">No trades yet</td></tr></tbody>
  </table>
</div>

<div class="section">
  <h2>Live Log</h2>
  <div class="log-box" id="logBox">Waiting for bot activity...</div>
</div>

<footer>Auto-refreshes every 5 seconds · XRPL Bot Dashboard</footer>

<script>
async function refresh() {
  try {
    const r = await fetch('/api/status');
    const d = await r.json();

    document.getElementById('lastUpdate').textContent = 'Updated: ' + new Date().toLocaleTimeString();

    // Balance
    document.getElementById('balance').textContent = d.balance ? d.balance.toFixed(4) + ' XRP' : '–';
    const pnl = d.pnl ?? 0;
    const pnlEl = document.getElementById('pnl');
    pnlEl.textContent = (pnl >= 0 ? '+' : '') + pnl.toFixed(4) + ' XRP';
    pnlEl.className = 'value ' + (pnl >= 0 ? 'green' : 'red');
    document.getElementById('pnlPct').textContent = d.pnl_pct ? (d.pnl_pct >= 0 ? '+' : '') + d.pnl_pct.toFixed(2) + '%' : '–';
    document.getElementById('balanceSub').textContent = 'Started: ' + (d.start_balance ?? '–') + ' XRP';

    // Pair
    document.getElementById('pair').textContent = d.pair ?? '–';
    document.getElementById('midPrice').textContent = d.mid_price ? '1 XRP = ' + d.mid_price.toFixed(6) : '–';

    // Cycles
    document.getElementById('cycles').textContent = d.cycle ?? '–';
    document.getElementById('openOrders').textContent = (d.open_orders ?? 0) + ' open orders';

    // RSI
    const rsi = d.rsi;
    document.getElementById('rsi').textContent = rsi !== null && rsi !== undefined ? rsi.toFixed(1) : '–';
    const rsiEl = document.getElementById('rsi');
    rsiEl.className = 'value ' + (rsi < 30 ? 'green' : rsi > 70 ? 'red' : 'blue');
    document.getElementById('rsiLabel').textContent = rsi < 30 ? 'Oversold' : rsi > 70 ? 'Overbought' : 'Neutral';
    document.getElementById('rsiBar').style.width = (rsi ?? 50) + '%';
    document.getElementById('rsiBar').style.background = rsi < 30 ? '#3fb950' : rsi > 70 ? '#f85149' : '#58a6ff';

    // Signal
    const sig = d.signal ?? 'HOLD';
    document.getElementById('signal').textContent = sig;
    document.getElementById('signal').className = 'value ' + (sig === 'BUY' ? 'green' : sig === 'SELL' ? 'red' : 'yellow');
    document.getElementById('spread').textContent = d.spread ? 'Spread: ' + (d.spread * 100).toFixed(2) + '%' : '–';

    // Trailing stop
    document.getElementById('trailStop').textContent = d.trail_stop ? d.trail_stop.toFixed(6) : 'No position';
    document.getElementById('trailEntry').textContent = d.trail_entry ? 'Entry: ' + d.trail_entry.toFixed(6) : '–';

    // Take profit
    document.getElementById('takeProfit').textContent = d.take_profit ? d.take_profit.toFixed(6) : 'No position';
    document.getElementById('takeProfitEntry').textContent = d.take_profit_entry ? 'Entry: ' + d.take_profit_entry.toFixed(6) : '–';

    // Trade table
    const trades = d.trades ?? [];
    const tbody = document.getElementById('tradeTable');
    if (trades.length) {
      tbody.innerHTML = trades.slice(-20).reverse().map(t => `
        <tr>
          <td>${t.time}</td>
          <td><span class="badge badge-${t.type.toLowerCase()}">${t.type}</span></td>
          <td>${t.price}</td>
          <td>${t.size}</td>
          <td class="${(parseFloat(t.pnl) >= 0) ? 'green' : 'red'}">${t.pnl}</td>
        </tr>`).join('');
    }

    // Log
    const logs = d.logs ?? [];
    const logBox = document.getElementById('logBox');
    logBox.innerHTML = logs.slice(-60).reverse().map(l => {
      let cls = '';
      if (l.includes('BUY')) cls = 'buy';
      else if (l.includes('SELL')) cls = 'sell';
      else if (l.includes('WARN') || l.includes('stop') || l.includes('loss')) cls = 'warn';
      const parts = l.match(/^\[(\d+:\d+:\d+)\] (.*)$/);
      if (parts) return `<div><span class="ts">[${parts[1]}]</span> <span class="${cls}">${parts[2]}</span></div>`;
      return `<div class="${cls}">${l}</div>`;
    }).join('');

  } catch(e) {
    document.getElementById('lastUpdate').textContent = 'Bot offline';
    document.getElementById('statusDot').style.background = '#f85149';
  }
}

refresh();
setInterval(refresh, 5000);
</script>
</body>
</html>
"""

# ── State file the bot writes to ─────────────────────────────────────────────
STATE_FILE = "bot_state.json"
LOG_FILE   = "pnl_log.txt"

@app.route("/")
def index():
    return render_template_string(HTML)

@app.route("/api/status")
def status():
    state = {}
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE) as f:
                state = json.load(f)
        except Exception:
            pass

    # Parse recent log lines
    logs = []
    if os.path.exists(LOG_FILE):
        try:
            with open(LOG_FILE) as f:
                logs = [l.strip() for l in f.readlines()[-60:] if l.strip()]
        except Exception:
            pass

    state["logs"] = logs
    return jsonify(state)

if __name__ == "__main__":
    print("\n🌐 Dashboard running at http://localhost:5000\n")
    app.run(debug=False, port=5000)