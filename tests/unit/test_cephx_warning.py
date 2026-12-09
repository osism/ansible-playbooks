import json

import pytest
from ansible.module_utils import basic
from ansible.module_utils.common import warnings
from ansible.module_utils.common.text.converters import to_bytes

import cephx_warning


def run(args):
    # Ansible collects warnings per process; each run is its own here.
    warnings._global_warnings.clear()
    basic._ANSIBLE_ARGS = to_bytes(json.dumps({"ANSIBLE_MODULE_ARGS": args}))
    with pytest.raises(SystemExit):
        cephx_warning.main()


def output(capsys):
    return json.loads(capsys.readouterr().out)


def test_warns(capsys):
    run({"msg": "No new key for client.glance."})
    out = output(capsys)
    assert out["changed"] is False
    assert out["warnings"] == ["No new key for client.glance."]


def test_empty_message_does_not_warn(capsys):
    run({"msg": ""})
    out = output(capsys)
    assert out["changed"] is False
    assert "warnings" not in out
