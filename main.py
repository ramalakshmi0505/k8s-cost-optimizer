#!/usr/bin/env python3
"""
k8s-cost-optimizer — CLI entrypoint

Usage examples:
  # Using kubeconfig (default context)
  python main.py --mode kubeconfig

  # Using kubeconfig with a specific context
  python main.py --mode kubeconfig --context my-context

  # Using AWS credentials + EKS cluster name
  python main.py --mode aws --cluster my-eks-cluster --region eu-west-1

  # Output: terminal only (default), html only, or both
  python main.py --mode kubeconfig --output terminal
  python main.py --mode kubeconfig --output html
  python main.py --mode aws --cluster my-cluster --region us-east-1 --output both
"""

import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))
from src.analyzer import analyze_cluster, connect_kubeconfig, connect_aws
from src.reporter import print_report, save_html_report


def parse_args():
    parser = argparse.ArgumentParser(
        description="Kubernetes Cost Optimizer — scan your cluster for over-provisioned workloads",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    parser.add_argument("--mode", choices=["kubeconfig", "aws"], default="kubeconfig",
                        help="Connection method (default: kubeconfig)")
    parser.add_argument("--context", default=None,
                        help="Kubeconfig context name (optional)")
    parser.add_argument("--cluster", default=None,
                        help="EKS cluster name (required for --mode aws)")
    parser.add_argument("--region", default="us-east-1",
                        help="AWS region (default: us-east-1)")
    parser.add_argument("--output", choices=["terminal", "html", "both"], default="both",
                        help="Output format (default: both)")
    parser.add_argument("--report-dir", default="reports",
                        help="Directory for HTML reports (default: reports/)")
    return parser.parse_args()


def main():
    args = parse_args()

    print("\n🔍 Kubernetes Cost Optimizer")
    print("━" * 40)

    # ── Connect ──────────────────────────────
    try:
        if args.mode == "kubeconfig":
            print("  Mode: kubeconfig")
            core_api, _ = connect_kubeconfig(context=args.context)
            cluster_name = args.context or "local-cluster"
        else:
            if not args.cluster:
                print("  ✖  --cluster is required when using --mode aws")
                sys.exit(1)
            print(f"  Mode: AWS EKS  |  Region: {args.region}")
            core_api, _ = connect_aws(cluster_name=args.cluster, region=args.region)
            cluster_name = args.cluster
    except ConnectionError as e:
        print(f"\n  ✖  Connection failed: {e}")
        sys.exit(1)

    # ── Analyse ──────────────────────────────
    print("  Analysing cluster...\n")
    try:
        report = analyze_cluster(core_api, cluster_name=cluster_name)
    except Exception as e:
        print(f"\n  ✖  Analysis failed: {e}")
        sys.exit(1)

    # ── Output ───────────────────────────────
    if args.output in ("terminal", "both"):
        print_report(report)

    if args.output in ("html", "both"):
        path = save_html_report(report, output_dir=args.report_dir)
        print(f"  📄 HTML report saved to: {path}\n")


if __name__ == "__main__":
    main()
