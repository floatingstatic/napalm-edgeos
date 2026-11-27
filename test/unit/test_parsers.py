"""Unit tests for the driver's pure parsing helpers (no device needed)."""
import pytest

from napalm.base.exceptions import CommandErrorException

from napalm_edgeos.edgeos import EdgeOSDriver

# vmstat from procps with the trailing 'st' column (EdgeOS 3.x).
VMSTAT_WITH_ST = """\
procs -----------memory---------- ---swap-- -----io---- -system-- ------cpu-----
 r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st
 1  0      0  12300  33724  99576    0    0     0     0   15   24  1  1 95  3  0
 0  0      0  12300  33724  99576    0    0     0     0   15   24  1  1 97  1  0
"""

# Older procps: no 'st' column, so 'id' is second from the end.
VMSTAT_WITHOUT_ST = """\
procs -----------memory---------- ---swap-- -----io---- -system-- ----cpu----
 r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa
 0  0      0  27460  45136  93184    0    0     0     0   15   24  0  0 99  0
"""

INTERFACE_DETAIL = """\
eth1@itf0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 qdisc noqueue state UP group default qlen 1000
    link/ether 02:00:00:00:00:01 brd ff:ff:ff:ff:ff:ff
    inet6 fe80::ff:fe00:1/64 scope link
       valid_lft forever preferred_lft forever

    RX:  bytes    packets     errors    dropped    overrun      mcast
    52020793393   99020144          0          3          0         31
    TX:  bytes    packets     errors    dropped    carrier collisions
    80905942543   90762581          0          0          0          0
switch0.10@switch0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 9000 qdisc noqueue state UP group default qlen 1000
    link/ether 02:00:00:00:00:02 brd ff:ff:ff:ff:ff:ff
    inet 10.10.0.1/24 brd 10.10.0.255 scope global switch0.10
       valid_lft forever preferred_lft forever
lo: <LOOPBACK,UP,LOWER_UP> mtu 65536 qdisc noqueue state UNKNOWN group default
    link/loopback 00:00:00:00:00:00 brd 00:00:00:00:00:00
    inet 127.0.0.1/8 scope host lo
       valid_lft forever preferred_lft forever
"""


def test_vmstat_idle_uses_header_with_st_column():
    # The last (current-interval) sample is used, and 'wa' is not mistaken
    # for 'id'.
    assert EdgeOSDriver._parse_vmstat_idle(VMSTAT_WITH_ST) == 97


def test_vmstat_idle_without_st_column():
    assert EdgeOSDriver._parse_vmstat_idle(VMSTAT_WITHOUT_ST) == 99


def test_vmstat_idle_rejects_unexpected_output():
    with pytest.raises(CommandErrorException):
        EdgeOSDriver._parse_vmstat_idle("vmstat: command not found")


def test_interface_detail_strips_parent_suffix_and_parses_mtu_mac():
    parsed = EdgeOSDriver._parse_interface_detail(INTERFACE_DETAIL)
    assert parsed == {
        "eth1": {"mtu": 1500, "mac": "02:00:00:00:00:01"},
        "switch0.10": {"mtu": 9000, "mac": "02:00:00:00:00:02"},
        "lo": {"mtu": 65536, "mac": "00:00:00:00:00:00"},
    }


def test_interface_detail_empty_output():
    assert EdgeOSDriver._parse_interface_detail("") == {}


def test_to_text_accepts_bytes_and_str():
    assert EdgeOSDriver._to_text(b"set system host-name x") == "set system host-name x"
    assert EdgeOSDriver._to_text("set system host-name x") == "set system host-name x"
