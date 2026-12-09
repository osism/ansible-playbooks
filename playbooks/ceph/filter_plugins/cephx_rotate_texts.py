"""The texts of cephadm-rotate-keys once keys change: the failure message
of the rescue (cephx_rotate_failure), the summary with the next steps
(cephx_rotate_summary) and the closing warning (cephx_rotate_warning).

Both read the entries of _rotate_keys_done, one per entity handled, as the
task files write them:
  openstack, admin       {name, class, action, checkout, monitors}
  crash, rgw, bootstrap  {name, class, action, checkout, monitors,
                          redeployed, kept}
  lockbox                {name, class, action, osd, host, written,
                          restarted, commit}

The plays build these entries with their own filters, so they are read as
they are: a missing field or an unknown class or action is a bug in the
play and stops it (an AnsibleFilterError naming the filter). The
failure message is plain sentences, one space between them. No entry
carries a key.
"""

import importlib.util
import os
import sys

from ansible.errors import AnsibleFilterError


def _load_common():
    # cephx_common.py by its path, as its docstring explains.
    name = "_cephx_common"
    if name not in sys.modules:
        path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "cephx_common.py"
        )
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sys.modules[name] = module
    return sys.modules[name]


_common = _load_common()
_guarded = _common._guarded
ROTATED_CLASSES = _common.ROTATED_CLASSES
STAGED_CLASSES = _common.STAGED_CLASSES

GUESTS = ("client.cinder", "client.nova")
USED_RARELY = ("client.glance", "client.cinder-backup")

# The actions of _set-entity-key.yml as the failure message names them.
ACTIONS = {
    "staged": "staged",
    "already_staged": "already staged",
    "rotated": "rotated",
    "skipped_recent": "no new key",
}


def _join(items):
    return ", ".join(map(str, items))


# The failure message of the rescue

AGAIN = (
    "run the same command again: an entity staged in this run keeps its "
    "pending key (or, once committed, gets no new key before "
    "ceph_rotate_keys_min_age), and its files are written again; an entity "
    "rotated in this run gets no new key before ceph_rotate_keys_min_age, and "
    "each of its daemons that does not run with its key is redeployed."
)
AGAIN_MIN_AGE_0 = (
    "run the command again, but without -e ceph_rotate_keys_min_age=0: with "
    "it, every entity rotated or committed in this run would get a new key "
    "again. Without it (the default, 24 hours): an entity staged in this run "
    "keeps its pending key (or, once committed, gets no new key), and its "
    "files are written again; an entity rotated in this run gets no new key, "
    "and each of its daemons that does not run with its key is redeployed."
)
LOCKBOX_AGAIN = (
    "A lockbox key staged in this run keeps its pending key, both copies are "
    "written again, and its OSD is restarted while the key is pending."
)
# After a stop on two ceph.cephx_lockbox_secret tags of an LV: the next run
# refuses the OSD's key until they are fixed.
FIX_TAGS = (
    "First leave one ceph.cephx_lockbox_secret tag on each of %s (osd.%s), "
    "with the key in force next (see the error above): until then, a run "
    "refuses the lockbox key of osd.%s. Then "
)


def _done_failure(d):
    """One entry of _rotate_keys_done as a sentence."""
    cls = d["class"]
    if cls in STAGED_CLASSES:
        return "%s: %s, written to the checkout%s." % (
            d["name"],
            ACTIONS[d["action"]],
            " and the monitor hosts" if d["monitors"] else "",
        )
    if cls == "lockbox":
        if not d["restarted"]:
            rs = "not restarted (no pending key)"
        elif d["commit"] == "start":
            rs = "restarted, key committed by its start"
        else:
            rs = "restarted, key committed by this play"
        return "%s (osd.%s on %s): %s, %s, %s." % (
            d["name"],
            d["osd"],
            d["host"],
            ACTIONS[d["action"]],
            "copies written" if d["written"] else "copies match",
            rs,
        )
    if cls in ROTATED_CLASSES:
        out = "%s: %s" % (d["name"], ACTIONS[d["action"]])
        if d["redeployed"]:
            out += "; redeployed: " + _join(d["redeployed"])
        if d["kept"]:
            out += "; running with this key, not redeployed: " + _join(d["kept"])
        return out + "."
    raise AnsibleFilterError("cephx_rotate_failure: an entry of an unknown class")


def _group_failure(name, group, current):
    """The group of keys in progress: the results of its rotations so far
    and, if it has daemons, which of them were redeployed."""
    acts = [r for r in current["results"] if r["name"] in group["names"]]
    if acts:
        done = ", ".join("%s: %s" % (r["name"], ACTIONS[r["action"]]) for r in acts)
    else:
        done = "no key rotated"
    if group["daemons"]:
        done += "; redeployed: %s of %s" % (
            _join(current["redeployed"]) or "none",
            _join(x["daemon"] for x in group["daemons"]),
        )
    return "%s: not finished (%s)." % (name, done)


def _osd_failure(osd, current):
    """The lockbox entity in progress."""
    if current["action"]:
        act = ACTIONS[current["action"]]
    else:
        act = "its key may have been staged"
    w = current["written"]
    copies = (
        "copies not all written"
        if w is None
        else "copies written" if w else "copies match"
    )
    rs = "osd.%s restarted" % osd["osd"] if current["restarted"] else "not restarted"
    return "%s (osd.%s on %s): not finished (%s, %s, %s)." % (
        osd["name"],
        osd["osd"],
        osd["host"],
        act,
        copies,
        rs,
    )


def _entity_failure(name, current):
    """A staged entity in progress."""
    if current["action"]:
        why = ACTIONS[current["action"]] + ", its files not all written"
    else:
        why = "its key may have been staged"
    return "%s: not finished (%s)." % (name, why)


def cephx_rotate_failure(done, current, ctx):
    """The failure message after a stop while keys change: what was done,
    what was in progress, and how the next run continues.

    current: what was in progress, as the task files note it:
      name        _rotate_keys_current ('' between entities)
      group       _rotate_keys_current_group ({} outside a group)
      results     _set_entity_key_results
      redeployed  _redeploy_daemons_redeployed
      osd         _rotate_keys_current_osd ({} outside a lockbox entity)
      action      _rotate_keys_current_action
      written     _rotate_keys_current_written (None: not all written)
      restarted   _restart_osd_restarted
      doubled     the LVs of the OSD in progress with two
                  ceph.cephx_lockbox_secret tags (_sync-lockbox.yml)
    ctx: min_age (the int of the input checks), lockbox (the lockbox plan).
    """
    name = current["name"]
    group = current["group"]
    osd = current["osd"]
    parts = ["The run stopped at %s (see the error above)." % (name or "an entity")]
    parts += [_done_failure(d) for d in done]
    if group:
        parts.append(_group_failure(name, group, current))
    elif osd:
        parts.append(_osd_failure(osd, current))
    elif name:
        parts.append(_entity_failure(name, current))
    again = AGAIN_MIN_AGE_0 if ctx["min_age"] == 0 else AGAIN
    if osd and current["doubled"]:
        again = FIX_TAGS % (_join(current["doubled"]), osd["osd"], osd["osd"]) + again
    else:
        again = again[0].upper() + again[1:]
    parts.append(again)
    if ctx["lockbox"]:
        parts.append(LOCKBOX_AGAIN)
    return " ".join(parts)


# The summary and the next steps

STAGED = "staged"
ALREADY_STAGED = "already staged (pending key of an earlier run, the same key)"
YOUNGER = (
    "no new key: the active key is younger than %d hours "
    "(ceph_rotate_keys_min_age; 0 rotates again)"
)
NEXT_STAGED = (
    "Next steps, now and one directly after the other (staged keys are not "
    "left lying around):"
)
NEXT_COMMITTED = (
    ", if the repository or the services do not have this key yet (whoever "
    "still holds the old key cannot open new connections), now and one "
    "directly after the other:"
)
STEP_COPY = (
    "1. Copy the keyring files listed under checkout above from the "
    "manager's checkout into your configuration repository (encrypt them "
    "first if your repository keeps keyrings encrypted), commit, push, then: "
    "osism apply configuration"
)
STEP_MIGRATE = (
    "3. Directly after osism apply nova: live-migrate every running guest, "
    "for each compute node: osism manage compute migrate --yes "
    "--no-cold-migration <host> (it waits for each migration; a guest may be "
    "migrated twice, which does no harm). Shut-off guests need nothing."
)
STEP_CHECK_GUESTS = (
    "4. osism validate ceph-keys: the migrate command also reports a failed "
    "migration as completed, so this check decides. running-guests names "
    "each guest still holding the old key; live-migrate it with osism manage "
    "server migrate --yes <guest UUID>, or stop and start it if it cannot be "
    "live-migrated, and check again until none is named."
)
STEP_CHECK = "3. osism validate ceph-keys"
USED_RARELY_TEXT = (
    "client.glance and client.cinder-backup may connect to Ceph only when "
    "used: if the check still reports a pending key for one of them after its "
    "apply, upload or download an image (client.glance) or create a backup "
    "(client.cinder-backup), then check again."
)
NO_TEST_LOGIN = (
    "Do not use the staged keyring by hand (no test login with it): its first "
    "use commits it, and so does any failed login for the entity with a wrong "
    "key. From the commit on, the old key stops working, and whoever still "
    "holds it cannot open new connections until it is applied."
)
FREEZE = (
    "no monitor or OSD restart until every guest is migrated, no node reboot, "
    "no Ceph upgrade. Each would freeze the guests not yet migrated; a frozen "
    "guest needs openstack server reboot --hard (live migration does not work "
    "on it)."
)
GUESTS_STAGED = (
    "client.cinder and client.nova were staged at %s; they are committed at "
    "their first use, at the latest by osism apply cinder and osism apply "
    "nova. From that commit on: " + FREEZE
)
GUESTS_IN_FORCE = (
    "The new keys of client.cinder and client.nova are already in force. "
    "Until every running guest is migrated (step 3): " + FREEZE
)
ADMIN_STAGED = (
    "client.admin: until its commit and cephadm's next refresh, ceph and "
    "cephadm shell on the monitors cannot read their admin keyring (cephadm "
    "writes it with the pending key line), and the check reports "
    "monitor-copies failed for client.admin; run it again about ten minutes "
    "after osism apply cephclient. The manager's ceph keeps working with the "
    "old key until the commit. If the commit comes early and the manager's "
    "ceph fails: osism apply cephclient installs the staged keyring from the "
    "checkout."
)
ADMIN_IN_FORCE = (
    "client.admin: its new key is already in force. If the manager's ceph "
    "fails with the old key: osism apply cephclient installs the keyring from "
    "the checkout."
)
ROTATED_DONE = (
    ": nothing else to do (these keys never leave Ceph). Check: osism "
    "validate ceph-keys"
)


def _per_entity(done, ctx):
    younger = YOUNGER % ctx["min_age"]
    # The actions _set-entity-key.yml gives: the staged classes and lockbox
    # are staged, the rotated classes rotated at once.
    stage = {"staged": STAGED, "already_staged": ALREADY_STAGED}
    lockbox = dict(stage, skipped_recent=younger)
    staged = dict(
        stage,
        skipped_recent=younger
        + "; its files were written again with that key (see the next steps)",
    )
    rotated = {"rotated": "rotated", "skipped_recent": younger}
    out = []
    for d in done:
        cls, action = d["class"], d["action"]
        if cls == "lockbox":
            out.append(
                "%s (osd.%s on %s): %s"
                % (d["name"], d["osd"], d["host"], lockbox[action])
            )
            if not d["restarted"]:
                rs = "not restarted (no pending key)"
            elif d["commit"] == "start":
                rs = "restarted, the OSD's start committed the key"
            else:
                rs = (
                    "restarted; the key was still pending after the restart, "
                    "committed by this play (ceph auth commit-pending)"
                )
            copies = "copies written" if d["written"] else "copies match"
            out.append("  %s, %s" % (copies, rs))
            if d["written"]:
                out.append("  written: " + _join(d["written"]))
        elif cls in ROTATED_CLASSES:
            out.append("%s: %s" % (d["name"], rotated[action]))
            if d["redeployed"]:
                out.append("  redeployed: " + _join(d["redeployed"]))
            if d["kept"]:
                out.append(
                    "  running with this key, not redeployed: " + _join(d["kept"])
                )
        elif cls in STAGED_CLASSES:
            out.append("%s: %s" % (d["name"], staged[action]))
            out += ["  checkout: %s" % p for p in d["checkout"]]
            if d["monitors"]:
                out.append(
                    "  monitors: /etc/ceph/ceph.%s.keyring on %s"
                    % (d["name"], _join(ctx["mons"]))
                )
        else:
            raise AnsibleFilterError(
                "cephx_rotate_summary: an entry of an unknown class"
            )
    return out if out else ["Nothing to rotate."]


def _step_apply(handled, services, staged):
    """Step 2: the services to apply, in the order of the entities."""
    unmapped = [n for n in handled if n not in services]
    applies = list(
        dict.fromkeys(s for n in handled if n in services for s in services[n])
    )
    step = ", then ".join("osism apply " + s for s in applies)
    if unmapped:
        users = "the services that use " + _join(unmapped)
        step = step + " and " + users if step else "Apply " + users
    return (
        "2. "
        + step
        + "."
        + (" The first use of a new key commits it." if staged else "")
    )


def _next_steps(done, ctx):
    rotated = [d["name"] for d in done if d["class"] in ROTATED_CLASSES + ("lockbox",)]
    done_staged = [d for d in done if d["class"] in STAGED_CLASSES]
    handled = [d["name"] for d in done_staged]
    staged = [
        d["name"] for d in done_staged if d["action"] in ("staged", "already_staged")
    ]
    committed = [d["name"] for d in done_staged if d["action"] == "skipped_recent"]
    out = []
    if handled:
        guests = any(g in handled for g in GUESTS)
        if staged:
            out.append(NEXT_STAGED)
        if committed:
            out.append(
                (
                    "For "
                    + _join(committed)
                    + ", whose new key is already in force: the same steps"
                    if staged
                    else "Next steps"
                )
                + NEXT_COMMITTED
            )
        out.append(STEP_COPY)
        out.append(_step_apply(handled, ctx["services"], staged))
        if guests:
            out.append(STEP_MIGRATE)
            out.append(STEP_CHECK_GUESTS)
        else:
            out.append(STEP_CHECK)
        if any(n in USED_RARELY for n in staged):
            out.append(USED_RARELY_TEXT)
        if staged:
            out.append(NO_TEST_LOGIN)
        if any(g in staged for g in GUESTS):
            out.append(GUESTS_STAGED % ctx["now"])
        elif guests:
            out.append(GUESTS_IN_FORCE)
        if "client.admin" in staged:
            out.append(ADMIN_STAGED)
        elif "client.admin" in handled:
            out.append(ADMIN_IN_FORCE)
    if rotated:
        out.append(_join(rotated) + ROTATED_DONE)
    return out


def cephx_rotate_summary(done, ctx):
    """The lines of the summary: each entity done, then the next steps.

    ctx: min_age (the int of the input checks), mons (the monitor hosts),
    services (_cephx_key_services: the services to apply per entity), now
    (the time, as 'YYYY-MM-DD HH:MM UTC').
    """
    return _per_entity(done, ctx) + _next_steps(done, ctx)


# The closing warning

KEY_TYPES = {1: "aes", 2: "aes256k"}
WARN_YOUNG = (
    "No new key for %s: the active key is younger than %d hours "
    "(ceph_rotate_keys_min_age). That is expected when that key came from "
    "an earlier run, for example when this run continues a failed one. To "
    "give a new key anyway, run the same command again with "
    "-e ceph_rotate_keys_min_age=0."
)
WARN_OLD = (
    "The key in force next of %s is of type %s, not %s, the type the "
    "monitors make (auth_preferred_cipher): it was staged before that "
    "changed. Once it is committed (see the next steps), run the same "
    "command again to replace it."
)
WARN_OLD_COMMITTED = (
    "The key of %s is of type %s, not %s, the type the monitors make "
    "(auth_preferred_cipher): it was staged before that changed and "
    "committed in this run. Run the same command again to replace it."
)


def _type_name(t):
    return KEY_TYPES.get(t, "type %s" % t)


def cephx_rotate_warning(results, ctx):
    """The warning after the summary, '' without one: the entities that got
    no new key for their age, and those whose key in force next is not of
    the type the monitors make (a pending key staged before
    auth_preferred_cipher changed: already_staged keeps it).

    results: _set_entity_key_results, {name, action, type} per call, the
    last for an entity its state. ctx: min_age, preferred_type (ints), done
    (_rotate_keys_done): a lockbox entry with a commit (start or play) had
    its pending key committed in this run, so it can be replaced at once.
    """
    last = {}
    for r in results:
        last[r["name"]] = r
    entries = [last[n] for n in last]
    young = [r["name"] for r in entries if r["action"] == "skipped_recent"]
    old = [r for r in entries if r["type"] != ctx["preferred_type"]]
    out = []
    if young:
        out.append(WARN_YOUNG % (_join(young), ctx["min_age"]))
    committed = [
        d["name"] for d in ctx["done"] if d["class"] == "lockbox" and d["commit"]
    ]
    for text, now in ((WARN_OLD, False), (WARN_OLD_COMMITTED, True)):
        these = [r for r in old if (r["name"] in committed) == now]
        for t in dict.fromkeys(r["type"] for r in these):
            out.append(
                text
                % (
                    _join(r["name"] for r in these if r["type"] == t),
                    _type_name(t),
                    _type_name(ctx["preferred_type"]),
                )
            )
    return " ".join(out)


class FilterModule:
    def filters(self):
        return {
            f.__name__: _guarded(f.__name__)(f)
            for f in (
                cephx_rotate_failure,
                cephx_rotate_summary,
                cephx_rotate_warning,
            )
        }
