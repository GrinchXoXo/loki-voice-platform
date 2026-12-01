# Infrastructure and cost

## Where things run

| Component | Provider | Size | Monthly cost |
|---|---|---|---|
| Control plane VM (Caddy, API, Postgres, WireGuard hub, Prometheus) | Oracle Cloud Always Free | A1.Flex 2 OCPU / 12 GB, 100 GB boot | $0 |
| GPU worker | AWS EC2 on demand | g4dn.xlarge, 80 GB gp3 | ~$0.59 per running hour + ~$6.40 disk |
| Object storage (voice profiles, uploads) | Backblaze B2 | < 10 GB | $0 (free tier) |
| Marketing site, admin console | Cloudflare Pages | static | $0 |
| Auth | Firebase Authentication | email/password | $0 at this scale |
| Terraform state | OCI Object Storage (S3-compatible) | KB | $0 |
| Container registry | GHCR | | $0 (public images) |

**Cost per call-hour ≈ $0.59** plus ~10 min of idle tail per burst. Stopped hours cost only the disk.
A monthly AWS Budget (default $30) emails at 80% and 100%.

## Networks

```
Internet ──443──► Caddy (OCI VM, public IP)
                    │  /v1/*      → 127.0.0.1:8000 (API)
                    │  /worker/*  → 10.77.0.2:8765 (over wg0)
                    │  /internal/*, /metrics → 404
                    └─ wg0 10.77.0.1/24 ◄══ udp/51820 ══ GPU worker 10.77.0.2 (no inbound SG rules)
```

- OCI security list: 80, 443 from anywhere; 51820/udp from anywhere (WireGuard is silent to unauthenticated
  packets); 22 only from `admin_cidrs` (Terraform rejects `0.0.0.0/0`).
- AWS security group: **no ingress rules**. Operator access is AWS SSM Session Manager.
- `ufw` on the VM mirrors the security list (defence in depth against a mis-edited security list).

## Terraform layout

```
infra/terraform/
  modules/oci-control-plane   VCN, subnet, IGW, routes, security list, A1 instance, cloud-init
  modules/aws-gpu-worker      instance (IMDSv2, encrypted gp3, stop-on-shutdown), zero-ingress SG,
                              SSM role, least-privilege controller user, CloudWatch idle backstop, Budget
  modules/cloudflare-pages    Pages projects for the site and admin console
  envs/prod                   composition + S3-compatible remote state on OCI Object Storage
```

What Terraform deliberately does **not** manage:

- **Secrets.** No access keys, WireGuard private keys or `.env` values are created by Terraform, so none end up in
  state. WireGuard keys are generated on each box at first boot; only public keys are exchanged.
- **The worker's power state.** The API starts and stops it; Terraform ignores that drift.
- **Application rollout.** Images are released by CI and rolled out by `deploy/scripts/rollout.sh`
  (health-gated, automatic rollback). Infra changes and app changes have different blast radii.

## Capacity

One T4 = one live call. Scaling out is a second worker behind the same tunnel (`10.77.0.3`) and a
least-loaded pick in the controller; the ticket and close-code contract already supports it. The trigger is
the `SessionsRejectedBusy` alert, not a guess.
