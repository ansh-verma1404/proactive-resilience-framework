import html
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

from dashboard_data import get_dashboard_snapshot
from prometheus_collector import build_grafana_links, collect_failure_peaks
from services_config import get_service_config, list_services


HOST = "127.0.0.1"
PORT = 8008


def format_value(value):
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def render_metric_card(label, value, detail, accent):
    return f"""
    <article class="metric-card">
      <div class="metric-top">
        <span class="metric-label">{html.escape(label)}</span>
        <span class="metric-accent {accent}"></span>
      </div>
      <div class="metric-value">{html.escape(format_value(value))}</div>
      <div class="metric-detail">{html.escape(detail)}</div>
    </article>
    """


def render_sparkline(values, stroke, fill_id):
    numeric_values = [float(v) for v in values if v is not None]
    if not numeric_values:
        numeric_values = [0, 0, 0, 0]

    width = 320
    height = 96
    padding = 8
    min_v = min(numeric_values)
    max_v = max(numeric_values)
    spread = max(max_v - min_v, 1)

    points = []
    for idx, value in enumerate(numeric_values):
        x = padding + (idx * ((width - padding * 2) / max(len(numeric_values) - 1, 1)))
        y = height - padding - (((value - min_v) / spread) * (height - padding * 2))
        points.append((x, y))

    line_points = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
    area_points = (
        f"{padding:.2f},{height - padding:.2f} "
        + line_points
        + f" {width - padding:.2f},{height - padding:.2f}"
    )

    return f"""
    <svg viewBox="0 0 {width} {height}" class="sparkline" preserveAspectRatio="none">
      <defs>
        <linearGradient id="{fill_id}" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stop-color="{stroke}" stop-opacity="0.40" />
          <stop offset="100%" stop-color="{stroke}" stop-opacity="0.02" />
        </linearGradient>
      </defs>
      <polygon points="{area_points}" fill="url(#{fill_id})"></polygon>
      <polyline points="{line_points}" fill="none" stroke="{stroke}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"></polyline>
    </svg>
    """


def render_signal_panel(snapshot):
    evaluations = snapshot["recent_evaluations"]
    mttr_values = [row.get("mttr_seconds", 0) for row in reversed(evaluations[-8:])]
    detection_values = [row.get("detection_latency", 0) for row in reversed(evaluations[-8:])]
    score_values = [row.get("resilience_score", 0) for row in reversed(evaluations[-8:])]

    return f"""
    <section class="panel signal-panel">
      <div class="panel-head">
        <div>
          <h2>Signal Traces</h2>
          <p>Recent resilience behavior across recovery speed, detection speed, and composite outcome.</p>
        </div>
        <div class="chip">Telemetry Loop</div>
      </div>
      <div class="signal-grid">
        <div class="signal-card">
          <div class="signal-label">MTTR</div>
          {render_sparkline(mttr_values, "#22c55e", "spark-mttr")}
        </div>
        <div class="signal-card">
          <div class="signal-label">Detection Latency</div>
          {render_sparkline(detection_values, "#38bdf8", "spark-detect")}
        </div>
        <div class="signal-card">
          <div class="signal-label">Resilience Score</div>
          {render_sparkline(score_values, "#f59e0b", "spark-score")}
        </div>
      </div>
    </section>
    """


def render_architecture_panel():
    return """
    <section class="panel architecture-panel">
      <div class="panel-head">
        <div>
          <h2>Closed-Loop Engine</h2>
          <p>The operational flow that makes the system proactive instead of reactive.</p>
        </div>
        <div class="chip alt">Control Plane</div>
      </div>
      <div class="pipeline">
        <div class="node"><span>01</span><strong>Observe</strong><em>Metrics, pod state, latency probes</em></div>
        <div class="connector"></div>
        <div class="node"><span>02</span><strong>Detect</strong><em>Rules plus anomaly model</em></div>
        <div class="connector"></div>
        <div class="node"><span>03</span><strong>Stabilize</strong><em>Debounce noisy incidents</em></div>
        <div class="connector"></div>
        <div class="node"><span>04</span><strong>Act</strong><em>Policy-driven remediation</em></div>
        <div class="connector"></div>
        <div class="node"><span>05</span><strong>Learn</strong><em>Recovery evidence and clustering</em></div>
      </div>
    </section>
    """


def render_cluster_bars(cluster_distribution):
    if not cluster_distribution:
        return '<div class="empty-state">No clustered incidents yet.</div>'

    max_value = max(cluster_distribution.values()) or 1
    bars = []
    for cluster_id, count in sorted(cluster_distribution.items()):
        width = max(10, int((count / max_value) * 100))
        bars.append(
            f"""
            <div class="bar-row">
              <div class="bar-label">Cluster {html.escape(cluster_id)}</div>
              <div class="bar-track">
                <div class="bar-fill" style="width: {width}%"></div>
              </div>
              <div class="bar-value">{count}</div>
            </div>
            """
        )
    return "".join(bars)


def render_proof_panel(summary):
    items = [
        ("Early Detection", f'{summary.get("avg_detection_latency_seconds", 0)} s average confirmation'),
        ("Automated Action", f'{summary.get("automation_success_rate", 0)} % execution success'),
        ("Recovery Speed", f'{summary.get("avg_mttr_seconds", 0)} s average MTTR'),
        ("Resilience Outcome", f'{summary.get("avg_resilience_score", 0)} average score'),
    ]
    return "".join(
        f"""
        <div class="proof-item">
          <div class="proof-title">{html.escape(title)}</div>
          <div class="proof-body">{html.escape(body)}</div>
        </div>
        """
        for title, body in items
    )


def render_grafana_panel():
    cards = []
    for service_name in list_services():
        service_config = get_service_config(service_name)
        links = build_grafana_links(service_config)
        peaks = collect_failure_peaks(service_config)
        cards.append(
            f"""
            <article class="grafana-card">
              <div class="grafana-name">{html.escape(service_name)}</div>
              <div class="grafana-peaks">
                <span>CPU peak: {format_value(peaks.get("cpu_peak", 0))}</span>
                <span>Memory peak: {format_value(peaks.get("memory_peak", 0))}</span>
                <span>Min ready: {format_value(peaks.get("min_ready_replicas", 0))}</span>
              </div>
              <div class="grafana-links">
                <a href="{html.escape(links['cpu'])}" target="_blank" rel="noreferrer">CPU</a>
                <a href="{html.escape(links['memory'])}" target="_blank" rel="noreferrer">Memory</a>
                <a href="{html.escape(links['restarts'])}" target="_blank" rel="noreferrer">Restarts</a>
                <a href="{html.escape(links['ready_replicas'])}" target="_blank" rel="noreferrer">Replicas</a>
              </div>
            </article>
            """
        )

    return f"""
    <section class="panel">
      <div class="panel-head">
        <div>
          <h2>Grafana Graph Deck</h2>
          <p>Direct Grafana Explore links for the Prometheus queries the brain uses. These are your visual proof of failure peaks and recovery.</p>
        </div>
        <div class="chip">Observability</div>
      </div>
      <div class="grafana-grid">
        {''.join(cards)}
      </div>
    </section>
    """


def render_table(title, subtitle, rows):
    if not rows:
        return f"""
        <section class="panel table-panel">
          <div class="panel-head">
            <div>
              <h2>{html.escape(title)}</h2>
              <p>{html.escape(subtitle)}</p>
            </div>
          </div>
          <div class="empty-state">No data available yet.</div>
        </section>
        """

    columns = list(rows[0].keys())
    header = "".join(f"<th>{html.escape(str(col))}</th>" for col in columns)
    body = []
    for row in rows:
        cells = "".join(
            f"<td>{html.escape(format_value(row.get(col)))}</td>" for col in columns
        )
        body.append(f"<tr>{cells}</tr>")

    return f"""
    <section class="panel table-panel">
      <div class="panel-head">
        <div>
          <h2>{html.escape(title)}</h2>
          <p>{html.escape(subtitle)}</p>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr>{header}</tr></thead>
          <tbody>{''.join(body)}</tbody>
        </table>
      </div>
    </section>
    """


def render_dashboard(snapshot):
    summary = snapshot["summary"]
    metric_cards = "".join(
        [
            render_metric_card(
                "Experiments Observed",
                summary["experiments_observed"],
                "Completed evaluation runs captured by the platform",
                "cyan",
            ),
            render_metric_card(
                "Avg Detection Latency",
                f'{summary["avg_detection_latency_seconds"]} s',
                "How quickly anomalous behavior is confirmed",
                "blue",
            ),
            render_metric_card(
                "Avg MTTR",
                f'{summary["avg_mttr_seconds"]} s',
                "Mean time to recovery after incident confirmation",
                "green",
            ),
            render_metric_card(
                "Automation Success",
                f'{summary["automation_success_rate"]} %',
                "Fraction of runs where remediation actually executed",
                "amber",
            ),
            render_metric_card(
                "Avg Resilience Score",
                summary["avg_resilience_score"],
                "Composite outcome across detection, response, and recovery",
                "magenta",
            ),
        ]
    )

    return f"""
    <!doctype html>
    <html>
    <head>
      <meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <title>Proactive Resilience Command Center</title>
      <style>
        :root {{
          --bg: #07111f;
          --bg-2: #0b1729;
          --panel: rgba(10, 21, 39, 0.84);
          --panel-2: rgba(14, 28, 48, 0.92);
          --ink: #e6f0ff;
          --muted: #8ea5c6;
          --line: rgba(148, 163, 184, 0.16);
          --cyan: #38bdf8;
          --blue: #60a5fa;
          --green: #22c55e;
          --amber: #f59e0b;
          --magenta: #f472b6;
          --teal: #14b8a6;
          --shadow: 0 20px 50px rgba(2, 8, 23, 0.45);
        }}
        * {{ box-sizing: border-box; }}
        body {{
          margin: 0;
          font-family: Georgia, "Times New Roman", serif;
          color: var(--ink);
          background:
            radial-gradient(circle at 0% 0%, rgba(20,184,166,0.16), transparent 22%),
            radial-gradient(circle at 100% 0%, rgba(56,189,248,0.14), transparent 20%),
            linear-gradient(180deg, var(--bg) 0%, var(--bg-2) 100%);
          position: relative;
        }}
        body::before {{
          content: "";
          position: fixed;
          inset: 0;
          pointer-events: none;
          background-image:
            linear-gradient(rgba(148,163,184,0.05) 1px, transparent 1px),
            linear-gradient(90deg, rgba(148,163,184,0.05) 1px, transparent 1px);
          background-size: 34px 34px;
          mask-image: radial-gradient(circle at center, black 40%, transparent 85%);
        }}
        .page {{
          max-width: 1400px;
          margin: 0 auto;
          padding: 28px 18px 64px;
        }}
        .hero {{
          position: relative;
          overflow: hidden;
          border: 1px solid var(--line);
          border-radius: 30px;
          padding: 32px;
          background:
            linear-gradient(135deg, rgba(7,17,31,.98), rgba(12,34,58,.96));
          box-shadow: var(--shadow);
        }}
        .hero::before {{
          content: "";
          position: absolute;
          inset: 0;
          background: linear-gradient(90deg, transparent, rgba(56,189,248,.08), transparent);
          transform: translateX(-100%);
          animation: scan 10s linear infinite;
        }}
        .hero::after {{
          content: "";
          position: absolute;
          top: -40px;
          right: -60px;
          width: 320px;
          height: 320px;
          border-radius: 50%;
          background: radial-gradient(circle, rgba(20,184,166,.24), transparent 70%);
        }}
        .eyebrow {{
          color: #99f6e4;
          font-size: .82rem;
          letter-spacing: .14em;
          text-transform: uppercase;
        }}
        h1 {{
          margin: 10px 0 12px;
          font-size: clamp(2.6rem, 5vw, 5rem);
          line-height: .95;
          max-width: 980px;
        }}
        .hero-copy {{
          max-width: 760px;
          color: #c9daf5;
          font-size: 1.08rem;
          line-height: 1.6;
        }}
        .hero-strip {{
          display: grid;
          grid-template-columns: 1.35fr .9fr;
          gap: 18px;
          margin-top: 22px;
        }}
        .hero-box {{
          border: 1px solid rgba(148,163,184,.14);
          border-radius: 20px;
          padding: 18px;
          background: rgba(8,18,34,.58);
          backdrop-filter: blur(10px);
        }}
        .hero-box h3 {{
          margin: 0 0 10px;
          font-size: 1rem;
        }}
        .hero-box p, .hero-box li {{
          color: #c8d5ea;
          margin: 0;
          font-size: .95rem;
          line-height: 1.55;
        }}
        .hero-box ul {{
          margin: 0;
          padding-left: 18px;
        }}
        .chip {{
          align-self: start;
          border-radius: 999px;
          border: 1px solid rgba(56,189,248,.26);
          color: #bfe9ff;
          background: rgba(56,189,248,.08);
          padding: 8px 12px;
          font-size: .74rem;
          text-transform: uppercase;
          letter-spacing: .09em;
        }}
        .chip.alt {{
          border-color: rgba(20,184,166,.26);
          color: #b6f5e7;
          background: rgba(20,184,166,.08);
        }}
        .metrics-grid {{
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
          gap: 16px;
          margin: 22px 0;
        }}
        .metric-card {{
          border-radius: 22px;
          padding: 20px;
          border: 1px solid var(--line);
          background: linear-gradient(180deg, rgba(9,20,39,.96), rgba(12,28,48,.78));
          box-shadow: var(--shadow);
          min-height: 165px;
        }}
        .metric-top {{
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 10px;
        }}
        .metric-label {{
          color: var(--muted);
          font-size: .84rem;
          text-transform: uppercase;
          letter-spacing: .08em;
        }}
        .metric-accent {{
          width: 12px;
          height: 12px;
          border-radius: 50%;
          box-shadow: 0 0 18px currentColor;
        }}
        .metric-accent.cyan {{ color: var(--cyan); background: var(--cyan); }}
        .metric-accent.blue {{ color: var(--blue); background: var(--blue); }}
        .metric-accent.green {{ color: var(--green); background: var(--green); }}
        .metric-accent.amber {{ color: var(--amber); background: var(--amber); }}
        .metric-accent.magenta {{ color: var(--magenta); background: var(--magenta); }}
        .metric-value {{
          margin-top: 12px;
          font-size: 2.2rem;
          font-weight: 700;
          line-height: 1;
        }}
        .metric-detail {{
          margin-top: 12px;
          color: var(--muted);
          font-size: .95rem;
          line-height: 1.5;
        }}
        .proof-panel {{
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
          gap: 14px;
          margin-bottom: 18px;
        }}
        .proof-item {{
          border-radius: 20px;
          padding: 18px;
          background: linear-gradient(180deg, rgba(8,18,34,.98), rgba(12,34,58,.86));
          box-shadow: var(--shadow);
          border: 1px solid var(--line);
        }}
        .proof-title {{
          color: var(--muted);
          font-size: .82rem;
          text-transform: uppercase;
          letter-spacing: .08em;
        }}
        .proof-body {{
          margin-top: 10px;
          font-size: 1.2rem;
          line-height: 1.35;
        }}
        .panel {{
          border-radius: 24px;
          border: 1px solid var(--line);
          background: linear-gradient(180deg, rgba(9,20,39,.95), rgba(12,28,48,.82));
          box-shadow: var(--shadow);
          padding: 20px;
        }}
        .panel-head {{
          display: flex;
          align-items: start;
          justify-content: space-between;
          gap: 12px;
          margin-bottom: 14px;
        }}
        .panel h2 {{
          margin: 0;
          font-size: 1.35rem;
        }}
        .panel p {{
          margin: 6px 0 0;
          color: var(--muted);
          line-height: 1.45;
        }}
        .signal-grid {{
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
          gap: 14px;
        }}
        .grafana-grid {{
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
          gap: 14px;
        }}
        .grafana-card {{
          border-radius: 18px;
          border: 1px solid var(--line);
          padding: 16px;
          background: linear-gradient(180deg, rgba(7,17,31,.88), rgba(12,28,48,.68));
        }}
        .grafana-name {{
          font-size: 1rem;
          font-weight: 700;
          margin-bottom: 10px;
        }}
        .grafana-peaks {{
          display: grid;
          gap: 6px;
          color: var(--muted);
          font-size: .92rem;
          margin-bottom: 12px;
        }}
        .grafana-links {{
          display: flex;
          flex-wrap: wrap;
          gap: 8px;
        }}
        .grafana-links a {{
          color: #d9f5ff;
          text-decoration: none;
          font-size: .82rem;
          border: 1px solid rgba(56,189,248,.24);
          background: rgba(56,189,248,.08);
          border-radius: 999px;
          padding: 7px 10px;
        }}
        .grafana-links a:hover {{
          background: rgba(56,189,248,.18);
        }}
        .signal-card {{
          border-radius: 18px;
          border: 1px solid var(--line);
          padding: 16px;
          background: linear-gradient(180deg, rgba(7,17,31,.88), rgba(12,28,48,.68));
        }}
        .signal-label {{
          color: var(--muted);
          font-size: .84rem;
          text-transform: uppercase;
          letter-spacing: .08em;
          margin-bottom: 10px;
        }}
        .sparkline {{
          width: 100%;
          height: 96px;
          display: block;
        }}
        .architecture-panel {{
          margin-top: 18px;
        }}
        .pipeline {{
          display: grid;
          grid-template-columns: repeat(9, 1fr);
          gap: 10px;
          align-items: center;
        }}
        .node {{
          min-height: 138px;
          border-radius: 18px;
          border: 1px solid var(--line);
          padding: 16px;
          background: linear-gradient(180deg, rgba(8,18,34,.95), rgba(12,34,58,.72));
          display: grid;
          gap: 8px;
        }}
        .node span {{
          color: var(--cyan);
          font-family: "Menlo", "Consolas", monospace;
          font-size: .8rem;
        }}
        .node strong {{
          font-size: 1.08rem;
        }}
        .node em {{
          color: var(--muted);
          font-style: normal;
          line-height: 1.4;
        }}
        .connector {{
          height: 2px;
          background: linear-gradient(90deg, rgba(56,189,248,.12), rgba(20,184,166,.92), rgba(245,158,11,.12));
          position: relative;
        }}
        .connector::after {{
          content: "";
          position: absolute;
          right: -2px;
          top: -4px;
          width: 10px;
          height: 10px;
          border-radius: 50%;
          background: var(--teal);
          box-shadow: 0 0 18px rgba(20,184,166,.72);
        }}
        .layout {{
          display: grid;
          grid-template-columns: 1.1fr .9fr;
          gap: 18px;
          margin: 18px 0;
        }}
        .proof-list p {{
          margin: 0 0 10px;
          color: #d5e2f6;
          line-height: 1.55;
        }}
        .bar-row {{
          display: grid;
          grid-template-columns: 92px 1fr 42px;
          gap: 12px;
          align-items: center;
          margin: 12px 0;
        }}
        .bar-label, .bar-value {{
          font-family: "Menlo", "Consolas", monospace;
          font-size: .9rem;
        }}
        .bar-track {{
          position: relative;
          height: 14px;
          border-radius: 999px;
          background: rgba(148,163,184,.12);
          overflow: hidden;
        }}
        .bar-fill {{
          height: 100%;
          border-radius: 999px;
          background: linear-gradient(90deg, var(--cyan), var(--teal), var(--amber));
          box-shadow: 0 0 24px rgba(56,189,248,.35);
        }}
        .table-wrap {{
          overflow-x: auto;
        }}
        table {{
          width: 100%;
          border-collapse: collapse;
          font-family: "Menlo", "Consolas", monospace;
          font-size: .84rem;
        }}
        th, td {{
          text-align: left;
          padding: 10px 8px;
          border-bottom: 1px solid var(--line);
          vertical-align: top;
          white-space: nowrap;
        }}
        th {{
          color: var(--muted);
          font-weight: 600;
          text-transform: uppercase;
          letter-spacing: .06em;
          font-size: .74rem;
        }}
        .empty-state {{
          color: var(--muted);
          padding: 18px 0 6px;
        }}
        .footer-note {{
          margin-top: 18px;
          color: var(--muted);
          font-size: .9rem;
        }}
        code {{
          color: #d6efff;
        }}
        @keyframes scan {{
          0% {{ transform: translateX(-100%); }}
          100% {{ transform: translateX(100%); }}
        }}
        @media (max-width: 980px) {{
          .hero-strip, .layout {{
            grid-template-columns: 1fr;
          }}
          .pipeline {{
            grid-template-columns: 1fr;
          }}
          .connector {{
            width: 2px;
            height: 32px;
            margin: 0 auto;
          }}
        }}
      </style>
    </head>
    <body>
      <main class="page">
        <section class="hero">
          <div class="eyebrow">Autonomous Reliability • Research Framework • SaaS Control Plane</div>
          <h1>Proactive Resilience Command Center</h1>
          <div class="hero-copy">
            A technical evidence layer for showing that the system detects abnormal behavior early,
            executes remediation automatically, recovers services quickly, and learns recurring
            incident archetypes over time.
          </div>
          <div class="hero-strip">
            <div class="hero-box">
              <h3>Resilience Claim</h3>
              <ul>
                <li>Detect abnormal behavior before prolonged service degradation.</li>
                <li>Execute safe automated remediation when policy allows.</li>
                <li>Track MTTR, availability impact, and outcome quality quantitatively.</li>
                <li>Convert repeated failures into reusable remediation intelligence.</li>
              </ul>
            </div>
            <div class="hero-box">
              <h3>Best Demo Path</h3>
              <p>Show one incident from anomaly confirmation to automated action to recovery to scoring. That sequence is the strongest proof of resilience.</p>
            </div>
          </div>
        </section>

        <section class="metrics-grid">{metric_cards}</section>
        <section class="proof-panel">{render_proof_panel(summary)}</section>
        {render_signal_panel(snapshot)}
        {render_grafana_panel()}
        {render_architecture_panel()}

        <section class="layout">
          <section class="panel">
            <div class="panel-head">
              <div>
                <h2>Incident Archetypes</h2>
                <p>Cluster distribution across summarized failure signatures.</p>
              </div>
              <div class="chip">Pattern Learning</div>
            </div>
            {render_cluster_bars(summary.get("cluster_distribution", {}))}
          </section>
          <section class="panel">
            <div class="panel-head">
              <div>
                <h2>Proof Checklist</h2>
                <p>Use these statements when defending whether resilience was actually achieved.</p>
              </div>
              <div class="chip alt">Outcome Lens</div>
            </div>
            <div class="proof-list">
              <p><strong>1.</strong> Detection latency is consistently low across runs.</p>
              <p><strong>2.</strong> Automated actions execute successfully often enough to matter.</p>
              <p><strong>3.</strong> MTTR is meaningfully reduced compared to manual response.</p>
              <p><strong>4.</strong> Repeated incidents converge into recognizable failure clusters.</p>
              <p><strong>5.</strong> The resilience score trends upward over successive experiments.</p>
            </div>
          </section>
        </section>

        {render_table("Recent Evaluations", "Outcome log for detected incidents, executed actions, and resilience scoring.", snapshot["recent_evaluations"])}
        {render_table("Recent Recoveries", "Recovery evidence showing MTTR and availability impact.", snapshot["recent_recoveries"])}
        {render_table("Recent Failure Signatures", "Summarized incident fingerprints used for clustering and recommendation.", snapshot["recent_signatures"])}

        <div class="footer-note">
          Live snapshot from the resilience platform database. Raw JSON endpoint: <code>/data</code>
        </div>
      </main>
    </body>
    </html>
    """


class DashboardHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/data":
            payload = json.dumps(get_dashboard_snapshot(), default=str, indent=2).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        payload = render_dashboard(get_dashboard_snapshot()).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    server = HTTPServer((HOST, PORT), DashboardHandler)
    print(f"Dashboard running at http://{HOST}:{PORT}")
    server.serve_forever()
