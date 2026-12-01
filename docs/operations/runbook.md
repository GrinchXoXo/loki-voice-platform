# Runbook

## First deploy

1. **Remote state**: create an OCI Object Storage bucket `loki-tfstate` and a Customer Secret Key (S3 compatible).
   `cp infra/terraform/envs/prod/backend.hcl.example backend.hcl`, fill in, `terraform init -backend-config=backend.hcl`.
2. **Control plane**: `terraform apply -target=module.control_plane`. Point the API DNS record at the output IP.
3. **WireGuard hub key**: `ssh` in, `sudo cat /etc/wireguard/hub.pub`. Put it in `wireguard_hub_public_key`.
4. **Worker**: `terraform apply`. Then read the worker's public key:
   `aws ssm start-session --target <id>` → `journalctl -t loki-bootstrap`.
   Add it as the `[Peer]` in the hub's `/etc/wireguard/wg0.conf` (template in `deploy/wireguard/`), `systemctl restart wg-quick@wg0`.
   Check: `sudo wg show` shows a recent handshake; `curl http://10.77.0.2:8765/health` from the hub.
5. **Controller key**: create an access key for the `*-controller` IAM user **in the console**, put it in the control
   plane env (never in Terraform). Set `WORKER_CONTROLLER=aws`, `AWS_WORKER_INSTANCE_ID=<output>`.
6. **App**: tag a release (`git tag v0.1.0 && git push --tags`), then run the *Deploy control plane* workflow with
   that version. It backs up the DB, migrates, swaps, health-checks and rolls back on failure.
7. Stop the worker; make a test call; watch it go stopped → warming → live → stopped (Grafana "Worker ready").

## Routine

| Task | How |
|---|---|
| Deploy a new API version | Actions → *Deploy control plane* → version |
| Roll back | Re-run deploy with the previous version (DB backups in `/opt/loki/backups`) |
| Rotate `TICKET_SECRET` | Update both envs, restart API then worker; live calls drop once |
| Check the GPU is off | `aws ec2 describe-instances --instance-ids <id> --query 'Reservations[].Instances[].State.Name'` |
| Grant minutes / refund | Admin console (audited) |

## Incidents

**Calls stutter / robotic** → Grafana "Engine time per frame". p95 > 15 ms means the GPU can't keep up: check
`nvidia-smi` for a second process, check `loki_worker_live_sessions` ≤ capacity. Network jitter shows as client
underruns instead (Android logs `playout underrun`).

**"Busy right now" reports** → `loki_worker_closes_total{code="4429"}`. One user can hold the only GPU; decide
between a second worker or a per-session time cap.

**Worker stuck warming** → from the hub: `wg show` (handshake?), `curl 10.77.0.2:8765/health`. No handshake: the
worker's public IP changed and keepalive failed; restart `wg-quick@wg0` on the worker via SSM.

**GPU running with no sessions** (`WorkerUpWithNoSessions`) → stop it now (`aws ec2 stop-instances`), then find
which layer failed: API reaper logs, worker idle-exit logs, CloudWatch alarm state.

**Sessions ended but nothing billed** → worker logs `usage report … failed after retries`. The API reaper settles
sessions older than their allowance + 15 min at **zero** (no evidence, no charge); check `/internal` is reachable over
the tunnel (not through the edge).

## Lessons from production

- Never paste connection strings or keys into chats or tickets; one leak forced a database password reset.
- Windows line endings broke `patch` on the server; deploy whole files with checksums instead.
- Live payment keys go in through hidden prompts, never on a command line (shell history).
- The first inference after model load took 16 s on a T4; `/health` must report ready only after a warm-up call.
