"""
Kubernetes Cost Optimizer - Reporters
Outputs analysis results as terminal CLI report and/or HTML file.
"""

import os
from datetime import datetime
from .analyzer import ClusterReport


# ─────────────────────────────────────────────
#  TERMINAL REPORTER
# ─────────────────────────────────────────────

RESET  = "\033[0m"
BOLD   = "\033[1m"
RED    = "\033[91m"
YELLOW = "\033[93m"
GREEN  = "\033[92m"
CYAN   = "\033[96m"
GRAY   = "\033[90m"


def _bar(pct: float, width: int = 20) -> str:
    filled = int(pct / 100 * width)
    color  = RED if pct < 25 else YELLOW if pct < 50 else GREEN
    return color + "█" * filled + GRAY + "░" * (width - filled) + RESET


def print_report(report: ClusterReport):
    print()
    print(BOLD + CYAN + "━" * 65 + RESET)
    print(BOLD + f"  ☁  Kubernetes Cost Optimizer" + RESET)
    print(BOLD + CYAN + "━" * 65 + RESET)
    print(f"  Cluster  : {BOLD}{report.cluster_name}{RESET}")
    print(f"  Scanned  : {report.scanned_at}")
    print(f"  Nodes    : {report.total_nodes}   Pods: {report.total_pods}")
    print(CYAN + "━" * 65 + RESET)

    # Summary box
    waste   = report.summary["total_monthly_waste_usd"]
    annual  = report.summary["potential_annual_savings_usd"]
    nflag   = report.summary["nodes_flagged"]
    pflag   = report.summary["pods_flagged"]
    color   = RED if waste > 500 else YELLOW if waste > 100 else GREEN
    print()
    print(BOLD + "  SUMMARY" + RESET)
    print(f"  Nodes flagged       : {BOLD}{nflag}{RESET}")
    print(f"  Pods flagged        : {BOLD}{pflag}{RESET}")
    print(f"  Est. monthly waste  : {color}{BOLD}${waste:,.2f}{RESET}")
    print(f"  Est. annual savings : {color}{BOLD}${annual:,.2f}{RESET}")

    # Node recommendations
    if report.node_recommendations:
        print()
        print(BOLD + "  NODE RECOMMENDATIONS" + RESET)
        print(CYAN + "  " + "─" * 63 + RESET)
        for n in report.node_recommendations:
            print(f"\n  {BOLD}{n.name}{RESET}  [{n.instance_type}]")
            print(f"  CPU  {_bar(n.cpu_utilization_pct)}  {n.cpu_utilization_pct:.1f}%  "
                  f"({n.requested_cpu_m}m / {n.allocatable_cpu_m}m)")
            print(f"  MEM  {_bar(n.mem_utilization_pct)}  {n.mem_utilization_pct:.1f}%  "
                  f"({n.requested_mem_mi}Mi / {n.allocatable_mem_mi}Mi)")
            print(f"  {YELLOW}⚠  {n.reason}{RESET}")
            print(f"  {RED}💸 Estimated waste: ${n.monthly_waste_usd:.2f}/month{RESET}")

    # Pod recommendations
    if report.pod_recommendations:
        print()
        print(BOLD + "  POD / CONTAINER RECOMMENDATIONS" + RESET)
        print(CYAN + "  " + "─" * 63 + RESET)
        for p in report.pod_recommendations:
            print(f"\n  {BOLD}{p.namespace}/{p.pod_name}{RESET} › {CYAN}{p.container_name}{RESET}")
            print(f"  Requests : CPU {p.requested_cpu_m}m  MEM {p.requested_mem_mi}Mi")
            print(f"  Limits   : CPU {p.limit_cpu_m}m  MEM {p.limit_mem_mi}Mi")
            print(f"  {GREEN}✔  Suggested: CPU {p.suggested_cpu_m}m  MEM {p.suggested_mem_mi}Mi{RESET}")
            print(f"  {YELLOW}⚠  {p.reason}{RESET}")
            print(f"  {RED}💸 Estimated waste: ${p.monthly_waste_usd:.2f}/month{RESET}")

    if not report.node_recommendations and not report.pod_recommendations:
        print()
        print(GREEN + BOLD + "  ✅  No significant waste detected. Cluster looks well-optimised!" + RESET)

    print()
    print(CYAN + "━" * 65 + RESET)
    print()


# ─────────────────────────────────────────────
#  HTML REPORTER
# ─────────────────────────────────────────────

def _pct_color(pct: float) -> str:
    if pct < 25:  return "#e74c3c"
    if pct < 50:  return "#f39c12"
    return "#27ae60"


def save_html_report(report: ClusterReport, output_dir: str = "reports") -> str:
    os.makedirs(output_dir, exist_ok=True)
    filename = os.path.join(output_dir,
        f"cost-report-{report.cluster_name}-{datetime.utcnow().strftime('%Y%m%d-%H%M')}.html")

    waste  = report.summary["total_monthly_waste_usd"]
    annual = report.summary["potential_annual_savings_usd"]
    nflag  = report.summary["nodes_flagged"]
    pflag  = report.summary["pods_flagged"]
    badge_color = "#e74c3c" if waste > 500 else "#f39c12" if waste > 100 else "#27ae60"

    # Node rows
    node_rows = ""
    for n in report.node_recommendations:
        cpu_c = _pct_color(n.cpu_utilization_pct)
        mem_c = _pct_color(n.mem_utilization_pct)
        node_rows += f"""
        <tr>
          <td><strong>{n.name}</strong></td>
          <td><span class="badge">{n.instance_type}</span></td>
          <td>
            <div class="bar-wrap"><div class="bar" style="width:{min(n.cpu_utilization_pct,100):.0f}%;background:{cpu_c}"></div></div>
            <small>{n.cpu_utilization_pct:.1f}% ({n.requested_cpu_m}m / {n.allocatable_cpu_m}m)</small>
          </td>
          <td>
            <div class="bar-wrap"><div class="bar" style="width:{min(n.mem_utilization_pct,100):.0f}%;background:{mem_c}"></div></div>
            <small>{n.mem_utilization_pct:.1f}% ({n.requested_mem_mi}Mi / {n.allocatable_mem_mi}Mi)</small>
          </td>
          <td class="warn">{n.reason}</td>
          <td class="waste">${n.monthly_waste_usd:.2f}/mo</td>
        </tr>"""

    # Pod rows
    pod_rows = ""
    for p in report.pod_recommendations:
        pod_rows += f"""
        <tr>
          <td><span class="ns">{p.namespace}</span></td>
          <td>{p.pod_name}</td>
          <td><strong>{p.container_name}</strong></td>
          <td>{p.requested_cpu_m}m / {p.limit_cpu_m}m</td>
          <td>{p.requested_mem_mi}Mi / {p.limit_mem_mi}Mi</td>
          <td class="suggest">CPU {p.suggested_cpu_m}m &nbsp; MEM {p.suggested_mem_mi}Mi</td>
          <td class="warn">{p.reason}</td>
          <td class="waste">${p.monthly_waste_usd:.2f}/mo</td>
        </tr>"""

    no_nodes = "<tr><td colspan='6' class='none'>✅ No node issues detected</td></tr>" if not node_rows else ""
    no_pods  = "<tr><td colspan='8' class='none'>✅ No pod issues detected</td></tr>" if not pod_rows  else ""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>K8s Cost Report — {report.cluster_name}</title>
<style>
  *{{box-sizing:border-box;margin:0;padding:0}}
  body{{font-family:'Segoe UI',Arial,sans-serif;background:#f0f2f5;color:#2c3e50;font-size:14px}}
  header{{background:linear-gradient(135deg,#1a5276,#2980b9);color:#fff;padding:28px 40px}}
  header h1{{font-size:24px;font-weight:700;letter-spacing:.5px}}
  header p{{opacity:.85;margin-top:4px;font-size:13px}}
  .cards{{display:flex;gap:16px;padding:24px 40px;flex-wrap:wrap}}
  .card{{background:#fff;border-radius:10px;padding:20px 28px;flex:1;min-width:160px;
         box-shadow:0 2px 8px rgba(0,0,0,.08);border-top:4px solid #2980b9}}
  .card.red{{border-color:#e74c3c}} .card.orange{{border-color:#f39c12}} .card.green{{border-color:#27ae60}}
  .card h3{{font-size:12px;text-transform:uppercase;color:#7f8c8d;letter-spacing:.8px}}
  .card .val{{font-size:28px;font-weight:700;margin-top:6px;color:#2c3e50}}
  .card.red .val{{color:#e74c3c}} .card.orange .val{{color:#f39c12}}
  section{{margin:0 40px 28px;background:#fff;border-radius:10px;box-shadow:0 2px 8px rgba(0,0,0,.06);overflow:hidden}}
  section h2{{background:#1a5276;color:#fff;padding:14px 22px;font-size:14px;letter-spacing:.5px;text-transform:uppercase}}
  table{{width:100%;border-collapse:collapse}}
  th{{background:#eaf0fb;padding:10px 14px;text-align:left;font-size:12px;text-transform:uppercase;
      color:#5d6d7e;letter-spacing:.5px;border-bottom:2px solid #d5e8f5}}
  td{{padding:11px 14px;border-bottom:1px solid #f0f0f0;vertical-align:middle}}
  tr:last-child td{{border-bottom:none}}
  tr:hover td{{background:#fafcff}}
  .bar-wrap{{background:#ecf0f1;border-radius:4px;height:8px;width:120px;margin-bottom:4px}}
  .bar{{height:8px;border-radius:4px;transition:width .3s}}
  .badge{{background:#eaf0fb;color:#1a5276;padding:2px 8px;border-radius:12px;font-size:12px;font-weight:600}}
  .ns{{background:#fef9e7;color:#9a7d0a;padding:2px 8px;border-radius:12px;font-size:12px}}
  .warn{{color:#c0392b;font-size:12px;max-width:260px}}
  .waste{{color:#e74c3c;font-weight:700;white-space:nowrap}}
  .suggest{{color:#27ae60;font-weight:600;white-space:nowrap}}
  .none{{text-align:center;padding:20px;color:#27ae60;font-weight:600}}
  footer{{text-align:center;padding:20px;color:#95a5a6;font-size:12px}}
</style>
</head>
<body>
<header>
  <h1>☁ Kubernetes Cost Optimizer Report</h1>
  <p>Cluster: <strong>{report.cluster_name}</strong> &nbsp;|&nbsp; Scanned: {report.scanned_at} &nbsp;|&nbsp; Nodes: {report.total_nodes} &nbsp;|&nbsp; Pods: {report.total_pods}</p>
</header>

<div class="cards">
  <div class="card"><h3>Nodes Flagged</h3><div class="val">{nflag}</div></div>
  <div class="card"><h3>Pods Flagged</h3><div class="val">{pflag}</div></div>
  <div class="card {'red' if waste>500 else 'orange' if waste>100 else 'green'}">
    <h3>Est. Monthly Waste</h3><div class="val">${waste:,.2f}</div></div>
  <div class="card {'red' if annual>6000 else 'orange' if annual>1200 else 'green'}">
    <h3>Potential Annual Savings</h3><div class="val">${annual:,.2f}</div></div>
</div>

<section>
  <h2>Node Recommendations</h2>
  <table>
    <thead><tr><th>Node</th><th>Instance</th><th>CPU Utilisation</th><th>Memory Utilisation</th><th>Issue</th><th>Est. Waste</th></tr></thead>
    <tbody>{node_rows}{no_nodes}</tbody>
  </table>
</section>

<section>
  <h2>Pod / Container Recommendations</h2>
  <table>
    <thead><tr><th>Namespace</th><th>Pod</th><th>Container</th><th>CPU Req/Limit</th><th>Mem Req/Limit</th><th>Suggested</th><th>Issue</th><th>Est. Waste</th></tr></thead>
    <tbody>{pod_rows}{no_pods}</tbody>
  </table>
</section>

<footer>Generated by k8s-cost-optimizer &nbsp;|&nbsp; github.com/ramalakshmi0505</footer>
</body>
</html>"""

    with open(filename, "w") as f:
        f.write(html)

    return filename
