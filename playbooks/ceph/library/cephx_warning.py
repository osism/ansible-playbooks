#!/usr/bin/python

from ansible.module_utils.basic import AnsibleModule

DOCUMENTATION = """
---
module: cephx_warning
short_description: Show a text as an Ansible warning
description:
    - Shows I(msg) as an Ansible warning ([WARNING] in the output), so that
      it stands out from the debug lines of a summary. The task succeeds and
      changes nothing; the run's exit code is not affected.
    - An empty I(msg) shows nothing.
options:
    msg:
        description: The text of the warning.
        type: str
        required: true
"""


def main():
    module = AnsibleModule(
        argument_spec=dict(msg=dict(type="str", required=True)),
        supports_check_mode=True,
    )
    if module.params["msg"]:
        module.warn(module.params["msg"])
    module.exit_json(changed=False)


if __name__ == "__main__":
    main()
