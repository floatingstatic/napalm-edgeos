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


def test_compare_drops_bare_edit_lines(driver):
    """Real output ends with '[edit]' then a blank prompt line."""
    driver.device.in_config = True
    driver.device.compare_output = (
        "[edit system login]\n+banner {\n+    pre-login x\n+}\n[edit]\n\n")
    assert driver.compare_config() == (
        "[edit system login]\n+banner {\n+    pre-login x\n+}\n")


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


def test_get_config_in_config_mode_keeps_pending_changes(driver):
    """Pending changes survive get_config, and candidate reflects them."""
    driver.device.in_config = True
    replies = {
        "cli-shell-api showCfg --show-active-only": "system {\n    host-name old\n}\n",
        "cat /config/config.boot": "system {\n    host-name old\n}\n",
        "cli-shell-api showCfg --show-working-only":
            "system {\n    host-name new\n}\n[edit]\n",
    }
    driver.device.send_command = lambda cmd, **kw: replies[cmd]

    configs = driver.get_config()

    assert configs["running"] == "system {\n    host-name old\n}\n"
    assert configs["startup"] == "system {\n    host-name old\n}\n"
    assert configs["candidate"] == "system {\n    host-name new\n}\n"
    assert driver.device.in_config is True


def test_get_config_outside_config_mode_candidate_is_running(driver):
    driver.device.send_command = lambda cmd, **kw: {
        "cli-shell-api showCfg --show-active-only": "system {\n}\n"}[cmd]
    configs = driver.get_config(retrieve="candidate")
    assert configs == {"running": "", "startup": "", "candidate": "system {\n}\n"}
    assert driver.device.in_config is False


def test_get_config_rejects_non_text_format(driver):
    with pytest.raises(NotImplementedError):
        driver.get_config(format="json")


def test_discard_sends_discard_then_leaves_config_mode(driver):
    driver.device.in_config = True
    driver.discard_config()
    assert driver.device.sent == ["discard"]
    assert driver.device.in_config is False


def test_discard_outside_config_mode_sends_nothing(driver):
    driver.discard_config()
    assert driver.device.sent == []
    assert driver.device.in_config is False


def test_return_to_operational_falls_back_when_exit_raises(driver):
    """netmiko raises if a plain 'exit' leaves it in configure mode."""
    def refuse_exit():
        raise ValueError("Failed to exit configuration mode")
    driver.device.exit_config_mode = refuse_exit
    driver.device.in_config = True

    driver.discard_config()

    assert driver.device.sent == ["discard", "exit discard"]
    assert driver.device.in_config is False
