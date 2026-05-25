# ☁ k8s-cost-optimizer

> Scan your Kubernetes / EKS cluster for over-provisioned workloads and get actionable right-sizing recommendations — in your terminal or as an HTML report.

Built from real-world experience delivering **30% cost reduction** on production EKS clusters.

---

## 🔍 What it does

- Connects to any Kubernetes cluster via **kubeconfig** or **AWS EKS credentials**
- Scans every **node** for CPU and memory utilisation against allocatable capacity
- Scans every **pod/container** for missing requests, oversized limits, and noisy-neighbour risks
- Estimates **monthly and annual waste in USD**
- Outputs a colour-coded **terminal report** and/or a clean **HTML report**

---

## 📸 Sample Output

### Terminal
```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  ☁  Kubernetes Cost Optimizer
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  Cluster  : my-eks-cluster
  Scanned  : 2025-07-15 09:42 UTC
  Nodes    : 6   Pods: 48

  SUMMARY
  Nodes flagged       : 3
  Pods flagged        : 11
  Est. monthly waste  : $412.00
  Est. annual savings : $4,944.00

  NODE RECOMMENDATIONS
  ───────────────────────────────────────────────────────────────

  ip-10-0-1-45.ec2.internal  [m5.2xlarge]
  CPU  ████░░░░░░░░░░░░░░░░  18.4%  (737m / 4000m)
  MEM  ██████░░░░░░░░░░░░░░  28.1%  (3276Mi / 11648Mi)
  ⚠  CPU only 18% utilised; Memory only 28% utilised
  💸 Estimated waste: $223.74/month
```

### HTML Report

A self-contained HTML file is saved to `reports/` with:
- Summary cards (nodes flagged, pods flagged, monthly waste, annual savings)
- Node utilisation bar charts
- Pod/container recommendations table with suggested right-sizing

---

## 🚀 Quick Start

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Run against your local kubeconfig
```bash
python main.py --mode kubeconfig
```

### 3. Run against an EKS cluster (AWS credentials required)
```bash
python main.py --mode aws --cluster my-eks-cluster --region eu-west-1
```

---

## ⚙️ Options

| Flag | Default | Description |
|------|---------|-------------|
| `--mode` | `kubeconfig` | `kubeconfig` or `aws` |
| `--context` | _(current)_ | Kubeconfig context name |
| `--cluster` | — | EKS cluster name _(required for `--mode aws`)_ |
| `--region` | `us-east-1` | AWS region |
| `--output` | `both` | `terminal`, `html`, or `both` |
| `--report-dir` | `reports/` | Directory to save HTML reports |

---

## 📋 Examples

```bash
# Kubeconfig — terminal output only
python main.py --mode kubeconfig --output terminal

# Kubeconfig — specific context, HTML only
python main.py --mode kubeconfig --context staging --output html

# EKS — both outputs
python main.py --mode aws --cluster prod-cluster --region eu-west-1 --output both

# EKS — save report to custom directory
python main.py --mode aws --cluster prod-cluster --region us-east-1 --report-dir ./cost-reports
```

---

## 🧠 What gets flagged

### Nodes
| Condition | Threshold | Action |
|-----------|-----------|--------|
| CPU under-utilised | < 25% of allocatable | Consider downsizing instance type |
| CPU moderately low | 25–50% | Review workload placement |
| Memory under-utilised | < 25% of allocatable | Consider downsizing instance type |

### Pods / Containers
| Condition | Action |
|-----------|--------|
| No resource requests set | Set requests so the scheduler can place pods optimally |
| CPU/Memory limit > 5x the request | Reduce limit gap to avoid resource hoarding |
| High CPU request (>2 cores) with no limit | Add a limit to prevent noisy-neighbour impact |

---

## 💡 Real-world impact

This tool reflects the optimisation approach used to achieve:
- **30% cluster cost reduction** at DXC Technology (Platform X, 10+ business units)
- **30% infrastructure spend reduction** at Cognizant through right-sizing

---

## 🗂 Project Structure

```
k8s-cost-optimizer/
├── main.py              # CLI entrypoint
├── requirements.txt
├── src/
│   ├── analyzer.py      # Cluster scanning and waste calculation
│   └── reporter.py      # Terminal + HTML output
└── reports/             # Generated HTML reports saved here
```

---

## 📌 Requirements

- Python 3.8+
- For `--mode kubeconfig`: a valid `~/.kube/config`
- For `--mode aws`: AWS credentials with `eks:DescribeCluster` and `sts:GetCallerIdentity` permissions

---

## 📄 License

MIT
