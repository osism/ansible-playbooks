import json

import pytest
from ansible.errors import AnsibleFilterError

from cephx_rotate import (
    FilterModule,
    cephx_daemons,
    cephx_osd_hosts,
    cephx_rotate_class_refusal,
    cephx_rotate_classes_asked,
    cephx_rotate_classify,
    cephx_rotate_host_refusal,
    cephx_rotate_input_refusal,
    cephx_rotate_min_age,
    cephx_rotate_openstack_names,
    cephx_rotate_plan,
    cephx_rotate_preferred_type,
    cephx_rotate_read_refusal,
    cephx_rotate_skipped,
    cephx_rotate_tokens,
)

UNCHANGED = "Nothing was changed."
KEYWORDS = {
    "openstack": "the OpenStack keys",
    "crash": "the keys of the crash daemons",
    "rgw": "the keys of the RGW daemons",
    "bootstrap": "the client.bootstrap-* keys",
    "lockbox": "the lockbox keys of the encrypted OSDs",
}
OPENSTACK_KEYS = [
    "client.cinder-backup",
    "client.cinder",
    "client.glance",
    "client.gnocchi",
    "client.nova",
    "client.manila",
]
U0 = "aaaaaaaa-0000-4000-8000-000000000000"
U1 = "bbbbbbbb-1111-4111-8111-111111111111"
U2 = "cccccccc-2222-4222-8222-222222222222"
L0 = "client.osd-lockbox." + U0
L1 = "client.osd-lockbox." + U1
L2 = "client.osd-lockbox." + U2
EXISTING = [
    "client.glance",
    "client.cinder",
    "client.nova",
    "client.cinder-backup",
    "client.gnocchi",
    "client.admin",
    "client.crash.node-0",
    "client.crash.node-1",
    "client.crash.gone",
    "client.rgw.default.node-0.abc",
    "client.rgw.default.node-1.xyz",
    "client.rgw.old",
    "client.bootstrap-osd",
    "client.bootstrap-rgw",
    "client.osd-lockbox.f00",
    L0,
    L1,
    "osd.0",
    "mgr.x",
    "mon.",
    "mds.fs.a",
]
DAEMONS = [
    {
        "daemon": "crash.node-0",
        "host": "node-0",
        "entity": "client.crash.node-0",
        "class": "crash",
    },
    {
        "daemon": "crash.node-1",
        "host": "node-1",
        "entity": "client.crash.node-1",
        "class": "crash",
    },
    {
        "daemon": "rgw.default.node-0.abc",
        "host": "node-0",
        "entity": "client.rgw.default.node-0.abc",
        "class": "rgw",
    },
    {
        "daemon": "rgw.default.node-1.xyz",
        "host": "node-1",
        "entity": "client.rgw.default.node-1.xyz",
        "class": "rgw",
    },
]


def osd(n, fsid, up=True, encrypted=True, host="node-0", doubled=()):
    return {
        "osd": n,
        "host": host,
        "osd_fsid": fsid,
        "up": up,
        "entity": "client.osd-lockbox." + fsid,
        "lvs": 1,
        "encrypted": encrypted,
        "doubled": list(doubled),
    }


OSDS = [osd(0, U0), osd(1, U1, host="node-1"), osd(2, U2, encrypted=False)]


def ctx(tokens, **over):
    c = {
        "tokens": tokens,
        "openstack_keys": OPENSTACK_KEYS,
        "existing": EXISTING,
        "pending": [],
        "daemons": DAEMONS,
        "lockbox_osds": OSDS,
        "keywords": KEYWORDS,
        "configuration_directory": "/opt/configuration",
    }
    c.update(over)
    return c


def classify(tokens, **over):
    c = ctx(tokens, **over)
    return cephx_rotate_classify(tokens, c), c


def refusal(tokens, **over):
    classified, c = classify(tokens, **over)
    return cephx_rotate_class_refusal(classified, c)


def test_filters_registered():
    assert set(FilterModule().filters()) == {
        "cephx_rotate_tokens",
        "cephx_rotate_input_refusal",
        "cephx_rotate_min_age",
        "cephx_rotate_classes_asked",
        "cephx_rotate_openstack_names",
        "cephx_rotate_read_refusal",
        "cephx_rotate_preferred_type",
        "cephx_rotate_classify",
        "cephx_rotate_skipped",
        "cephx_rotate_class_refusal",
        "cephx_rotate_plan",
        "cephx_rotate_host_refusal",
        "cephx_daemons",
        "cephx_osd_hosts",
    }


# openstack_keys


def test_openstack_names():
    assert cephx_rotate_openstack_names(
        [{"name": "client.glance", "mode": "0600"}, {"name": "client.nova"}]
    ) == ["client.glance", "client.nova"]
    assert cephx_rotate_openstack_names([]) == []


@pytest.mark.parametrize("openstack_keys", [None, "client.x", {"name": "client.x"}])
def test_openstack_names_not_a_list(openstack_keys):
    with pytest.raises(AnsibleFilterError) as e:
        cephx_rotate_openstack_names(openstack_keys)
    assert str(e.value) == "openstack_keys is not a list"


@pytest.mark.parametrize(
    "openstack_keys", [[{"key": "client.x"}], ["client.x"], [None], [{"name": 1}]]
)
def test_openstack_names_entry_without_name(openstack_keys):
    with pytest.raises(AnsibleFilterError) as e:
        cephx_rotate_openstack_names(openstack_keys)
    assert str(e.value) == "openstack_keys: an entry has no name"


# Tokens and input


def test_tokens_comma_string():
    assert cephx_rotate_tokens(" client.cinder, client.nova ,,") == [
        "client.cinder",
        "client.nova",
    ]


def test_tokens_list():
    assert cephx_rotate_tokens([" client.glance", " ", "crash "]) == [
        "client.glance",
        "crash",
    ]
    assert cephx_rotate_tokens("") == []
    assert cephx_rotate_tokens([]) == []


@pytest.mark.parametrize(
    "value, tokens",
    [
        # An entry that is not a str is not a name: kept as '', which the
        # input check counts (a number or a bool is never a name meant).
        (["client.glance", 5, True, None, {"a": 1}], ["client.glance"] + [""] * 4),
        # A value that is neither a str nor a list: one entry, not a name.
        (7, [""]),
        (True, [""]),
        ({"client.glance": "x"}, [""]),
        (("client.glance",), [""]),
    ],
)
def test_tokens_other_entries_are_not_names(value, tokens):
    assert cephx_rotate_tokens(value) == tokens


def test_tokens_bool_entry_refused_as_not_a_name():
    tokens = cephx_rotate_tokens([True])
    assert cephx_rotate_input_refusal(tokens, 24) == bad_names(1, "is")


def bad_names(n, verb):
    return (
        "ceph_rotate_keys takes entity names and keywords only, for example"
        " ceph_rotate_keys=client.glance or ceph_rotate_keys=client.cinder,client.nova;"
        " %d of its entries %s not (not shown, in case it is a key). Keys are"
        " generated by the monitors; this play takes none. Nothing was changed."
        % (n, verb)
    )


def test_input_entries_not_names():
    assert cephx_rotate_input_refusal(["client.glance", "a:b+c="], 24) == bad_names(
        1, "is"
    )
    assert cephx_rotate_input_refusal(["x=", "", "y/"], 24) == bad_names(3, "are")


def test_input_no_entries():
    assert cephx_rotate_input_refusal([], 24) == (
        "Set ceph_rotate_keys to the entities to rotate, for example osism apply"
        " cephadm-rotate-keys -e ceph_rotate_keys=client.glance. Nothing was changed."
    )


KEY = "AQ" + "D" + "k" * 35 + "=="
LONGER = "a longer value (not shown, in case it is a key)"


@pytest.mark.parametrize(
    "value, shown",
    [
        (False, "false"),
        (True, "true"),
        (-1, "-1"),
        (1.5, "1.5"),
        (24.0, "24.0"),
        ("1.5", '"1.5"'),
        ("x", '"x"'),
        ("1d", '"1d"'),
        ("-1", '"-1"'),
        (" 24", '" 24"'),
        ("24\n", '"24\\n"'),
        ("", '""'),
        (None, "null"),
        ([24], "[24]"),
        ("x" * 22, '"%s"' % ("x" * 22)),
        # A longer value is not shown: a key given by mistake, also glued to
        # characters the key mask would not separate it from.
        ("x" * 23, LONGER),
        (KEY, LONGER),
        ("24," + KEY, LONGER),
        ("1/" + KEY, LONGER),
        ("x" + KEY, LONGER),
        (KEY[:-2], LONGER),
        # Digits beyond what an hour count needs (int() refuses over 4300).
        ("1" * 10, '"1111111111"'),
        ("1" * 5000, LONGER),
    ],
)
def test_min_age_values_refused(value, shown):
    assert cephx_rotate_input_refusal(["client.glance"], value) == (
        "ceph_rotate_keys_min_age is a number of hours (default 24; 0 disables"
        " the check), not %s. Nothing was changed." % shown
    )
    with pytest.raises(AnsibleFilterError) as e:
        cephx_rotate_min_age(value)
    assert str(e.value) == "ceph_rotate_keys_min_age is not a number of hours"


@pytest.mark.parametrize(
    "value, hours",
    [
        (0, 0),
        (24, 24),
        ("24", 24),
        ("0", 0),
        ("48", 48),
        ("0024", 24),
        ("9" * 9, 999999999),
    ],
)
def test_min_age_values_accepted(value, hours):
    assert cephx_rotate_input_refusal(["client.glance"], value) == ""
    got = cephx_rotate_min_age(value)
    assert got == hours and type(got) is int


def test_min_age_reaches_the_summary_as_a_number():
    from cephx_rotate_texts import cephx_rotate_summary

    done = {
        "name": "client.crash.node-0",
        "class": "crash",
        "action": "skipped_recent",
        "checkout": [],
        "monitors": False,
        "redeployed": [],
        "kept": ["crash.node-0"],
    }
    sctx = {"min_age": cephx_rotate_min_age("0024"), "mons": [], "services": {}}
    sctx["now"] = "<TIME>"
    assert cephx_rotate_summary([done], sctx)[0] == (
        "client.crash.node-0: no new key: the active key is younger than 24"
        " hours (ceph_rotate_keys_min_age; 0 rotates again)"
    )


def test_input_refusal_order():
    # Not names before none before min_age.
    assert cephx_rotate_input_refusal(["a+b"], "x") == bad_names(1, "is")
    assert cephx_rotate_input_refusal([], "x").startswith("Set ceph_rotate_keys")


def test_classes_asked():
    assert cephx_rotate_classes_asked(["client.glance"]) == []
    assert cephx_rotate_classes_asked(["rgw", "client.crash.node-0"]) == [
        "crash",
        "rgw",
    ]
    assert cephx_rotate_classes_asked([L0, "bootstrap"]) == [
        "bootstrap",
        "lockbox",
    ]


# The cluster reads

# The registered result of a loop over no items.
NO_ITEMS = {
    "changed": False,
    "results": [],
    "skipped": True,
    "skipped_reason": "No items in the list",
}


def test_read_auth_export():
    ok = {"rc": 0, "stdout": ' {"auth": []}', "stderr": ""}
    assert cephx_rotate_read_refusal("auth_export", ok) == ""
    assert cephx_rotate_read_refusal("auth_export", {"rc": 0, "stdout": "[]"}) == ""
    assert cephx_rotate_read_refusal("auth_export", {"rc": 0, "stdout": "oops"}) == (
        "ceph auth export failed to print JSON. Nothing was changed."
    )
    key = "AQ" + "B" + "x" * 35 + "=="
    failed = {"rc": 22, "stdout": "", "stderr": "Error EINVAL: bad key " + key}
    assert cephx_rotate_read_refusal("auth_export", failed) == (
        "ceph auth export failed (rc 22): Error EINVAL: bad key <key>. Nothing was changed."
    )
    # failed_when: false clears failed; with failed true, rc decides as well.
    failed = dict(failed, failed=True)
    assert cephx_rotate_read_refusal("auth_export", failed).startswith(
        "ceph auth export failed (rc 22)"
    )


def test_read_orch_ps():
    reg = {
        "results": [
            {"item": "crash", "rc": 22, "stdout": "", "stderr": "nope\n"},
            {"item": "rgw", "rc": 0, "stdout": "{}"},
        ]
    }
    assert cephx_rotate_read_refusal("orch_ps", reg) == (
        "ceph orch ps --daemon-type crash failed (rc 22): nope."
        " ceph orch ps --daemon-type rgw did not print JSON. Nothing was changed."
    )
    assert (
        cephx_rotate_read_refusal(
            "orch_ps", {"results": [{"item": "crash", "rc": 0, "stdout": "[]"}]}
        )
        == ""
    )
    assert cephx_rotate_read_refusal("orch_ps", NO_ITEMS) == ""
    # A failed command without stderr, or with blanks only.
    for stderr in ({}, {"stderr": ""}, {"stderr": None}, {"stderr": " \n"}):
        r = dict({"item": "rgw", "rc": 1, "stdout": ""}, **stderr)
        assert cephx_rotate_read_refusal("orch_ps", {"results": [r]}) == (
            "ceph orch ps --daemon-type rgw failed (rc 1). Nothing was changed."
        )


@pytest.mark.parametrize(
    "name, cmd, first",
    [
        ("osd_ls", "ceph osd ls", "["),
        ("osd_dump", "ceph osd dump", "{"),
        ("mon_dump", "ceph mon dump", "{"),
    ],
)
def test_read_osd_ls_and_dump(name, cmd, first):
    assert cephx_rotate_read_refusal(name, {"skipped": True, "changed": False}) == ""
    assert cephx_rotate_read_refusal(name, {"rc": 0, "stdout": first + "]}"}) == ""
    assert cephx_rotate_read_refusal(name, {"rc": 0, "stdout": ""}) == (
        cmd + " did not print JSON. Nothing was changed."
    )
    assert cephx_rotate_read_refusal(name, {"rc": 2, "stdout": "", "stderr": "x"}) == (
        cmd + " failed (rc 2): x. Nothing was changed."
    )
    assert cephx_rotate_read_refusal(name, {"rc": 2, "stdout": "", "stderr": ""}) == (
        cmd + " failed (rc 2). Nothing was changed."
    )


IDLE = "There are no upgrades in progress currently.\n"


@pytest.mark.parametrize("stdout", [IDLE, '{"in_progress": false}'])
def test_read_upgrade_status_idle(stdout):
    reg = {"rc": 0, "stdout": stdout, "stderr": ""}
    assert cephx_rotate_read_refusal("upgrade_status", reg) == ""


def test_read_upgrade_status_in_progress():
    reg = {"rc": 0, "stdout": json.dumps({"in_progress": True, "is_paused": False})}
    assert cephx_rotate_read_refusal("upgrade_status", reg) == (
        "A Ceph upgrade is in progress (ceph orch upgrade status): cephadm"
        " restarts daemons and rotates keys itself meanwhile. Run the command"
        " again when the upgrade is complete. Nothing was changed."
    )


def test_read_upgrade_status_paused():
    reg = {"rc": 0, "stdout": json.dumps({"in_progress": True, "is_paused": True})}
    assert cephx_rotate_read_refusal("upgrade_status", reg) == (
        "A Ceph upgrade is paused (ceph orch upgrade status): cephadm"
        " restarts daemons and rotates keys itself once it is resumed. Finish"
        " the upgrade first (ceph health detail names why it is paused, ceph"
        " orch upgrade resume continues it). Nothing was changed."
    )


@pytest.mark.parametrize(
    "stdout", ["", "oops", "[]", "{", "{}", '{"in_progress": "yes"}']
)
def test_read_upgrade_status_unknown(stdout):
    # Not known to be idle: refused.
    reg = {"rc": 0, "stdout": stdout, "stderr": ""}
    assert cephx_rotate_read_refusal("upgrade_status", reg) == (
        "ceph orch upgrade status did not say whether an upgrade is in progress."
        " Nothing was changed."
    )


def test_read_upgrade_status_failed():
    reg = {"rc": 2, "stdout": "", "stderr": "x"}
    assert cephx_rotate_read_refusal("upgrade_status", reg) == (
        "ceph orch upgrade status failed (rc 2): x. Nothing was changed."
    )


def test_preferred_type():
    # The type the monitors give a new key (ceph auth rotate and
    # get-or-create-pending use auth_preferred_cipher; 1 aes, 2 aes256k).
    def mon_dump(name, value):
        return json.dumps(
            {"epoch": 3, "auth_preferred_cipher": {"name": name, "value": value}}
        )

    assert cephx_rotate_preferred_type(mon_dump("aes256k", 2)) == 2
    assert cephx_rotate_preferred_type(mon_dump("aes", 1)) == 1
    # A monitor map without it (before Tentacle) is decoded by Ceph as aes.
    assert cephx_rotate_preferred_type('{"epoch": 3}') == 1


@pytest.mark.parametrize(
    "stdout, message",
    [
        ("", "ceph mon dump: did not print JSON"),
        ("[]", "ceph mon dump: did not print a JSON object"),
        (
            '{"auth_preferred_cipher": 2}',
            "ceph mon dump: unexpected auth_preferred_cipher",
        ),
        (
            '{"auth_preferred_cipher": {"name": "aes256k"}}',
            "ceph mon dump: unexpected auth_preferred_cipher",
        ),
        (
            '{"auth_preferred_cipher": {"value": "2"}}',
            "ceph mon dump: unexpected auth_preferred_cipher",
        ),
        (
            '{"auth_preferred_cipher": {"value": true}}',
            "ceph mon dump: unexpected auth_preferred_cipher",
        ),
    ],
)
def test_preferred_type_unexpected_fails_closed(stdout, message):
    with pytest.raises(AnsibleFilterError) as e:
        cephx_rotate_preferred_type(stdout)
    assert str(e.value) == message


def test_read_osd_find():
    reg = {
        "results": [
            {"item": 0, "rc": 0, "stdout": '{"osd": 0, "host": "node-0"}'},
            {
                "item": 1,
                "rc": 0,
                "stdout": '{"osd": 1, "crush_location": {"host": "node-1"}}',
            },
            {"item": 2, "rc": 0, "stdout": '{"osd": 2, "crush_location": {}}'},
            {
                "item": 3,
                "rc": 0,
                "stdout": '{"osd": 3, "host": "", "crush_location": {"host": "n"}}',
            },
            {"item": 4, "rc": 2, "stdout": "", "stderr": "ENOENT"},
            {"item": 5, "rc": 0, "stdout": "{not json"},
            {"item": 6, "rc": 0, "stdout": '{"crush_location": "x"}'},
            {
                "item": 7,
                "rc": 0,
                "stdout": '{"osd": 7, "host": null, "crush_location": {"host": "n"}}',
            },
            {"item": 8, "rc": 0, "stdout": '{"host": "", "crush_location": {}}'},
            {"item": 9, "rc": 0, "stdout": '[{"host": "node-0"}]'},
        ]
    }
    # An empty or null host falls back to crush_location.host (3, 7).
    assert cephx_rotate_read_refusal("osd_find", reg) == (
        "ceph osd find 2 did not name the host of osd.2."
        " ceph osd find 4 failed (rc 2): ENOENT."
        " ceph osd find 5 did not name the host of osd.5."
        " ceph osd find 6 did not name the host of osd.6."
        " ceph osd find 8 did not name the host of osd.8."
        " ceph osd find 9 did not name the host of osd.9. Nothing was changed."
    )
    assert cephx_rotate_read_refusal("osd_find", NO_ITEMS) == ""


def test_read_lvs():
    reg = {
        "results": [
            {
                "item": "node-0",
                "rc": 5,
                "stdout": "",
                "stderr": "  Volume group scan failed\n",
            },
            {"item": "node-1", "rc": 0, "stdout": " {}"},
            {"item": "node-2", "rc": 0, "stdout": "[]"},
        ]
    }
    assert cephx_rotate_read_refusal("lvs", reg) == (
        "lvs on node-0 failed (rc 5): Volume group scan failed. lvs on node-2 did not print JSON. Nothing was changed."
    )
    assert cephx_rotate_read_refusal("lvs", NO_ITEMS) == ""


@pytest.mark.parametrize(
    "name, result, message",
    [
        ("osd_ls", {"stdout": "[]"}, "ceph osd ls: the result has no rc"),
        ("auth_export", {"rc": 0}, "ceph auth export: the result has no stdout"),
        (
            "auth_export",
            {"rc": "0", "stdout": "[]"},
            "ceph auth export: rc is not an int",
        ),
        (
            "auth_export",
            {"rc": 0, "stdout": None},
            "ceph auth export: stdout is not a str",
        ),
        ("auth_export", {"skipped": True}, "ceph auth export: the command was skipped"),
        ("osd_dump", {"rc": True, "stdout": "{}"}, "ceph osd dump: rc is not an int"),
        ("osd_dump", "x", "a registered result is not a mapping"),
        ("orch_ps", {"skipped": True}, "ceph orch ps: the result has no results"),
        (
            "orch_ps",
            {"results": [{"rc": 0, "stdout": "[]"}]},
            "ceph orch ps: a result has no item",
        ),
        (
            "orch_ps",
            {"results": [{"item": "crash", "skipped": True}]},
            "ceph orch ps --daemon-type crash: the command was skipped",
        ),
        (
            "osd_find",
            {"results": [{"item": 0, "rc": 0}]},
            "ceph osd find 0: the result has no stdout",
        ),
        ("lvs", {"results": "x"}, "lvs: the results are not a list"),
        ("nope", {}, "cephx_rotate_read_refusal: no read nope"),
    ],
)
def test_read_unexpected_results_fail_closed(name, result, message):
    # A result of an unexpected shape stops the play: the filter raises,
    # naming the command, never the result.
    with pytest.raises(AnsibleFilterError) as e:
        cephx_rotate_read_refusal(name, result)
    assert str(e.value) == message


def test_read_error_message_has_no_input():
    key = "AQ" + "C" + "y" * 35 + "=="
    with pytest.raises(AnsibleFilterError) as e:
        cephx_rotate_read_refusal("auth_export", {"rc": 0, "stdoutx": key})
    assert key not in str(e.value)


# Classification


def names(classified):
    return [(c["name"], c["class"], c["keyword"]) for c in classified]


def test_classify_names():
    assert names(
        classify(
            [
                "client.admin",
                "client.glance",
                "client.crash.node-0",
                "osd.0",
                "client.foo",
            ]
        )[0]
    ) == [
        ("client.admin", "admin", ""),
        ("client.glance", "openstack", ""),
        ("client.crash.node-0", "crash", ""),
        ("osd.0", "daemon", ""),
        ("client.foo", "unknown", ""),
    ]


def test_classify_openstack_skips_absent_keys():
    classified, c = classify(["openstack"])
    assert names(classified) == [
        (n, "openstack", "openstack")
        for n in [
            "client.cinder-backup",
            "client.cinder",
            "client.glance",
            "client.gnocchi",
            "client.nova",
        ]
    ]
    assert cephx_rotate_skipped(["openstack"], c) == ["client.manila"]
    assert cephx_rotate_skipped(["client.glance"], c) == []


def test_classify_openstack_keys_of_other_classes():
    # client.admin and entries of other classes in openstack_keys are not
    # OpenStack keys.
    keys = ["client.glance", "client.admin", "client.crash.x", "client.osd-lockbox.y"]
    classified, c = classify(["openstack", "client.crash.x"], openstack_keys=keys)
    assert names(classified) == [
        ("client.glance", "openstack", "openstack"),
        ("client.crash.x", "crash", ""),
    ]


def test_classify_crash_rgw_bootstrap():
    assert names(classify(["crash", "rgw", "bootstrap"])[0]) == [
        ("client.crash.node-0", "crash", "crash"),
        ("client.crash.node-1", "crash", "crash"),
        ("client.rgw.default.node-0.abc", "rgw", "rgw"),
        ("client.rgw.default.node-1.xyz", "rgw", "rgw"),
        ("client.bootstrap-osd", "bootstrap", "bootstrap"),
        ("client.bootstrap-rgw", "bootstrap", "bootstrap"),
    ]


def test_classify_crash_daemons_share_a_key():
    daemons = DAEMONS + [dict(DAEMONS[0], daemon="crash.other")]
    assert names(classify(["crash"], daemons=daemons)[0]) == [
        ("client.crash.node-0", "crash", "crash"),
        ("client.crash.node-1", "crash", "crash"),
    ]


def test_classify_lockbox_skips_down_and_unencrypted():
    osds = [osd(0, U0, up=False), osd(1, U1), osd(2, U2, encrypted=False)]
    assert names(classify(["lockbox"], lockbox_osds=osds)[0]) == [
        (L1, "lockbox", "lockbox")
    ]


def test_class_refusal_none():
    assert (
        refusal(["client.cinder", "client.nova", "crash", "lockbox", "bootstrap"]) == ""
    )


def test_refuse_ceph_daemons():
    assert refusal(["mon.", "mgr.x", "client.glance", "osd.0"]) == (
        "mon., mgr.x, osd.0: the keys of Ceph daemons (mon., mgr.*, osd.*, mds.*) are"
        " rotated by cephadm's upgrade, not by this play. Nothing was changed."
    )


def test_refuse_unknown():
    assert refusal(["client.unknown", "client.manila-share-x"]) == (
        "client.unknown, client.manila-share-x: not a key this play rotates. It takes"
        " the keywords openstack, crash, rgw, bootstrap and lockbox, the entries of"
        " openstack_keys (client.cinder-backup, client.cinder, client.glance,"
        " client.gnocchi, client.nova, client.manila), client.admin, client.crash.*,"
        " client.rgw.*, client.bootstrap-* and client.osd-lockbox.*. Tenant keys"
        " (Manila) are rotated through Manila's access rules. Nothing was changed."
    )


@pytest.mark.parametrize(
    "tokens, text",
    [
        (["client.glance", "client.glance"], "client.glance"),
        (
            ["openstack", "client.glance"],
            "client.glance (the keyword openstack includes the OpenStack keys)",
        ),
        (
            ["bootstrap", "bootstrap"],
            "bootstrap, client.bootstrap-osd, client.bootstrap-rgw"
            " (the keyword bootstrap includes the client.bootstrap-* keys)",
        ),
        (
            ["lockbox", L1],
            L1
            + " (the keyword lockbox includes the lockbox keys of the encrypted OSDs)",
        ),
        (
            ["client.glance", "rgw", "crash", "client.glance"],
            "client.glance (the keyword crash includes the keys of the crash daemons;"
            " the keyword rgw includes the keys of the RGW daemons)",
        ),
    ],
)
def test_refuse_twice(tokens, text):
    assert refusal(tokens) == (
        "ceph_rotate_keys names an entity more than once: %s. Nothing was changed."
        % text
    )


CINDER_ALONE = (
    "client.cinder and client.nova must be rotated together"
    " (ceph_rotate_keys=client.cinder,client.nova): Nova uses both, and every"
    " running guest is migrated after their rotation. Nothing was changed."
)


@pytest.mark.parametrize(
    "tokens", [["client.cinder"], ["client.nova", "client.glance"]]
)
def test_refuse_cinder_without_nova(tokens):
    assert refusal(tokens) == CINDER_ALONE


def test_cinder_and_nova_through_openstack():
    assert refusal(["openstack"]) == ""
    # client.nova missing from the cluster: the keyword skips it, client.cinder
    # stays alone.
    existing = [e for e in EXISTING if e != "client.nova"]
    assert refusal(["openstack"], existing=existing) == CINDER_ALONE


def test_refuse_daemon_keys_without_daemon():
    assert refusal(["client.crash.gone", "client.rgw.old", "client.crash.node-0"]) == (
        "client.crash.gone: no crash daemon uses it; client.rgw.old: no RGW daemon"
        " uses it (ceph orch ps). A key no daemon uses is deleted (ceph auth del"
        " <name>), not rotated. Nothing was changed."
    )


def test_refuse_lockbox_without_encrypted_osd():
    osds = [osd(0, U0), osd(1, U1, encrypted=False, host="node-1")]
    text = (
        "osd.1 has a lockbox key (%s), but no logical volume on node-1 with the tags"
        " ceph.osd_id=1 and ceph.osd_fsid=%s has a ceph.cephx_lockbox_secret tag"
        " (lvs -o vg_name,lv_name,lv_tags): the copies of its key cannot be found."
        % (L1, U1)
    )
    assert refusal([L1], lockbox_osds=osds) == text + " Nothing was changed."
    # The keyword names every OSD with a lockbox key and no tagged LV.
    assert refusal(["lockbox"], lockbox_osds=osds) == text + " Nothing was changed."
    # Named, but only another one lacks the tag: no refusal.
    assert refusal([L0], lockbox_osds=osds) == ""
    unused = (
        "client.osd-lockbox.f00: no encrypted OSD uses it (ceph osd ls, ceph osd"
        " find, the LV tags on the OSD hosts). A key no OSD uses is deleted (ceph"
        " auth del client.osd-lockbox.f00), not rotated."
    )
    assert refusal(["client.osd-lockbox.f00"]) == unused + " Nothing was changed."
    assert refusal([L1, "client.osd-lockbox.f00"], lockbox_osds=osds) == (
        text + " " + unused + " Nothing was changed."
    )


def test_refuse_lockbox_of_down_osd():
    osds = [osd(0, U0, up=False), osd(1, U1)]
    assert refusal([L0], lockbox_osds=osds) == (
        L0 + ": osd.0 is down (ceph osd dump); its lockbox key is not rotated while"
        " it is down. Run the command again when it is up. Nothing was changed."
    )
    # The keyword skips it.
    assert refusal(["lockbox"], lockbox_osds=osds) == ""


def test_two_lockbox_tags_refused():
    # An LV with two ceph.cephx_lockbox_secret tags: which copy is in force
    # is not known. The refusal names the LV, never a tag (which carries a
    # key); for each OSD whose key is rotated, named or by the keyword.
    osds = [
        osd(0, U0, doubled=["ceph-0/osd-block-0", "ceph-0db/osd-db-0"]),
        osd(1, U1, host="node-1", doubled=["ceph-1/osd-block-1"]),
    ]
    text = (
        "Two ceph.cephx_lockbox_secret tags on ceph-0/osd-block-0 (osd.0): refused."
        " Two ceph.cephx_lockbox_secret tags on ceph-0db/osd-db-0 (osd.0): refused."
    )
    assert refusal([L0], lockbox_osds=osds) == text + " " + UNCHANGED
    assert refusal(["lockbox"], lockbox_osds=osds) == (
        text + " Two ceph.cephx_lockbox_secret tags on ceph-1/osd-block-1 (osd.1):"
        " refused. " + UNCHANGED
    )
    # Not refused for an OSD whose key is not rotated.
    osds = [osd(0, U0), osd(1, U1, host="node-1", doubled=["ceph-1/osd-block-1"])]
    assert refusal([L0], lockbox_osds=osds) == ""
    assert refusal(["client.glance"], lockbox_osds=osds) == ""


def test_refuse_missing():
    assert refusal(["client.rgw.default.node-9.q", L2]) == (
        "client.rgw.default.node-9.q, %s: does not exist on the cluster (ceph auth"
        " export). This play gives existing entities new keys; cephadm-pools"
        " creates the keys of openstack_keys. Nothing was changed." % L2
    )


def test_refuse_pending():
    pending = ["client.crash.node-1", "client.glance", "client.bootstrap-rgw"]
    text = (
        ": %s (ceph auth export), staged outside this play, which rotates the keys"
        " of crash, RGW and bootstrap without staging. Rotating would discard it."
        " Decide for each: ceph auth commit-pending <name> puts the pending key in"
        " force, ceph auth clear-pending <name> drops it; then run the command"
        " again. Nothing was changed."
    )
    assert refusal(["crash", "client.glance"], pending=pending) == (
        "client.crash.node-1" + text % "has a pending key"
    )
    assert refusal(["crash", "bootstrap"], pending=pending) == (
        "client.crash.node-1, client.bootstrap-rgw" + text % "have pending keys"
    )
    # A staged key with a pending key is not refused.
    assert refusal(["client.glance"], pending=pending) == ""


def test_refusal_order():
    # Each pair: two refusals of the stage apply, the earlier in the play's
    # order wins with its own text.
    assert refusal(["client.foo", "osd.0"]).startswith(
        "osd.0: the keys of Ceph daemons"
    )
    assert refusal(["client.foo", "client.foo"]).startswith(
        "client.foo, client.foo: not a key"
    )
    assert refusal(["client.cinder", "client.cinder"]).startswith(
        "ceph_rotate_keys names an entity more than once"
    )
    assert refusal(["client.cinder", "client.crash.gone"]) == CINDER_ALONE
    assert refusal(["client.crash.gone", "client.osd-lockbox.f00"]).startswith(
        "client.crash.gone: no crash daemon"
    )
    osds = [osd(0, U0, up=False), osd(1, U1, encrypted=False)]
    assert refusal([L1, L0], lockbox_osds=osds).startswith("osd.1 has a lockbox key")
    assert refusal([L0, "client.nope.x"], lockbox_osds=osds).startswith(
        "client.nope.x: not a key"
    )
    assert refusal([L0, L2], lockbox_osds=osds).startswith(L0 + ": osd.0 is down")
    # Two tags after a down OSD, before a missing entity.
    osds = [osd(0, U0, up=False), osd(1, U1, doubled=["ceph-1/osd-block-1"])]
    assert refusal([L1, L0], lockbox_osds=osds).startswith(L0 + ": osd.0 is down")
    assert refusal([L1, L2], lockbox_osds=osds).startswith("Two ceph.cephx_lockbox")
    assert refusal(
        [L2, "client.crash.node-0"], pending=["client.crash.node-0"]
    ).startswith(L2 + ": does not exist")


# The plan


def test_plan_shapes():
    classified, c = classify(
        ["client.glance", "client.admin", "crash", "rgw", "bootstrap", L1]
    )
    plan = cephx_rotate_plan(classified, c)
    assert plan["entities"] == [
        {"name": "client.glance", "class": "openstack"},
        {"name": "client.admin", "class": "admin"},
        {"name": "client.crash.node-0", "class": "crash"},
        {"name": "client.crash.node-1", "class": "crash"},
        {"name": "client.rgw.default.node-0.abc", "class": "rgw"},
        {"name": "client.rgw.default.node-1.xyz", "class": "rgw"},
        {"name": "client.bootstrap-osd", "class": "bootstrap"},
        {"name": "client.bootstrap-rgw", "class": "bootstrap"},
        {"name": L1, "class": "lockbox"},
    ]
    assert plan["staged"] == plan["entities"][:2]
    assert plan["lockbox"] == [{"name": L1, "osd": 1, "host": "node-1"}]
    assert plan["groups"] == [
        {
            "names": ["client.crash.node-0", "client.crash.node-1"],
            "class": "crash",
            "one_at_a_time": False,
            "daemons": DAEMONS[:2],
        },
        {
            "names": ["client.rgw.default.node-0.abc"],
            "class": "rgw",
            "one_at_a_time": True,
            "daemons": [DAEMONS[2]],
        },
        {
            "names": ["client.rgw.default.node-1.xyz"],
            "class": "rgw",
            "one_at_a_time": True,
            "daemons": [DAEMONS[3]],
        },
        {
            "names": ["client.bootstrap-osd", "client.bootstrap-rgw"],
            "class": "bootstrap",
            "one_at_a_time": False,
            "daemons": [],
        },
    ]


def test_plan_empty():
    assert cephx_rotate_plan([], ctx([])) == {
        "entities": [],
        "staged": [],
        "lockbox": [],
        "groups": [],
    }


def test_plan_lockbox_without_osd_fails_closed():
    classified, c = classify([L2], lockbox_osds=[])
    with pytest.raises(AnsibleFilterError, match="no OSD in the plan"):
        cephx_rotate_plan(classified, c)


# Stage 3


def stat(item, exists=True, isdir=True, writeable=True):
    return {
        "item": item,
        "stat": {"exists": exists, "isdir": isdir, "writeable": writeable},
    }


def test_host_monitors():
    reg = {
        "results": [
            stat("mon-0"),
            stat("mon-1", writeable=False),
            stat("mon-2", isdir=False),
            stat("mon-3", exists=False),
            {"item": "mon-4", "skipped": True},
            {
                "item": "mon-5",
                "skipped": False,
                "stat": {"exists": True, "isdir": False},
            },
        ]
    }
    # Not a directory first, then not writable; a missing /etc/ceph is fine.
    # Only a skipped result is passed over (mon-4), not one with skipped
    # false (mon-5).
    assert cephx_rotate_host_refusal("monitors", reg, {}) == (
        "/etc/ceph is not a writable directory on mon-2, mon-5, mon-1."
        " Nothing was changed."
    )
    assert cephx_rotate_host_refusal("monitors", {"results": [stat("mon-0")]}, {}) == ""
    assert cephx_rotate_host_refusal("monitors", NO_ITEMS, {}) == ""
    # The task skipped (no OpenStack key in the plan): each item skipped.
    skipped = {"skipped": True, "results": [{"item": "mon-0", "skipped": True}]}
    assert cephx_rotate_host_refusal("monitors", skipped, {}) == ""


@pytest.mark.parametrize(
    "result, message",
    [
        ({}, "the monitor hosts: the result has no results"),
        ({"results": [{"item": "mon-0"}]}, "the monitor hosts: the result has no stat"),
        (
            {"results": [{"item": "mon-0", "stat": {"isdir": True}}]},
            "the monitor hosts: the stat has no exists",
        ),
        (
            {"results": [{"item": "mon-0", "stat": {"exists": True, "isdir": 1}}]},
            "the monitor hosts: the stat's isdir is not a bool",
        ),
        (
            {"results": [{"item": "mon-0", "stat": {"exists": True, "isdir": True}}]},
            "the monitor hosts: the stat has no writeable",
        ),
        (
            {"results": [dict(stat("mon-0"), failed=True)]},
            "the monitor hosts: the stat failed",
        ),
        (
            {"results": [dict(stat("mon-0"), skipped="yes")]},
            "a registered result's skipped is not a bool",
        ),
    ],
)
def test_host_monitors_unexpected_results_fail_closed(result, message):
    with pytest.raises(AnsibleFilterError) as e:
        cephx_rotate_host_refusal("monitors", result, {})
    assert str(e.value) == message


def test_host_fsid():
    fsid = "00000000-1111-2222-3333-444444444444"
    assert cephx_rotate_host_refusal("fsid", {"rc": 0, "stdout": fsid + "\n"}, {}) == ""
    assert cephx_rotate_host_refusal("fsid", {"skipped": True}, {}) == ""
    assert cephx_rotate_host_refusal("fsid", {"rc": 0, "stdout": "nope"}, {}) == (
        "ceph fsid did not print an fsid. Nothing was changed."
    )
    assert cephx_rotate_host_refusal(
        "fsid", {"rc": 1, "stdout": "", "stderr": "x"}, {}
    ) == ("ceph fsid failed (rc 1): x. Nothing was changed.")
    assert cephx_rotate_host_refusal(
        "fsid", {"rc": 1, "stdout": "", "stderr": ""}, {}
    ) == ("ceph fsid failed (rc 1). Nothing was changed.")
    with pytest.raises(AnsibleFilterError, match="^ceph fsid: the result has no rc$"):
        cephx_rotate_host_refusal("fsid", {"stdout": fsid}, {})


def test_host_configuration_directory():
    staged = [{"name": "client.glance", "class": "openstack"}]
    assert cephx_rotate_host_refusal(
        "configuration_directory", {"staged": staged, "defined": False}, {}
    ) == (
        "configuration_directory (the manager's checkout of the configuration"
        " repository) is not set. Nothing was changed."
    )
    assert (
        cephx_rotate_host_refusal(
            "configuration_directory", {"staged": staged, "defined": True}, {}
        )
        == ""
    )
    assert (
        cephx_rotate_host_refusal(
            "configuration_directory", {"staged": [], "defined": False}, {}
        )
        == ""
    )


def test_host_checkout_places():
    staged = [
        {"name": "client.gnocchi", "class": "openstack"},
        {"name": "client.glance", "class": "openstack"},
    ]
    checked = [
        {
            "name": "client.glance",
            "dest": "/c/glance/ceph.client.glance.keyring",
            "exists": True,
            "writeable": True,
        }
    ]
    text = (
        "client.gnocchi: no directory for its keyring in the configuration"
        " repository's checkout (%s; copy-ceph-keys writes to the same places,"
        " ceph_custom_keys adds more). If the service is not run, delete the key"
        " (ceph auth del <name>) instead of rotating it. Nothing was changed."
    )
    result = {"staged": staged, "checked": checked}
    assert cephx_rotate_host_refusal(
        "checkout_places", result, {"configuration_directory": "/tmp/pt/nocfg"}
    ) == (text % "/tmp/pt/nocfg")
    # A null configuration_directory never gets here: the check of
    # configuration_directory refuses it first (the play passes `defined`
    # false for null).
    assert (
        cephx_rotate_host_refusal(
            "checkout_places", {"staged": staged[1:], "checked": checked}, {}
        )
        == ""
    )


def test_host_checkout_writable():
    def c(dest, exists=True, writeable=True):
        return {"name": "x", "dest": dest, "exists": exists, "writeable": writeable}

    checked = [
        c("/c/a/k1"),
        c("/c/b/k1", writeable=False),
        c("/c/b/k2", writeable=False),
        c("/c/d/k1", exists=False, writeable=False),
        c("/c/d/k2", exists=False, writeable=False),
    ]
    # The missing directories first, then those not writable; each once.
    assert cephx_rotate_host_refusal("checkout_writable", checked, {}) == (
        "/c/d, /c/b cannot be written (a directory for the keyrings in"
        " the checkout). Nothing was changed."
    )
    assert cephx_rotate_host_refusal("checkout_writable", [c("/c/a/k")], {}) == ""
    assert cephx_rotate_host_refusal("checkout_writable", [], {}) == ""


def _without(entries, i, key):
    out = [dict(e) for e in entries]
    del out[i][key]
    return out


FILTERS = FilterModule().filters()


@pytest.mark.parametrize(
    "name, args",
    [
        # The play's facts, built by these filters, are read as they are: a
        # field missing is a bug in the play, stopped by the filter's guard.
        (
            "cephx_rotate_class_refusal",
            lambda: (
                classify(["crash"])[0],
                ctx(["crash"], daemons=_without(DAEMONS, 0, "entity")),
            ),
        ),
        (
            "cephx_rotate_class_refusal",
            lambda: (
                classify(["lockbox"])[0],
                ctx(["lockbox"], lockbox_osds=_without(OSDS, 0, "entity")),
            ),
        ),
        (
            "cephx_rotate_class_refusal",
            lambda: (
                classify([L0])[0],
                ctx([L0], lockbox_osds=_without(OSDS, 0, "doubled")),
            ),
        ),
        (
            "cephx_rotate_class_refusal",
            lambda: ([{"name": "client.glance"}], ctx([])),
        ),
        ("cephx_rotate_plan", lambda: ([{"class": "crash"}], ctx([]))),
        (
            "cephx_rotate_plan",
            lambda: (
                [{"name": "client.osd-lockbox." + U0, "class": "lockbox"}],
                ctx([], lockbox_osds=_without(OSDS, 0, "host")),
            ),
        ),
        (
            "cephx_rotate_host_refusal",
            lambda: (
                "checkout_places",
                {"staged": [{"class": "openstack"}], "checked": []},
                {},
            ),
        ),
        (
            "cephx_rotate_host_refusal",
            lambda: ("checkout_writable", [{"dest": "/c/a/k", "exists": True}], {}),
        ),
        (
            "cephx_rotate_host_refusal",
            lambda: ("checkout_writable", [{"exists": False, "writeable": True}], {}),
        ),
    ],
)
def test_facts_missing_fields_fail_closed(name, args):
    with pytest.raises(AnsibleFilterError) as e:
        FILTERS[name](*args())
    assert str(e.value) == name + ": unexpected input (KeyError)"


def test_host_unknown_check():
    with pytest.raises(AnsibleFilterError, match="no check nope"):
        cephx_rotate_host_refusal("nope", {}, {})


# The daemons and the OSD hosts (cluster reads)


def orch_ps(**by_type):
    return {
        "results": [
            {"item": t, "rc": 0, "stdout": json.dumps(entries)}
            for t, entries in by_type.items()
        ]
    }


def test_daemons():
    reg = orch_ps(
        crash=[
            {"daemon_name": "crash.node-0", "hostname": "node-0", "x": 1},
            {"daemon_name": "crash.node-1", "hostname": "node-1"},
        ],
        rgw=[{"daemon_name": "rgw.default.node-0.abc", "hostname": "node-0"}],
    )
    assert cephx_daemons(reg) == DAEMONS[:3]


def test_daemons_none_listed():
    assert cephx_daemons(orch_ps(crash=[], rgw=[])) == []
    assert cephx_daemons(NO_ITEMS) == []


@pytest.mark.parametrize(
    "stdout, message",
    [
        ('[{"daemon_name": "crash.a"}]', "an entry has no hostname"),
        ('[{"hostname": "h"}]', "an entry has no daemon_name"),
        ('[{"daemon_name": null, "hostname": "h"}]', "daemon_name is not a str"),
        ('[{"daemon_name": "crash.a", "hostname": null}]', "hostname is not a str"),
        ('[{"daemon_name": "", "hostname": "h"}]', "an entry's daemon_name is empty"),
        (
            '[{"daemon_name": "crash.a", "hostname": ""}]',
            "an entry's hostname is empty",
        ),
        ('["crash.a"]', "an entry is not an object"),
        ('{"daemon_name": "crash.a", "hostname": "h"}', "did not print a JSON list"),
        (
            '[{"daemon_name": "crash.a", "hostname": "h"},'
            ' {"daemon_name": "crash.a", "hostname": "h"}]',
            "crash.a is listed twice",
        ),
        ("[not json AQBAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA==", "did not print JSON"),
    ],
)
def test_daemons_unexpected_output_fails_closed(stdout, message):
    reg = {"results": [{"item": "crash", "rc": 0, "stdout": stdout}]}
    with pytest.raises(AnsibleFilterError) as e:
        cephx_daemons(reg)
    assert str(e.value) == "ceph orch ps --daemon-type crash: " + message


def test_daemons_listed_twice_across_types_stops():
    one = [{"daemon_name": "crash.a", "hostname": "h"}]
    with pytest.raises(AnsibleFilterError) as e:
        cephx_daemons(orch_ps(crash=one, rgw=one))
    assert str(e.value) == "ceph orch ps --daemon-type rgw: crash.a is listed twice"


@pytest.mark.parametrize("reg", [{}, {"results": [{"item": "crash", "rc": 0}]}])
def test_daemons_unexpected_results_fail_closed(reg):
    with pytest.raises(AnsibleFilterError):
        cephx_daemons(reg)


def osd_find(n, **found):
    return {"item": n, "rc": 0, "stdout": json.dumps(found)}


def dump(*osds):
    return {"rc": 0, "stdout": json.dumps({"epoch": 1, "osds": list(osds)})}


def test_osd_hosts():
    find = {
        "results": [
            osd_find(0, osd_fsid=U0, host="node-0"),
            osd_find(1, osd_fsid=U1, crush_location={"host": "node-1"}),
            osd_find("2", osd_fsid=U2, host="node-0", crush_location={"host": "x"}),
            osd_find(3, osd_fsid=U2, host="", crush_location={"host": "node-1"}),
        ]
    }
    osds = [{"osd": 0, "up": 1}, {"osd": 1, "up": 0}, {"osd": 2, "up": 1}]
    assert cephx_osd_hosts(find, dump(*osds)) == [
        {"osd": 0, "osd_fsid": U0, "up": True, "host": "node-0"},
        {"osd": 1, "osd_fsid": U1, "up": False, "host": "node-1"},
        {"osd": 2, "osd_fsid": U2, "up": True, "host": "node-0"},
        # Not in the OSD map: not up.
        {"osd": 3, "osd_fsid": U2, "up": False, "host": "node-1"},
    ]


@pytest.mark.parametrize("value, up", [(0, False), (1, True)])
def test_osd_up_values_accepted(value, up):
    find = {"results": [osd_find(0, osd_fsid=U0, host="node-0")]}
    assert cephx_osd_hosts(find, dump({"osd": 0, "up": value}))[0]["up"] is up


@pytest.mark.parametrize("value", [True, False, 2, -1, "1", 1.0, None])
def test_osd_up_values_refused(value):
    # up is exactly the integer 0 or 1: a value of the right shape and the
    # wrong type is refused, not coerced.
    find = {"results": [osd_find(0, osd_fsid=U0, host="node-0")]}
    with pytest.raises(AnsibleFilterError) as e:
        cephx_osd_hosts(find, dump({"osd": 0, "up": value}))
    assert str(e.value) == "ceph osd dump: up is not 0 or 1"


def test_osd_hosts_nothing_asked():
    # The lockbox keys not asked: no OSDs found, the OSD map not read.
    assert cephx_osd_hosts(NO_ITEMS, {"skipped": True, "changed": False}) == []
    # Asked, and the cluster has no OSDs: the OSD map is read all the same.
    assert cephx_osd_hosts(NO_ITEMS, dump()) == []
    with pytest.raises(AnsibleFilterError):
        cephx_osd_hosts(NO_ITEMS, {"rc": 0, "stdout": "{}"})


@pytest.mark.parametrize(
    "found, dumped, message",
    [
        (
            {"host": "node-0"},
            dump({"osd": 0, "up": 1}),
            "ceph osd find 0: the object has no osd_fsid",
        ),
        (
            {"osd_fsid": None, "host": "node-0"},
            dump(),
            "ceph osd find 0: osd_fsid is not a str",
        ),
        (
            {"osd_fsid": "", "host": "node-0"},
            dump(),
            "ceph osd find 0: an entry's osd_fsid is empty",
        ),
        ({"osd_fsid": U0}, dump(), "ceph osd find 0 did not name the host of osd.0"),
        (
            {"osd_fsid": U0, "host": "node-0"},
            dump({"up": 1}),
            "ceph osd dump: an entry of osds has no osd",
        ),
        (
            {"osd_fsid": U0, "host": "node-0"},
            dump({"osd": 0}),
            "ceph osd dump: an entry of osds has no up",
        ),
        (
            {"osd_fsid": U0, "host": "node-0"},
            dump({"osd": "0", "up": 1}),
            "ceph osd dump: osd is not an int",
        ),
        (
            {"osd_fsid": U0, "host": "node-0"},
            dump("ab"),
            "ceph osd dump: an entry of osds is not an object",
        ),
        (
            {"osd_fsid": U0, "host": "node-0"},
            dump({"osd": 0, "up": 0}, {"osd": 0, "up": 1}),
            "ceph osd dump: an OSD is listed twice",
        ),
        (
            {"osd_fsid": U0, "host": "node-0"},
            {"rc": 0, "stdout": '{"x": 1}'},
            "ceph osd dump: the object has no osds",
        ),
        (
            {"osd_fsid": U0, "host": "node-0"},
            {"rc": 0, "stdout": '{"osds": null}'},
            "ceph osd dump: osds is not a list",
        ),
        (
            {"osd_fsid": U0, "host": "node-0"},
            {"rc": 0, "stdout": "[1]"},
            "ceph osd dump: did not print a JSON object",
        ),
        (
            {"osd_fsid": U0, "host": "node-0"},
            {"skipped": True},
            "ceph osd dump: the command was skipped",
        ),
    ],
)
def test_osd_hosts_unexpected_output_fails_closed(found, dumped, message):
    find = {"results": [osd_find(0, **found)]}
    with pytest.raises(AnsibleFilterError) as e:
        cephx_osd_hosts(find, dumped)
    assert str(e.value) == message


@pytest.mark.parametrize("item", [-1, True, "x", "1.0", None, "1" * 5000])
def test_osd_hosts_item_not_an_osd_id(item):
    find = {"results": [osd_find(item, osd_fsid=U0, host="node-0")]}
    with pytest.raises(AnsibleFilterError) as e:
        cephx_osd_hosts(find, dump())
    assert str(e.value) == "ceph osd find: an item is not an OSD id"


def test_osd_hosts_dump_not_json_fails_closed():
    find = {"results": [osd_find(0, osd_fsid=U0, host="node-0")]}
    dumped = {"rc": 0, "stdout": "{AQBAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=="}
    with pytest.raises(AnsibleFilterError) as e:
        cephx_osd_hosts(find, dumped)
    assert str(e.value) == "ceph osd dump: did not print JSON"


# The host status of the daemon hosts (stage 3)


def hosts(*entries, rc=0, stderr=""):
    return {"rc": rc, "stdout": json.dumps(list(entries)), "stderr": stderr}


def host_status(result, daemons=DAEMONS):
    return cephx_rotate_host_refusal(
        "host_status", {"hosts": result, "daemons": daemons}, {}
    )


AGAIN = " Run the command again when the host is online."


def test_host_status_offline_and_maintenance():
    reg = hosts(
        {"hostname": "node-0", "status": "Offline"},
        {"hostname": "node-1", "status": "maintenance"},
        {"hostname": "node-2", "status": "offline"},
    )
    assert host_status(reg) == (
        "node-0 is offline (ceph orch host ls): cephadm cannot redeploy"
        " crash.node-0, rgw.default.node-0.abc there." + AGAIN + " node-1 is in"
        " maintenance (ceph orch host ls): cephadm cannot redeploy crash.node-1,"
        " rgw.default.node-1.xyz there." + AGAIN + " Nothing was changed."
    )


@pytest.mark.parametrize("status", ["OFFLINE", "offline", "Offline"])
def test_host_status_offline_any_case(status):
    reg = hosts({"hostname": "node-0", "status": status})
    assert host_status(reg, DAEMONS[:1]) == (
        "node-0 is offline (ceph orch host ls): cephadm cannot redeploy"
        " crash.node-0 there." + AGAIN + " Nothing was changed."
    )


@pytest.mark.parametrize("status", ["Maintenance", "MAINTENANCE", "maintenance"])
def test_host_status_maintenance_any_case(status):
    reg = hosts({"hostname": "node-0", "status": status})
    assert host_status(reg, DAEMONS[:1]) == (
        "node-0 is in maintenance (ceph orch host ls): cephadm cannot redeploy"
        " crash.node-0 there." + AGAIN + " Nothing was changed."
    )


def test_host_status_online():
    # Status "" is online; so is any other status.
    reg = hosts(
        {"hostname": "node-0", "status": ""},
        {"hostname": "node-1", "status": "online"},
    )
    assert host_status(reg) == ""
    assert host_status(hosts()) == ""


def test_host_status_other_hosts_ignored():
    reg = hosts({"hostname": "node-9", "status": "offline"})
    assert host_status(reg) == ""


def test_host_status_skipped():
    assert host_status({"skipped": True, "changed": False}, []) == ""


def test_host_status_command_failed():
    reg = {
        "rc": 1,
        "stdout": "",
        "stderr": "key AQBAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA==\n",
    }
    assert host_status(reg) == (
        "ceph orch host ls failed (rc 1): key <key>. Nothing was changed."
    )
    assert host_status({"rc": 2, "stdout": ""}) == (
        "ceph orch host ls failed (rc 2). Nothing was changed."
    )
    for stdout in ("", " {}", "nope"):
        assert host_status({"rc": 0, "stdout": stdout}) == (
            "ceph orch host ls did not print JSON. Nothing was changed."
        )


@pytest.mark.parametrize(
    "reg, message",
    [
        (hosts({"status": "offline"}), "ceph orch host ls: an entry has no hostname"),
        (hosts({"hostname": "node-0"}), "ceph orch host ls: an entry has no status"),
        (
            hosts({"hostname": "node-0", "status": None}),
            "ceph orch host ls: status is not a str",
        ),
        (
            hosts({"hostname": None, "status": ""}),
            "ceph orch host ls: hostname is not a str",
        ),
        (hosts("node-0"), "ceph orch host ls: an entry is not an object"),
        (
            hosts(
                {"hostname": "node-0", "status": ""},
                {"hostname": "node-0", "status": "offline"},
            ),
            "ceph orch host ls: a host is listed twice",
        ),
        ({"rc": 0, "stdout": "[not json"}, "ceph orch host ls: did not print JSON"),
        ({"stdout": "[]"}, "ceph orch host ls: the result has no rc"),
        ({"rc": 0}, "ceph orch host ls: the result has no stdout"),
    ],
)
def test_host_status_unexpected_output_fails_closed(reg, message):
    # Every entry is checked, also of hosts without daemons to redeploy.
    with pytest.raises(AnsibleFilterError) as e:
        host_status(reg, DAEMONS[:1])
    assert str(e.value) == message
