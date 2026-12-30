#!/usr/bin/env python3
"""
import_spec.py - Draft a diagram spec from infrastructure files.

Reads what a project already declares and turns it into a spec for diagram_gen.py:
  - docker-compose.yml / compose.yaml
  - Kubernetes manifests (a file or a folder of *.yaml; Deployments, StatefulSets,
    DaemonSets, (Cron)Jobs, Services, Ingresses, ConfigMaps)
  - Terraform state or plan as JSON:  terraform show -json > tf.json
    (AWS in depth; common GCP and Azure resource types as boxes)

Usage:
  python3 import_spec.py docker-compose.yml -o spec.json
  python3 import_spec.py k8s/ -o spec.json --lang pt-BR
  python3 import_spec.py tf.json -o spec.json --title "Deployment diagram: Orders"

It prints a summary and a list of ASSUMPTIONS: things the files don't say (e.g. whether
a service publishes to or consumes from a queue). Check them, edit the spec (labels,
directions, layers), then run diagram_gen.py.

Credentials are never copied: user:password in URLs, values of secret-looking variables
and e-mail addresses stay out of the spec.
Exit codes: 0 ok, 2 input problem (unreadable file, unknown format, PyYAML missing).
"""
import argparse
import glob
import json
import os
import re
import sys
from collections import OrderedDict

try:
    import yaml
except ImportError:          # compose and Kubernetes need it; Terraform JSON does not
    yaml = None

# --------------------------------------------------------------------------
# What a container image / resource is
# --------------------------------------------------------------------------
# (pattern on the image or name, kind, technology label). First match wins.
IMAGE_KINDS = [
    (r"postgres|postgis|timescale", "database", "PostgreSQL"),
    (r"mysql", "database", "MySQL"), (r"mariadb", "database", "MariaDB"),
    (r"mongo", "database", "MongoDB"), (r"cassandra|scylla", "database", "Cassandra"),
    (r"cockroach", "database", "CockroachDB"), (r"mssql|sqlserver", "database", "SQL Server"),
    (r"clickhouse", "database", "ClickHouse"), (r"neo4j", "database", "Neo4j"),
    (r"dynamodb", "database", "DynamoDB"), (r"couchdb|couchbase", "database", "CouchDB"),
    (r"redis|valkey|keydb|dragonfly", "cache", "Redis"), (r"memcached", "cache", "Memcached"),
    (r"rabbitmq", "queue", "RabbitMQ"), (r"activemq|artemis", "queue", "ActiveMQ"),
    (r"elasticmq|\bsqs\b", "queue", "SQS"), (r"nats", "queue", "NATS"),
    (r"kafka|redpanda", "topic", "Kafka"), (r"pulsar", "topic", "Pulsar"),
    (r"opensearch", "search", "OpenSearch"), (r"elasticsearch", "search", "Elasticsearch"),
    (r"meilisearch", "search", "Meilisearch"), (r"typesense", "search", "Typesense"),
    (r"solr", "search", "Solr"),
    (r"minio", "storage", "MinIO (S3)"), (r"localstack", "storage", "LocalStack"),
    (r"nginx|traefik|envoy|haproxy|caddy", "gateway", None), (r"kong", "gateway", "Kong"),
    (r"keycloak", "service", "Keycloak"),
]
CLIENT_NAME = re.compile(r"(^|[-_/])(web|frontend|front|ui|spa|app-web|portal|site|next|nuxt)([-_:]|$)", re.I)
CONSUMER_NAME = re.compile(r"worker|consumer|indexer|processor|listener|subscriber|notifier|handler|job|cron", re.I)
SECRET_NAME = re.compile(r"pass|secret|token|key|credential|private", re.I)
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", re.I)
URL = re.compile(r"(?P<scheme>[a-z][a-z0-9+.-]*)://(?:[^@/\s]*@)?(?P<host>[A-Za-z0-9_.-]+)(?::(?P<port>\d+))?", re.I)
HOSTPORT = re.compile(r"(?<![\w./-])(?P<host>[A-Za-z][A-Za-z0-9_.-]*):(?P<port>\d{2,5})\b")
SCHEME_PROTO = {
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL", "mysql": "MySQL", "mariadb": "MySQL",
    "mongodb": "MongoDB", "mongodb+srv": "MongoDB", "redis": "Redis", "rediss": "Redis/TLS",
    "amqp": "AMQP", "amqps": "AMQP/TLS", "kafka": "Kafka", "nats": "NATS", "http": "HTTP",
    "https": "HTTPS", "grpc": "gRPC", "ws": "WebSocket", "wss": "WebSocket/TLS",
    "jdbc:postgresql": "PostgreSQL", "jdbc:mysql": "MySQL",
}
# Env var name hints, used only when a reference hides in a Secret (value unreadable)
ENV_NAME_KIND = [(r"DATABASE|POSTGRES|PG_|MYSQL|DB_", "database"), (r"REDIS|CACHE", "cache"),
                 (r"AMQP|RABBIT", "queue"), (r"KAFKA", "topic"), (r"ELASTIC|OPENSEARCH|SEARCH", "search")]

VERBS = {
    "en": {"database": "Reads/writes", "cache": "Caches in", "search": "Queries",
           "search_consumer": "Indexes into", "storage": "Stores files in",
           "publish": "Publishes to", "consume": "Consumes from", "pubsub": "Publishes to / consumes from",
           "call": "Calls", "route": "Routes to", "serve": "Serves from", "uses": "Uses",
           "depends": "Depends on", "deliver": "Delivers to", "forward": "Forwards to",
           "users": "Users", "users_desc": "People using the system"},
    "pt-BR": {"database": "Lê/grava", "cache": "Usa cache", "search": "Consulta",
              "search_consumer": "Indexa em", "storage": "Guarda arquivos em",
              "publish": "Publica em", "consume": "Consome de", "pubsub": "Publica em / consome de",
              "call": "Chama", "route": "Roteia para", "serve": "Serve de", "uses": "Usa",
              "depends": "Depende de", "deliver": "Entrega para", "forward": "Encaminha para",
              "users": "Usuários", "users_desc": "Pessoas que usam o sistema"},
}
DATA_KINDS = {"database", "cache", "search", "storage", "queue", "topic"}


def kind_of(image, name=""):
    text = f"{image or ''} {name}".lower()
    for pat, kind, tech in IMAGE_KINDS:
        if re.search(pat, text):
            return kind, tech
    if CLIENT_NAME.search(name or "") or CLIENT_NAME.search(os.path.basename(image or "")):
        return "client", None
    return ("worker" if CONSUMER_NAME.search(name or "") else "service"), None


def short_image(image):
    """registry.example.com/team/orders-api:1.2 -> orders-api:1.2"""
    return (image or "").split("/")[-1].split("@")[0] or None


def safe_id(s):
    s = re.sub(r"[^A-Za-z0-9_-]+", "-", s).strip("-").lower()
    return s or "node"


class SpecBuilder:
    def __init__(self, lang):
        self.lang = lang if lang in VERBS else "en"
        self.v = VERBS[self.lang]
        self.nodes = OrderedDict()
        self.edges = OrderedDict()
        self.boundaries = OrderedDict()
        self.assumptions = []

    def node(self, nid, label, kind, tech=None, desc=None, boundary=None):
        nid = safe_id(nid)
        n = {"id": nid, "label": label, "kind": kind}
        if tech:
            n["tech"] = tech
        if desc:
            n["desc"] = desc
        if boundary:
            n["boundary"] = boundary
        self.nodes[nid] = n
        return nid

    def boundary(self, bid, label, btype=None, parent=None):
        b = {"id": bid, "label": label}
        if btype:
            b["type"] = btype
        if parent:
            b["parent"] = parent
        self.boundaries[bid] = b

    def edge(self, src, dst, label, protocol=None, style="sync"):
        if src == dst or src not in self.nodes or dst not in self.nodes:
            return
        key = (src, dst)
        if key in self.edges:
            e = self.edges[key]                 # keep the more specific protocol
            if protocol and not e.get("protocol"):
                e["protocol"] = protocol
            return
        e = {"from": src, "to": dst, "label": label}
        if protocol:
            e["protocol"] = protocol
        if style != "sync":
            e["style"] = style
        self.edges[key] = e

    def link(self, src, dst, protocol=None, why=None):
        """Edge from a caller to a dependency, worded by what the dependency is."""
        if src == dst or src not in self.nodes or dst not in self.nodes:
            return
        s, d = self.nodes[src], self.nodes[dst]
        k = d["kind"]
        proto = protocol or default_protocol(d)
        if k in ("queue", "topic"):
            if CONSUMER_NAME.search(s["label"]):
                self.edge(src, dst, self.v["consume"], proto, "async")
                self.assume(f"{s['label']} consumes from {d['label']} (its name looks like a "
                            f"consumer). Flip the label if it publishes.")
            else:
                self.edge(src, dst, self.v["pubsub"], proto, "async")
                self.assume(f"{s['label']} → {d['label']}: the files don't say whether it publishes "
                            f"or consumes. Pick one label.")
        elif k == "search" and CONSUMER_NAME.search(s["label"]):
            self.edge(src, dst, self.v["search_consumer"], proto)
        elif k in DATA_KINDS:
            self.edge(src, dst, self.v[k], proto)
        else:
            self.edge(src, dst, self.v["call"], proto)
        if why:
            self.assume(why)

    def assume(self, text):
        if text not in self.assumptions:
            self.assumptions.append(text)

    def spec(self, title, subtitle, source):
        used = {n.get("boundary") for n in self.nodes.values()}
        # keep only boundaries that hold a node, or hold a boundary that does
        keep = set()
        for bid in used:
            while bid and bid in self.boundaries and bid not in keep:
                keep.add(bid)
                bid = self.boundaries[bid].get("parent")
        out = {"type": "architecture", "lang": self.lang, "title": title, "subtitle": subtitle,
               "boundaries": [b for bid, b in self.boundaries.items() if bid in keep],
               "nodes": list(self.nodes.values()), "edges": list(self.edges.values()),
               "_source": source, "_assumptions": self.assumptions}
        if not out["boundaries"]:
            del out["boundaries"]
        return out


def default_protocol(target):
    tech = (target.get("tech") or "").lower()
    k = target["kind"]
    if k == "database":
        return target.get("tech") if target.get("tech") in ("MongoDB", "Cassandra", "DynamoDB") else "SQL"
    if k == "cache":
        return "Redis" if "redis" in tech or not tech else target["tech"]
    if k == "queue":
        return "AMQP" if "rabbit" in tech or "activemq" in tech else (target.get("tech") or None)
    if k == "topic":
        return target.get("tech") or None
    if k in ("search", "storage"):
        return "HTTPS" if tech.startswith(("s3", "aws")) else "HTTP"
    return None


def refs_in(text):
    """Yield (host, protocol) for every URL or host:port in a string. Credentials are
    matched past and never returned."""
    if not isinstance(text, str):
        return
    for m in URL.finditer(text):
        yield m.group("host"), SCHEME_PROTO.get(m.group("scheme").lower())
    for m in HOSTPORT.finditer(URL.sub(" ", text)):
        yield m.group("host"), None


# --------------------------------------------------------------------------
# docker-compose
# --------------------------------------------------------------------------
def env_items(env):
    if isinstance(env, dict):
        return [(str(k), "" if v is None else str(v)) for k, v in env.items()]
    out = []
    for item in env or []:
        k, _, v = str(item).partition("=")
        out.append((k, v))
    return out


def import_compose(path, b, title=None):
    with open(path, encoding="utf-8") as f:
        doc = yaml.safe_load(f) or {}
    services = doc.get("services") or {}
    if not services:
        raise ValueError(f"{path}: no 'services' section")
    project = doc.get("name") or os.path.basename(os.path.dirname(os.path.abspath(path))) or "app"
    bid = "compose"
    b.boundary(bid, f"{project} (docker-compose)", "Software System")
    hosts = {}
    for name, svc in services.items():
        svc = svc or {}
        image = svc.get("image")
        kind, tech = kind_of(image, name)
        tech_label = tech or short_image(image) or (f"build: {svc['build']}" if isinstance(svc.get("build"), str)
                                                    else "build" if svc.get("build") else None)
        if tech and image and ":" in short_image(image):
            tech_label = f"{tech} {short_image(image).split(':')[-1]}"
        nid = b.node(name, name, kind, tech_label, boundary=bid)
        for h in [name, svc.get("container_name"), svc.get("hostname")]:
            if h:
                hosts[h] = nid
        for net in (svc.get("networks") or {}).values() if isinstance(svc.get("networks"), dict) else []:
            for alias in (net or {}).get("aliases", []) if isinstance(net, dict) else []:
                hosts[alias] = nid
    users = None
    for name, svc in services.items():
        svc = svc or {}
        nid = safe_id(name)
        found = set()
        for k, v in env_items(svc.get("environment")):
            for host, proto in refs_in(v):
                tgt = hosts.get(host)
                if tgt and tgt != nid:
                    b.link(nid, tgt, proto)
                    found.add(tgt)
        for cmd_part in (svc.get("command") or []) if isinstance(svc.get("command"), list) else [svc.get("command")]:
            for host, proto in refs_in(cmd_part):
                tgt = hosts.get(host)
                if tgt and tgt != nid:
                    b.link(nid, tgt, proto)
                    found.add(tgt)
        deps = svc.get("depends_on") or []
        deps = list(deps.keys()) if isinstance(deps, dict) else deps
        links = [str(l).split(":")[0] for l in svc.get("links") or []]
        for d in list(deps) + links:
            tgt = hosts.get(d)
            if tgt and tgt not in found:
                b.link(nid, tgt, None)
                b.assume(f"{name} → {d}: only declared in depends_on/links; protocol and purpose "
                         f"are guesses.")
        ports = [str(p) for p in svc.get("ports") or []]
        node = b.nodes[nid]
        if ports and node["kind"] in ("client", "gateway", "service"):
            if users is None:
                users = b.node("users", b.v["users"], "person", desc=b.v["users_desc"])
            proto = "HTTPS" if any(re.search(r"(^|:)443(\D|$)", p) for p in ports) else "HTTP"
            b.edge(users, nid, b.v["uses"], proto)
    if users is None:
        b.assume("No service publishes a port for an application: add the people or systems "
                 "that call it.")
    return b.spec(title or f"Container diagram: {project}",
                  f"C4 level 2 · from {os.path.basename(path)}", os.path.basename(path))


# --------------------------------------------------------------------------
# Kubernetes
# --------------------------------------------------------------------------
WORKLOADS = {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob", "ReplicaSet", "Pod"}


def k8s_docs(paths):
    files = []
    for p in paths:
        if os.path.isdir(p):
            files += sorted(glob.glob(os.path.join(p, "**", "*.y*ml"), recursive=True))
        else:
            files.append(p)
    docs = []
    for fp in files:
        with open(fp, encoding="utf-8") as f:
            for d in yaml.safe_load_all(f):
                if isinstance(d, dict) and d.get("kind") == "List":
                    docs += [i for i in d.get("items") or [] if isinstance(i, dict)]
                elif isinstance(d, dict) and d.get("kind"):
                    docs.append(d)
    return docs, files


def pod_spec(doc):
    spec = doc.get("spec") or {}
    if doc["kind"] == "Pod":
        return spec
    if doc["kind"] == "CronJob":
        spec = ((spec.get("jobTemplate") or {}).get("spec") or {})
    return ((spec.get("template") or {}).get("spec") or {})


def pod_labels(doc):
    if doc["kind"] == "Pod":
        return (doc.get("metadata") or {}).get("labels") or {}
    spec = doc.get("spec") or {}
    if doc["kind"] == "CronJob":
        spec = (spec.get("jobTemplate") or {}).get("spec") or {}
    return ((spec.get("template") or {}).get("metadata") or {}).get("labels") or {}


def import_k8s(paths, b, title=None):
    docs, files = k8s_docs(paths)
    if not docs:
        raise ValueError("no Kubernetes objects found")
    ns_of = lambda d: (d.get("metadata") or {}).get("namespace") or "default"   # noqa: E731
    name_of = lambda d: (d.get("metadata") or {}).get("name") or "unnamed"     # noqa: E731
    workloads = [d for d in docs if d["kind"] in WORKLOADS]
    namespaces = sorted({ns_of(d) for d in workloads})
    multi_ns = len(namespaces) > 1
    b.boundary("cluster", "Kubernetes cluster", "Cluster")
    for ns in namespaces:
        b.boundary(f"ns-{ns}", f"namespace {ns}", "Namespace", parent="cluster")
    configmaps = {(ns_of(d), name_of(d)): d.get("data") or {} for d in docs if d["kind"] == "ConfigMap"}
    wl_ids = {}
    for d in workloads:
        ns, name = ns_of(d), name_of(d)
        containers = pod_spec(d).get("containers") or []
        image = containers[0].get("image") if containers else None
        kind, tech = kind_of(image, name)
        reps = (d.get("spec") or {}).get("replicas")
        desc = d["kind"] + (f" ×{reps}" if isinstance(reps, int) and reps > 1 else "")
        tech_label = tech or short_image(image)
        if tech and image and ":" in (short_image(image) or ""):
            tech_label = f"{tech} {short_image(image).split(':')[-1]}"
        nid = f"{ns}-{name}" if multi_ns else name
        wl_ids[(ns, name)] = b.node(nid, name, kind, tech_label, desc, boundary=f"ns-{ns}")
    # Services -> workloads, and the DNS names that reach them
    hosts, svc_target = {}, {}
    for s in (d for d in docs if d["kind"] == "Service"):
        ns, name = ns_of(s), name_of(s)
        sel = (s.get("spec") or {}).get("selector") or {}
        targets = [wl_ids[(ns_of(w), name_of(w))] for w in workloads if ns_of(w) == ns and sel
                   and all(pod_labels(w).get(k) == v for k, v in sel.items())]
        if not targets:
            continue
        svc_target[(ns, name)] = targets[0]
        for h in (name, f"{name}.{ns}", f"{name}.{ns}.svc", f"{name}.{ns}.svc.cluster.local"):
            hosts[(ns, h)] = targets[0]
            if h != name:
                hosts[("*", h)] = targets[0]
        stype = (s.get("spec") or {}).get("type")
        if stype in ("LoadBalancer", "NodePort"):
            users = b.node("users", b.v["users"], "person", desc=b.v["users_desc"])
            b.edge(users, targets[0], b.v["uses"], None)
            b.assume(f"Service {name} is {stype}: drawn as reachable by users directly.")

    def resolve(ns, host):
        return hosts.get((ns, host)) or hosts.get(("*", host))

    for d in workloads:
        ns, name = ns_of(d), name_of(d)
        src = wl_ids[(ns, name)]
        found = set()
        for c in pod_spec(d).get("containers") or []:
            values = []
            for e in c.get("env") or []:
                vf = e.get("valueFrom") or {}
                if "value" in e:
                    values.append((e.get("name", ""), str(e["value"])))
                elif vf.get("configMapKeyRef"):
                    ref = vf["configMapKeyRef"]
                    values.append((e.get("name", ""), str(configmaps.get((ns, ref.get("name")), {}).get(ref.get("key"), ""))))
                elif vf.get("secretKeyRef"):
                    values.append((e.get("name", ""), None))      # unreadable on purpose
            for ef in c.get("envFrom") or []:
                cm = (ef.get("configMapRef") or {}).get("name")
                for k, v in configmaps.get((ns, cm), {}).items():
                    values.append((k, str(v)))
            for arg in (c.get("args") or []) + (c.get("command") or []):
                values.append(("", str(arg)))
            for var, val in values:
                if val is None:
                    for pat, kind in ENV_NAME_KIND:
                        if re.search(pat, var, re.I):
                            cands = [n for n in b.nodes.values() if n["kind"] == kind and n["id"] != src]
                            if len(cands) == 1:
                                b.link(src, cands[0]["id"], None,
                                       f"{name} → {cands[0]['label']}: inferred from the name of "
                                       f"secret variable {var} (its value isn't readable).")
                                found.add(cands[0]["id"])
                            break
                    continue
                for host, proto in refs_in(val):
                    tgt = resolve(ns, host)
                    if tgt and tgt != src and tgt not in found:
                        b.link(src, tgt, proto)
                        found.add(tgt)
    # Ingress
    for ing in (d for d in docs if d["kind"] == "Ingress"):
        ns = ns_of(ing)
        spec = ing.get("spec") or {}
        tls = bool(spec.get("tls"))
        iid = b.node(f"ingress-{name_of(ing)}", f"Ingress {name_of(ing)}", "gateway",
                     spec.get("ingressClassName") or "Ingress", boundary=f"ns-{ns}")
        users = b.node("users", b.v["users"], "person", desc=b.v["users_desc"])
        b.edge(users, iid, b.v["uses"], "HTTPS" if tls else "HTTP")
        for rule in spec.get("rules") or []:
            for p in ((rule.get("http") or {}).get("paths") or []):
                svc = ((p.get("backend") or {}).get("service") or {}).get("name")
                tgt = svc_target.get((ns, svc))
                if tgt:
                    route = f"{rule.get('host', '')}{p.get('path', '/')}"
                    b.edge(iid, tgt, f"{b.v['route'].split()[0]} {route}", "HTTP")
    if not any(n["kind"] == "person" for n in b.nodes.values()):
        b.assume("No Ingress or LoadBalancer Service found: add the people or systems that call "
                 "the cluster.")
    if not multi_ns:            # one namespace: its box adds nothing inside the cluster box
        for n in b.nodes.values():
            if n.get("boundary", "").startswith("ns-"):
                n["boundary"] = "cluster"
        b.boundaries = OrderedDict((k, v) for k, v in b.boundaries.items() if k == "cluster")
    src = ", ".join(os.path.basename(f) for f in files[:3]) + (" …" if len(files) > 3 else "")
    return b.spec(title or "Container diagram: Kubernetes workloads",
                  f"From Kubernetes manifests ({src})", src)


# --------------------------------------------------------------------------
# Terraform (terraform show -json)
# --------------------------------------------------------------------------
# type: (kind, technology label, attribute that holds the display name)
TF_TYPES = {
    "aws_cloudfront_distribution": ("cdn", "CloudFront", None),
    "aws_lb": ("lb", "ALB", "name"), "aws_alb": ("lb", "ALB", "name"), "aws_elb": ("lb", "ELB", "name"),
    "aws_api_gateway_rest_api": ("gateway", "API Gateway", "name"),
    "aws_apigatewayv2_api": ("gateway", "API Gateway", "name"),
    "aws_ecs_service": ("service", "ECS", "name"), "aws_lambda_function": ("function", "Lambda", "function_name"),
    "aws_instance": ("service", "EC2", None), "aws_autoscaling_group": ("service", "EC2 Auto Scaling", "name"),
    "aws_eks_cluster": ("system", "EKS", "name"), "aws_apprunner_service": ("service", "App Runner", "service_name"),
    "aws_db_instance": ("database", "RDS", "identifier"), "aws_rds_cluster": ("database", "Aurora", "cluster_identifier"),
    "aws_dynamodb_table": ("database", "DynamoDB", "name"),
    "aws_elasticache_cluster": ("cache", "ElastiCache", "cluster_id"),
    "aws_elasticache_replication_group": ("cache", "ElastiCache", "replication_group_id"),
    "aws_sqs_queue": ("queue", "SQS", "name"), "aws_sns_topic": ("topic", "SNS", "name"),
    "aws_kinesis_stream": ("topic", "Kinesis", "name"), "aws_msk_cluster": ("topic", "MSK (Kafka)", "cluster_name"),
    "aws_cloudwatch_event_bus": ("topic", "EventBridge", "name"),
    "aws_s3_bucket": ("storage", "S3", "bucket"),
    "aws_opensearch_domain": ("search", "OpenSearch", "domain_name"),
    "aws_elasticsearch_domain": ("search", "Elasticsearch", "domain_name"),
    "aws_cognito_user_pool": ("external", "Cognito", "name"),
    "google_cloud_run_service": ("service", "Cloud Run", "name"), "google_cloud_run_v2_service": ("service", "Cloud Run", "name"),
    "google_cloudfunctions2_function": ("function", "Cloud Functions", "name"),
    "google_sql_database_instance": ("database", "Cloud SQL", "name"), "google_spanner_instance": ("database", "Spanner", "name"),
    "google_redis_instance": ("cache", "Memorystore", "name"), "google_pubsub_topic": ("topic", "Pub/Sub", "name"),
    "google_storage_bucket": ("storage", "Cloud Storage", "name"), "google_compute_instance": ("service", "Compute Engine", "name"),
    "azurerm_linux_web_app": ("service", "App Service", "name"), "azurerm_container_app": ("service", "Container Apps", "name"),
    "azurerm_linux_function_app": ("function", "Azure Functions", "name"),
    "azurerm_postgresql_flexible_server": ("database", "Azure PostgreSQL", "name"),
    "azurerm_mssql_server": ("database", "Azure SQL", "name"), "azurerm_cosmosdb_account": ("database", "Cosmos DB", "name"),
    "azurerm_redis_cache": ("cache", "Azure Cache for Redis", "name"),
    "azurerm_servicebus_queue": ("queue", "Service Bus", "name"), "azurerm_servicebus_topic": ("topic", "Service Bus", "name"),
    "azurerm_eventhub": ("topic", "Event Hubs", "name"), "azurerm_storage_account": ("storage", "Storage Account", "name"),
}
# attributes whose values identify a resource when other resources mention it
TF_IDENT_KEYS = ("arn", "id", "endpoint", "address", "dns_name", "url", "bucket", "name",
                 "bucket_regional_domain_name", "bucket_domain_name", "primary_endpoint_address",
                 "reader_endpoint", "configuration_endpoint_address", "invoke_arn", "function_name",
                 "cluster_identifier", "identifier", "fqdn", "connection_name", "self_link")
# read to find connections or boundaries, not drawn as boxes themselves
TF_RELATION_TYPES = {"aws_vpc", "aws_subnet", "aws_lb_listener", "aws_lb_target_group",
                     "aws_lb_target_group_attachment", "aws_ecs_task_definition",
                     "aws_lambda_event_source_mapping", "aws_sns_topic_subscription",
                     "aws_apigatewayv2_integration", "aws_api_gateway_integration"}
REGION = re.compile(r"arn:aws[\w-]*:[\w-]+:([a-z]{2}-[a-z]+-\d):")


def tf_resources(module):
    out = [r for r in module.get("resources") or [] if r.get("mode", "managed") == "managed"]
    for child in module.get("child_modules") or []:
        out += tf_resources(child)
    return out


def walk_strings(v):
    if isinstance(v, str):
        yield v
        if v[:1] in "[{":                  # JSON-encoded attributes (ECS container definitions)
            try:
                yield from walk_strings(json.loads(v))
            except ValueError:
                pass
    elif isinstance(v, dict):
        for x in v.values():
            yield from walk_strings(x)
    elif isinstance(v, list):
        for x in v:
            yield from walk_strings(x)


def env_strings(rtype, vals, by_arn):
    """Configuration strings a compute resource reads (env vars), skipping secret-looking ones."""
    out = []

    def add_env(pairs):
        for k, v in pairs:
            if not SECRET_NAME.search(str(k)) and isinstance(v, str):
                out.append(v)
    if rtype == "aws_lambda_function":
        for env in vals.get("environment") or []:
            add_env((env.get("variables") or {}).items())
    elif rtype == "aws_ecs_service":
        td = by_arn.get(vals.get("task_definition"))
        if td:
            try:
                cdefs = json.loads(td["values"].get("container_definitions") or "[]")
            except ValueError:
                cdefs = []
            for c in cdefs:
                add_env((e.get("name"), e.get("value")) for e in c.get("environment") or [])
    else:
        for env in (vals.get("env") or vals.get("app_settings") or []):
            if isinstance(env, dict):
                add_env(env.items() if "name" not in env else [(env.get("name"), env.get("value"))])
    return out


def import_terraform(path, b, title=None):
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    root = ((doc.get("values") or {}).get("root_module")
            or (doc.get("planned_values") or {}).get("root_module"))
    if root is None:
        raise ValueError(f"{path}: not 'terraform show -json' output (no values.root_module)")
    res = tf_resources(root)
    by_addr = {r["address"]: r for r in res}
    by_arn = {}
    for r in res:
        for k in ("arn", "id"):
            v = (r.get("values") or {}).get(k)
            if isinstance(v, str):
                by_arn[v] = r
    regions = {m for r in res for s in walk_strings(r.get("values") or {}) for m in REGION.findall(s)}
    region = sorted(regions)[0] if len(regions) == 1 else None
    vpcs = [r for r in res if r["type"] in ("aws_vpc",)]
    subnets = {r["values"].get("id"): r["values"].get("vpc_id") for r in res if r["type"] == "aws_subnet"}
    if region:
        b.boundary("region", f"AWS {region}", "Region")
    if len(vpcs) == 1:
        v = vpcs[0]["values"]
        b.boundary("vpc", f"VPC {v.get('cidr_block', '')}".strip(), "Network",
                   parent="region" if region else None)
    ignored, idx, ids = {}, {}, {}
    for r in res:
        if r["type"] not in TF_TYPES:
            if r["type"] not in TF_RELATION_TYPES:
                ignored[r["type"]] = ignored.get(r["type"], 0) + 1
            continue
        kind, tech, name_key = TF_TYPES[r["type"]]
        vals = r.get("values") or {}
        label = (vals.get(name_key) if name_key else None) or r["name"]
        if r["type"] in ("aws_db_instance", "aws_rds_cluster") and vals.get("engine"):
            tech = f"{tech} {vals['engine'].replace('aurora-', '')}"
        elif r["type"].startswith("aws_elasticache") and vals.get("engine"):
            tech = f"{tech} {vals['engine'].title()}"
        elif r["type"] == "aws_lambda_function" and vals.get("runtime"):
            tech = f"Lambda {vals['runtime']}"
        elif r["type"] == "aws_ecs_service":
            tech = f"ECS {(vals.get('launch_type') or '').title()}".strip()
            td = by_arn.get(vals.get("task_definition"))
            img = None
            if td:
                try:
                    img = short_image(json.loads(td["values"].get("container_definitions") or "[]")[0]["image"])
                except (ValueError, IndexError, KeyError):
                    img = None
            if img:
                tech = f"{tech} · {img}"
        elif r["type"] in ("aws_lb", "aws_alb") and vals.get("load_balancer_type") == "network":
            tech = "NLB"
        desc = None
        count = vals.get("desired_count")
        if isinstance(count, int) and count > 1:
            desc = f"×{count} tasks"
        in_vpc = any(subnets.get(s) for s in walk_strings({k: vals.get(k) for k in
                     ("subnets", "subnet_id", "subnet_ids", "network_configuration", "vpc_config")}))
        in_vpc = in_vpc or bool(vals.get("db_subnet_group_name") or vals.get("subnet_group_name")
                                or vals.get("vpc_id"))
        boundary = ("vpc" if in_vpc and len(vpcs) == 1 else
                    "region" if region and r["type"] != "aws_cloudfront_distribution" else None)
        nid = b.node(f"{r['type'].split('_', 1)[1]}-{r['name']}" if r["name"] in ids.values() else r["name"],
                     label, kind, tech, desc, boundary)
        ids[r["address"]] = nid
        for k in TF_IDENT_KEYS:
            v = vals.get(k)
            if isinstance(v, str) and len(v) > 3:
                idx[v] = nid
        if r["type"] == "aws_s3_bucket" and vals.get("bucket"):
            idx[f"{vals['bucket']}.s3.amazonaws.com"] = nid
    by_type = lambda t: [r for r in res if r["type"] == t]   # noqa: E731
    # load balancer -> services, through listeners and target groups
    tg_to_svc = {}
    for r in by_type("aws_ecs_service"):
        for lb in r["values"].get("load_balancer") or []:
            tg_to_svc.setdefault(lb.get("target_group_arn"), []).append(ids[r["address"]])
    listeners = by_type("aws_lb_listener")
    for li in listeners:
        lb = by_arn.get(li["values"].get("load_balancer_arn"))
        for act in li["values"].get("default_action") or []:
            for svc in tg_to_svc.get(act.get("target_group_arn"), []):
                if lb and lb["address"] in ids:
                    b.edge(ids[lb["address"]], svc, b.v["route"], li["values"].get("protocol"))
    if not listeners:
        lbs = [r for r in res if r["type"] in ("aws_lb", "aws_alb")]
        if len(lbs) == 1:
            for svcs in tg_to_svc.values():
                for svc in svcs:
                    b.edge(ids[lbs[0]["address"]], svc, b.v["route"], "HTTP")
    # event sources (the Lambda poller pulls: function -> source)
    for m in by_type("aws_lambda_event_source_mapping"):
        fn = idx.get(m["values"].get("function_name"))
        src = idx.get(m["values"].get("event_source_arn"))
        if fn and src:
            b.edge(fn, src, b.v["consume"], b.nodes[src].get("tech"), "async")
    # SNS subscriptions to resources (e-mail/HTTP endpoints are skipped: they can be personal)
    for s in by_type("aws_sns_topic_subscription"):
        topic, dst = idx.get(s["values"].get("topic_arn")), idx.get(s["values"].get("endpoint"))
        if topic and dst:
            b.edge(topic, dst, b.v["deliver"], "SNS", "async")
    # API Gateway integrations -> Lambda
    for t in ("aws_apigatewayv2_integration", "aws_api_gateway_integration"):
        for it in by_type(t):
            uri = it["values"].get("integration_uri") or it["values"].get("uri") or ""
            api = idx.get(it["values"].get("api_id") or it["values"].get("rest_api_id"))
            fn = next((nid for k, nid in idx.items() if k.startswith("arn:") and k in uri), None)
            if api and fn:
                b.edge(api, fn, b.v["call"], "HTTPS")
    # CloudFront origins
    for cf in by_type("aws_cloudfront_distribution"):
        for o in cf["values"].get("origin") or []:
            dom = o.get("domain_name") or ""
            tgt = idx.get(dom) or next((nid for k, nid in idx.items() if len(k) > 6 and k in dom), None)
            if tgt and cf["address"] in ids:
                verb = b.v["serve"] if b.nodes[tgt]["kind"] == "storage" else b.v["forward"]
                b.edge(ids[cf["address"]], tgt, verb, "HTTPS")
    # configuration that names another resource (env vars of services and functions)
    for r in res:
        if r["address"] not in ids or b.nodes[ids[r["address"]]]["kind"] not in ("service", "function", "worker"):
            continue
        src = ids[r["address"]]
        for s in env_strings(r["type"], r.get("values") or {}, by_arn):
            tgt = idx.get(s) or next((nid for k, nid in idx.items()
                                      if len(k) > 8 and not k.startswith("arn:") and k in s), None)
            if tgt and tgt != src:
                b.link(src, tgt, None)
    entries = [ids[r["address"]] for r in by_type("aws_cloudfront_distribution")]
    if not entries:
        entries = [ids[r["address"]] for r in res if r["type"] in ("aws_lb", "aws_alb")
                   and not r["values"].get("internal")] + \
                  [ids[r["address"]] for r in res if r["type"] in ("aws_api_gateway_rest_api", "aws_apigatewayv2_api")]
    if entries:
        users = b.node("users", b.v["users"], "person", desc=b.v["users_desc"])
        for e in entries:
            b.edge(users, e, b.v["uses"], "HTTPS")
    else:
        b.assume("No public entry point (CloudFront, internet-facing load balancer, API Gateway) "
                 "found: add who calls the system.")
    if ignored:
        b.assume("Not drawn (no box for these types): " +
                 ", ".join(f"{k} ×{v}" if v > 1 else k for k, v in sorted(ignored.items())))
    lonely = [n["label"] for n in b.nodes.values()
              if n["kind"] != "person" and not any(n["id"] in (e["from"], e["to"]) for e in b.edges.values())]
    if lonely:
        b.assume("No connection found for: " + ", ".join(lonely) +
                 ". Terraform rarely says who talks to whom; add those arrows.")
    return b.spec(title or "Deployment diagram: " + (os.path.basename(os.path.dirname(os.path.abspath(path))) or "infrastructure"),
                  "From terraform show -json" + (f" · {region}" if region else ""), os.path.basename(path))


# --------------------------------------------------------------------------
def detect(paths):
    p = paths[0]
    if os.path.isdir(p):
        if any(os.path.exists(os.path.join(p, n)) for n in
               ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml")):
            return "compose"
        if glob.glob(os.path.join(p, "**", "*.tf"), recursive=True) and not glob.glob(os.path.join(p, "**", "*.y*ml"), recursive=True):
            return "terraform-hcl"
        return "k8s"
    if p.endswith(".json"):
        return "terraform"
    if p.endswith(".tf"):
        return "terraform-hcl"
    if yaml is None:
        return "yaml"
    with open(p, encoding="utf-8") as f:
        first = next((d for d in yaml.safe_load_all(f) if isinstance(d, dict)), {})
    if "services" in first and "apiVersion" not in first:
        return "compose"
    if "apiVersion" in first or first.get("kind"):
        return "k8s"
    raise ValueError(f"{p}: can't tell the format; pass --format")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+", help="compose file, manifest file/folder, or terraform JSON")
    ap.add_argument("-o", "--out", help="write the spec here (default: print it)")
    ap.add_argument("--format", choices=["auto", "compose", "k8s", "terraform"], default="auto")
    ap.add_argument("--lang", default="en", help="en (default) or pt-BR, for labels")
    ap.add_argument("--title")
    a = ap.parse_args()
    for p in a.paths:
        if not os.path.exists(p):
            print(f"Not found: {p}", file=sys.stderr)
            sys.exit(2)
    lang = {"pt": "pt-BR", "pt-br": "pt-BR"}.get(a.lang.lower(), a.lang)
    b = SpecBuilder(lang)
    try:
        fmt = detect(a.paths) if a.format == "auto" else a.format
        if fmt == "terraform-hcl":
            raise ValueError("Terraform .tf files aren't read directly. In the Terraform folder run "
                             "`terraform show -json > tf.json` (after apply), or "
                             "`terraform plan -out plan.bin && terraform show -json plan.bin > tf.json`, "
                             "then pass tf.json.")
        if fmt in ("compose", "k8s", "yaml") and yaml is None:
            raise ValueError("Reading YAML needs PyYAML: pip install pyyaml")
        if fmt == "compose":
            spec = import_compose(a.paths[0], b, a.title)
        elif fmt == "k8s":
            spec = import_k8s(a.paths, b, a.title)
        else:
            spec = import_terraform(a.paths[0], b, a.title)
    except (OSError, ValueError, KeyError, TypeError) as ex:
        print(f"Import error: {ex}", file=sys.stderr)
        sys.exit(2)
    text = json.dumps(spec, indent=2, ensure_ascii=False)
    for leak in EMAIL.findall(text):             # last line of defence against personal data
        text = text.replace(leak, "[email removed]")
    report = sys.stderr if not a.out else sys.stdout
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)
    print(f"Imported {fmt}: {len(spec['nodes'])} boxes, {len(spec['edges'])} arrows, "
          f"{len(spec.get('boundaries', []))} boundaries" + (f" → {a.out}" if a.out else ""), file=report)
    if spec["_assumptions"]:
        print("ASSUMPTIONS to check before drawing:", file=report)
        for x in spec["_assumptions"]:
            print(f"  - {x}", file=report)


if __name__ == "__main__":
    main()
