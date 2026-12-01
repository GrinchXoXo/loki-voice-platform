# Security

## Threat model (short)

| Threat | Control |
|---|---|
| Someone streams without paying | Worker accepts only HMAC-signed tickets with an expiry and a seconds cap; it holds no DB access and can't mint time. |
| Client under-reports usage | Usage comes from the worker, never the client. Client `/complete` charges 0 if the worker never reported. |
| Replayed / duplicated ticket | One live connection per session id (`4409`); tickets expire 60 s after issue; one live session per user. |
| Forged billing callback | `/internal/*` is 404 at the edge, reachable only over the tunnel, and requires an HMAC over the body with a domain-separated key (`internal:` prefix) so a ticket MAC can't be replayed as a callback. |
| GPU box compromised | No inbound ports, no DB credentials, no cloud credentials beyond SSM. Blast radius: the ticket secret (rotate, redeploy both planes). |
| Cloud controller key leaked | IAM policy allows Describe/Start/Stop on **one instance ARN**. Worst case: someone turns the GPU on (Budget + idle alarm catch it). |
| Runaway GPU bill | API reaper, worker dead-man switch, stop-on-shutdown, CloudWatch idle stop, AWS Budget alerts. |
| SSH brute force | SSH allowed only from admin CIDRs (Terraform validation forbids `0.0.0.0/0`), key-only. AWS: no SSH at all. |
| Secrets in git | gitleaks in CI and pre-commit; `.env`, `*.tfvars`, `*.tfstate` ignored; Terraform never creates secrets. |
| Vulnerable dependencies / images | Dependabot (pip, Docker, Actions, Terraform); Trivy fails CI on fixable critical CVEs; images run as UID 10001. |
| Supply chain | Release images carry SBOM + SLSA provenance attestations; deploys pin a version and a known SSH host key. |
| Admin console abuse | Firebase ID token with verified email in an allow-list; every admin action written to an audit log. |
| Impersonation with cloned voices | Product policy: catalogue of consented voices; uploads only with the speaker's permission; Terms forbid impersonation and fraud. |

## Secret inventory

| Secret | Lives in | Rotation |
|---|---|---|
| `TICKET_SECRET` (≥32 bytes) | control plane env, worker env | Rotate both, restart both; in-flight tickets expire in 60 s |
| Database URL | control plane env | Per incident or quarterly |
| Firebase service account | control plane, `/opt/loki/secrets/`, `0600` | On staff change |
| Payment provider keys | control plane env | Provider dashboard |
| AWS controller access key | control plane env | 90 days |
| WireGuard private keys | each box, `/etc/wireguard/*.key`, `0600`, generated on the box | On compromise; never copied |

Operational rules learned the hard way: never paste keys or connection strings into chats, tickets or logs;
print key **names** only when checking config; live payment keys are entered through hidden prompts.

## Checkov findings accepted

| Check | Reason |
|---|---|
| CKV_AWS_126 (detailed monitoring) | Cost; 5-min metrics suffice for the idle alarm |
| CKV_AWS_88 (public IP on instance) | Needed for egress without a NAT gateway ($32/mo); no ingress rules exist |
