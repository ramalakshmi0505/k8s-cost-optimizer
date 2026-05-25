"""
Kubernetes Cost Optimizer - Analyzer
Scans EKS/K8s clusters for over-provisioned workloads and suggests right-sizing.
"""

from kubernetes import client, config
import boto3
import json
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


# AWS EC2 pricing (on-demand, us-east-1, approximate $/hr)
EC2_PRICE_PER_HOUR = {
    "t3.small":    0.0208,
    "t3.medium":   0.0416,
    "t3.large":    0.0832,
    "t3.xlarge":   0.1664,
    "t3.2xlarge":  0.3328,
    "m5.large":    0.096,
    "m5.xlarge":   0.192,
    "m5.2xlarge":  0.384,
    "m5.4xlarge":  0.768,
    "c5.large":    0.085,
    "c5.xlarge":   0.170,
    "c5.2xlarge":  0.340,
    "r5.large":    0.126,
    "r5.xlarge":   0.252,
}

CPU_PRICE_PER_CORE_HOUR  = 0.048   # $/vCPU/hr (EKS Fargate baseline reference)
MEM_PRICE_PER_GB_HOUR    = 0.0053  # $/GB/hr


@dataclass
class PodRecommendation:
    namespace: str
    pod_name: str
    container_name: str
    requested_cpu_m: int        # millicores
    requested_mem_mi: int       # MiB
    limit_cpu_m: int
    limit_mem_mi: int
    suggested_cpu_m: int
    suggested_mem_mi: int
    monthly_waste_usd: float
    reason: str


@dataclass
class NodeRecommendation:
    name: str
    instance_type: str
    allocatable_cpu_m: int
    allocatable_mem_mi: int
    requested_cpu_m: int
    requested_mem_mi: int
    cpu_utilization_pct: float
    mem_utilization_pct: float
    monthly_waste_usd: float
    reason: str


@dataclass
class ClusterReport:
    cluster_name: str
    scanned_at: str
    total_nodes: int
    total_pods: int
    total_monthly_waste_usd: float
    node_recommendations: list = field(default_factory=list)
    pod_recommendations: list = field(default_factory=list)
    summary: dict = field(default_factory=dict)


def _parse_cpu(cpu_str: Optional[str]) -> int:
    """Convert CPU string to millicores. Returns 0 if None."""
    if not cpu_str:
        return 0
    if cpu_str.endswith("m"):
        return int(cpu_str[:-1])
    return int(float(cpu_str) * 1000)


def _parse_mem(mem_str: Optional[str]) -> int:
    """Convert memory string to MiB. Returns 0 if None."""
    if not mem_str:
        return 0
    if mem_str.endswith("Ki"):
        return int(int(mem_str[:-2]) / 1024)
    if mem_str.endswith("Mi"):
        return int(mem_str[:-2])
    if mem_str.endswith("Gi"):
        return int(mem_str[:-2]) * 1024
    if mem_str.endswith("Ti"):
        return int(mem_str[:-2]) * 1024 * 1024
    return int(int(mem_str) / (1024 * 1024))


def connect_kubeconfig(context: Optional[str] = None):
    """Connect using local kubeconfig file."""
    try:
        config.load_kube_config(context=context)
        print(f"  Connected via kubeconfig" + (f" (context: {context})" if context else ""))
        return client.CoreV1Api(), client.AppsV1Api()
    except Exception as e:
        raise ConnectionError(f"Failed to load kubeconfig: {e}")


def connect_aws(cluster_name: str, region: str = "us-east-1"):
    """Connect using AWS credentials + EKS cluster name."""
    try:
        eks = boto3.client("eks", region_name=region)
        cluster_info = eks.describe_cluster(name=cluster_name)["cluster"]
        endpoint   = cluster_info["endpoint"]
        ca_data    = cluster_info["certificateAuthority"]["data"]

        sts        = boto3.client("sts", region_name=region)
        token      = _get_eks_token(sts, cluster_name, region)

        configuration = client.Configuration()
        configuration.host = endpoint
        configuration.verify_ssl = True
        configuration.ssl_ca_cert = _write_ca(ca_data)
        configuration.api_key = {"authorization": f"Bearer {token}"}

        api_client = client.ApiClient(configuration)
        print(f"  Connected to EKS cluster '{cluster_name}' in {region}")
        return client.CoreV1Api(api_client), client.AppsV1Api(api_client)
    except Exception as e:
        raise ConnectionError(f"Failed to connect to EKS cluster: {e}")


def _get_eks_token(sts_client, cluster_name: str, region: str) -> str:
    import base64, hmac, hashlib, urllib.parse
    from datetime import datetime, timezone, timedelta
    import botocore.auth, botocore.awsrequest, botocore.credentials
    from botocore.session import Session

    session = Session()
    credentials = session.get_credentials()
    signer = botocore.auth.SigV4QueryAuth(credentials, "sts", region, expires=60)
    url = f"https://sts.{region}.amazonaws.com/?Action=GetCallerIdentity&Version=2011-06-15"
    request = botocore.awsrequest.AWSRequest(method="GET", url=url,
        headers={"x-k8s-aws-id": cluster_name})
    signer.add_auth(request)
    presigned = request.prepare().url
    token = "k8s-aws-v1." + base64.urlsafe_b64encode(presigned.encode()).rstrip(b"=").decode()
    return token


def _write_ca(ca_data: str) -> str:
    import base64, tempfile, os
    f = tempfile.NamedTemporaryFile(delete=False, suffix=".crt")
    f.write(base64.b64decode(ca_data))
    f.close()
    return f.name


def analyze_cluster(core_api, cluster_name: str = "my-cluster") -> ClusterReport:
    """Main analysis: scan all pods and nodes for waste."""
    print("  Scanning nodes...")
    nodes       = core_api.list_node().items
    print("  Scanning pods...")
    pods        = core_api.list_pod_for_all_namespaces().items

    report = ClusterReport(
        cluster_name=cluster_name,
        scanned_at=datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        total_nodes=len(nodes),
        total_pods=len(pods),
        total_monthly_waste_usd=0.0,
    )

    # ── Node analysis ──────────────────────────────────────────────
    node_pod_map = {}
    for pod in pods:
        node = pod.spec.node_name
        if node:
            node_pod_map.setdefault(node, []).append(pod)

    for node in nodes:
        name = node.metadata.name
        instance_type = node.metadata.labels.get("node.kubernetes.io/instance-type",
                         node.metadata.labels.get("beta.kubernetes.io/instance-type", "unknown"))

        alloc   = node.status.allocatable
        alloc_cpu_m  = _parse_cpu(alloc.get("cpu"))
        alloc_mem_mi = _parse_mem(alloc.get("memory"))

        # Sum requests from all pods on this node
        req_cpu_m = req_mem_mi = 0
        for pod in node_pod_map.get(name, []):
            if pod.status.phase not in ("Running", "Pending"):
                continue
            for c in pod.spec.containers:
                if c.resources and c.resources.requests:
                    req_cpu_m  += _parse_cpu(c.resources.requests.get("cpu"))
                    req_mem_mi += _parse_mem(c.resources.requests.get("memory"))

        cpu_pct = (req_cpu_m  / alloc_cpu_m  * 100) if alloc_cpu_m  else 0
        mem_pct = (req_mem_mi / alloc_mem_mi * 100) if alloc_mem_mi else 0

        reasons = []
        waste   = 0.0
        price   = EC2_PRICE_PER_HOUR.get(instance_type, 0.10)

        if cpu_pct < 25:
            reasons.append(f"CPU only {cpu_pct:.0f}% utilised")
            waste += price * 0.5 * 730   # ~50% of monthly cost wasted
        elif cpu_pct < 50:
            reasons.append(f"CPU at {cpu_pct:.0f}% — consider smaller instance")
            waste += price * 0.25 * 730

        if mem_pct < 25:
            reasons.append(f"Memory only {mem_pct:.0f}% utilised")
            waste += price * 0.3 * 730
        elif mem_pct < 50:
            reasons.append(f"Memory at {mem_pct:.0f}% — consider smaller instance")
            waste += price * 0.15 * 730

        if reasons:
            report.node_recommendations.append(NodeRecommendation(
                name=name,
                instance_type=instance_type,
                allocatable_cpu_m=alloc_cpu_m,
                allocatable_mem_mi=alloc_mem_mi,
                requested_cpu_m=req_cpu_m,
                requested_mem_mi=req_mem_mi,
                cpu_utilization_pct=round(cpu_pct, 1),
                mem_utilization_pct=round(mem_pct, 1),
                monthly_waste_usd=round(waste, 2),
                reason="; ".join(reasons),
            ))
            report.total_monthly_waste_usd += waste

    # ── Pod / container analysis ───────────────────────────────────
    for pod in pods:
        if pod.status.phase != "Running":
            continue
        ns   = pod.metadata.namespace
        pname = pod.metadata.name

        for c in pod.spec.containers:
            res = c.resources
            if not res:
                continue

            req_cpu  = _parse_cpu(res.requests.get("cpu")    if res.requests else None)
            req_mem  = _parse_mem(res.requests.get("memory") if res.requests else None)
            lim_cpu  = _parse_cpu(res.limits.get("cpu")      if res.limits   else None)
            lim_mem  = _parse_mem(res.limits.get("memory")   if res.limits   else None)

            reasons = []
            waste   = 0.0

            # No requests set at all
            if req_cpu == 0 and req_mem == 0:
                reasons.append("No resource requests set — scheduler cannot optimise placement")
                waste += CPU_PRICE_PER_CORE_HOUR * 0.25 * 730

            # Limit >> request (over 5x gap)
            if req_cpu > 0 and lim_cpu > 0 and lim_cpu > req_cpu * 5:
                reasons.append(f"CPU limit ({lim_cpu}m) is {lim_cpu//req_cpu}x the request ({req_cpu}m)")
                waste += CPU_PRICE_PER_CORE_HOUR * (lim_cpu - req_cpu) / 1000 * 0.3 * 730

            if req_mem > 0 and lim_mem > 0 and lim_mem > req_mem * 5:
                reasons.append(f"Memory limit ({lim_mem}Mi) is {lim_mem//req_mem}x the request ({req_mem}Mi)")
                waste += MEM_PRICE_PER_GB_HOUR * (lim_mem - req_mem) / 1024 * 0.3 * 730

            # Very high requests with no limits (noisy neighbour risk)
            if req_cpu > 2000 and lim_cpu == 0:
                reasons.append(f"High CPU request ({req_cpu}m) with no limit — noisy neighbour risk")
                waste += CPU_PRICE_PER_CORE_HOUR * req_cpu / 1000 * 0.2 * 730

            if reasons:
                suggested_cpu = max(int(req_cpu * 0.6), 100) if req_cpu > 0 else 250
                suggested_mem = max(int(req_mem * 0.6), 64)  if req_mem > 0 else 128

                report.pod_recommendations.append(PodRecommendation(
                    namespace=ns,
                    pod_name=pname,
                    container_name=c.name,
                    requested_cpu_m=req_cpu,
                    requested_mem_mi=req_mem,
                    limit_cpu_m=lim_cpu,
                    limit_mem_mi=lim_mem,
                    suggested_cpu_m=suggested_cpu,
                    suggested_mem_mi=suggested_mem,
                    monthly_waste_usd=round(waste, 2),
                    reason="; ".join(reasons),
                ))
                report.total_monthly_waste_usd += waste

    report.total_monthly_waste_usd = round(report.total_monthly_waste_usd, 2)
    report.summary = {
        "nodes_flagged": len(report.node_recommendations),
        "pods_flagged":  len(report.pod_recommendations),
        "total_monthly_waste_usd": report.total_monthly_waste_usd,
        "potential_annual_savings_usd": round(report.total_monthly_waste_usd * 12, 2),
    }
    return report
