from app.controller import Ec2Controller


class FakeEc2:
    def __init__(self, state):
        self.s, self.calls = state, []

    def describe_instances(self, InstanceIds):
        return {"Reservations": [{"Instances": [{"State": {"Name": self.s}}]}]}

    def start_instances(self, InstanceIds):
        self.calls.append("start")
        self.s = "pending"

    def stop_instances(self, InstanceIds):
        self.calls.append("stop")


def test_stopped_instance_is_started_once():
    ec2 = FakeEc2("stopped")
    c = Ec2Controller("i-123", "http://127.0.0.1:9/health", ec2=ec2)
    assert c.ensure_started() == "warming"
    assert c.ensure_started() == "warming"
    assert ec2.calls == ["start"]


def test_running_but_not_healthy_is_warming():
    c = Ec2Controller("i-123", "http://127.0.0.1:9/health", ec2=FakeEc2("running"))
    assert c.state() == "warming"


def test_stopping_instance_waits():
    ec2 = FakeEc2("stopping")
    assert Ec2Controller("i-1", "http://127.0.0.1:9/health", ec2=ec2).ensure_started() == "warming"
    assert ec2.calls == []
