"""Tests for config-session handling, using a scripted fake netmiko handle."""
import pytest

from napalm_edgeos.edgeos import EdgeOSDriver


class FakeScp:
    def scp_transfer_file(self, src, dest):
        with open(src) as f:       # file must be readable text
            self.sent = f.read()


class FakeNetmiko:
    """Tracks configure-mode state the way the real session behaves."""

    def __init__(self, compare_output="No changes between working and active configurations\n"):
        self.in_config = False
        self.compare_output = compare_output
        self.sent = []

    def check_config_mode(self):
        return self.in_config

    def exit_config_mode(self):
        self.in_config = False

    def send_command_timing(self, command):
        self.sent.append(command)
        self.in_config = False
        return ""

    def send_command(self, command, **kwargs):
        self.sent.append(command)
        return ""

    def send_config_set(self, commands):
        self.in_config = True       # send_config_set enters config mode...
        self.sent.extend(commands)  # ...and does not leave it
        if commands == ["compare"]:
            return "[edit]\n" + self.compare_output
        if commands and commands[0].startswith("load "):
            return "Load complete."
        return ""


@pytest.fixture
def driver():
    drv = EdgeOSDriver("h", "u", "p")
    drv.device = FakeNetmiko()
    drv._scp_client = FakeScp()
    return drv


def test_compare_with_nothing_pending_returns_to_operational_mode(driver):
    assert driver.compare_config() == ""
    assert driver.device.in_config is False


def test_compare_keeps_pending_changes_in_config_mode(driver):
    driver.device.in_config = True
    driver.device.compare_output = "[edit system]\n+host-name x\n[edit]\n"
    assert "host-name x" in driver.compare_config()
    assert driver.device.in_config is True


def test_rollback_returns_to_operational_mode(driver):
    driver.rollback()
    assert driver.device.in_config is False
    assert "commit" in driver.device.sent and "save" in driver.device.sent


def test_load_merge_accepts_bytes_and_str(driver):
    driver.load_merge_candidate(config=b"set system host-name a")
    assert driver._new_config == "set system host-name a"
    driver.load_merge_candidate(config="set system host-name b")
    assert driver._new_config == "set system host-name b"


def test_load_replace_accepts_bytes(driver):
    driver.load_replace_candidate(config=b"system {\n}\n")
    assert driver._scp_client.sent == "system {\n}\n"
