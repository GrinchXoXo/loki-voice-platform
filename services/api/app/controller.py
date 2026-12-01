"""Worker lifecycle: the GPU box is off until someone needs it.

`ensure_started()` never blocks a request. It returns the current state; the API answers
202 "warming" and the client polls. A background reaper stops the box after
WORKER_IDLE_STOP_SECONDS with no live session. The worker also powers itself off when
idle (a dead-man switch), so a crashed control plane can't leave a GPU running.
"""

from __future__ import annotations

import logging
from typing import Literal, Protocol

import httpx

State = Literal["ready", "warming", "stopped"]
log = logging.getLogger("loki.controller")


class WorkerController(Protocol):
    def ensure_started(self) -> State: ...
    def stop(self) -> None: ...
    def state(self) -> State: ...


class LocalController:
    """Docker Compose / dev: the worker container is always up."""

    def __init__(self, health_url: str):
        self.health_url = health_url

    def state(self) -> State:
        try:
            return "ready" if httpx.get(self.health_url, timeout=2).status_code == 200 else "warming"
        except httpx.HTTPError:
            return "warming"

    def ensure_started(self) -> State:
        return self.state()

    def stop(self) -> None:
        log.info("local controller: stop is a no-op")


class Ec2Controller:
    """Production: one on-demand GPU instance, reached only over WireGuard.

    The IAM policy attached to the control plane allows exactly
    ec2:DescribeInstances, ec2:StartInstances and ec2:StopInstances on this one
    instance ARN (see infra/terraform/modules/aws-gpu-worker).
    """

    def __init__(self, instance_id: str, health_url: str, ec2=None):
        if ec2 is None:
            import boto3  # optional dependency: pip install loki-api[aws]

            ec2 = boto3.client("ec2")
        self.ec2, self.instance_id, self.health_url = ec2, instance_id, health_url

    def _ec2_state(self) -> str:
        r = self.ec2.describe_instances(InstanceIds=[self.instance_id])
        return r["Reservations"][0]["Instances"][0]["State"]["Name"]

    def state(self) -> State:
        s = self._ec2_state()
        if s != "running":
            return "warming" if s == "pending" else "stopped"
        try:  # running is not enough: the model must be loaded and warmed up
            return "ready" if httpx.get(self.health_url, timeout=2).status_code == 200 else "warming"
        except httpx.HTTPError:
            return "warming"

    def ensure_started(self) -> State:
        s = self.state()
        if s == "stopped":
            if self._ec2_state() == "stopping":
                return "warming"  # can't start until fully stopped; client keeps polling
            log.info("starting worker %s", self.instance_id)
            self.ec2.start_instances(InstanceIds=[self.instance_id])
            return "warming"
        return s

    def stop(self) -> None:
        log.info("stopping idle worker %s", self.instance_id)
        self.ec2.stop_instances(InstanceIds=[self.instance_id])


def build(kind: str, health_url: str, instance_id: str = "") -> WorkerController:
    if kind == "aws":
        return Ec2Controller(instance_id, health_url)
    return LocalController(health_url)
