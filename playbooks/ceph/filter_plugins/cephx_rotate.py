"""The decisions of cephadm-rotate-keys before any key changes.

cephx_rotate_tokens reads ceph_rotate_keys, cephx_rotate_min_age reads
ceph_rotate_keys_min_age. The checks come in three stages, as the play runs
them: the input (cephx_rotate_input_refusal), before any Ceph command; the
cluster reads (cephx_rotate_read_refusal, one call after each read) and the
classification (cephx_rotate_class_refusal), before the plan is printed;
the hosts and the checkout (cephx_rotate_host_refusal, one call per check),
after it. Each returns the first refusal of its stage, in the play's order
and with its text, or ''. cephx_rotate_classify and cephx_rotate_plan give
the entities to rotate and how.

The play builds ctx once, before the classification:
  tokens          the entries of ceph_rotate_keys (names only, checked)
  openstack_keys  the names of openstack_keys, in their order
                  (cephx_rotate_openstack_names)
  existing        the entities of the cluster (ceph auth export)
  pending         those of them with a pending key
  daemons         the crash and RGW daemons, {daemon, host, entity, class}
  lockbox_osds    the OSDs, {osd, host, osd_fsid, up, entity, lvs,
                  encrypted, doubled} (cephx_lockbox_osds)
  keywords        what each keyword names, for the messages
  configuration_directory  the manager's checkout

The parsers cephx_daemons and cephx_osd_hosts give the play the crash and
RGW daemons and the hosts of the OSDs. What happens once keys change is in
cephx_redeploy (the redeploys), cephx_lockbox (the lockbox keys) and
cephx_rotate_texts (the summary and the failure message).

The input is checked as cephx_common says; the operator's values by the
input refusal. The registered results read here carry no keys, except the
stdout of `ceph auth export`, which is only tested for its first
character.
"""

import importlib.util
import json
import os
import re
import sys
from collections.abc import Mapping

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
_cmd = _common._cmd
_fsid = _common._fsid
_is = _common._is
_loop = _common._loop
_openstack_key_names = _common._openstack_key_names
_osd_map = _common._osd_map
_osds_up = _common._osds_up
_read = _common._read
_records = _common._records
_state = _common._state

UNCHANGED = "Nothing was changed."
KEYWORDS = ("openstack", "crash", "rgw", "bootstrap", "lockbox")
# The classes the keywords crash, rgw, bootstrap and lockbox name, in this
# order, with the prefix of their entity names.
PREFIXES = {
    "crash": "client.crash.",
    "rgw": "client.rgw.",
    "bootstrap": "client.bootstrap-",
    "lockbox": "client.osd-lockbox.",
}
DAEMON_CLASSES = ("crash", "rgw")
NAME = re.compile(r"[A-Za-z0-9._-]+")
# Up to 9 digits: hours and OSD ids, never near int()'s limit on digits.
DIGITS = re.compile(r"[0-9]{1,9}")
# The longest value a refusal shows: a key is 40 characters or more, so a
# shorter text cannot hold one, whatever it is glued to.
SHOWN = 24
CEPH_DAEMON = re.compile(r"(mon|mgr|osd|mds)[.]")


def _class_by_prefix(name):
    """The class of PREFIXES whose prefix the name has, else None."""
    for cls, prefix in PREFIXES.items():
        if name.startswith(prefix):
            return cls
    return None


# Stage 1: the input


def cephx_rotate_tokens(value):
    """The entries of ceph_rotate_keys: a comma-separated string or a list.
    Entries are trimmed and empty ones dropped; an entry that is not a str
    (and a value that is neither a str nor a list) becomes '', which the
    input check counts as not a name."""
    if isinstance(value, str):
        items = value.split(",")
    elif isinstance(value, list):
        items = value
    else:
        items = [value]
    out = []
    for i in items:
        if not isinstance(i, str):
            out.append("")
        elif i.strip():
            out.append(i.strip())
    return out


def _min_age(value):
    """ceph_rotate_keys_min_age as hours: a non-negative int or a string of
    digits; None for anything else (a bool, a float, a negative number,
    other text)."""
    if _is(value, int):
        return value if value >= 0 else None
    if isinstance(value, str) and DIGITS.fullmatch(value):
        return int(value)
    return None


def _quoted(value):
    """A value of the operator's as JSON shows it (a string quoted, None
    as null), if it is short; a longer one is not shown, in case it holds a
    key given by mistake."""
    try:
        text = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return "a value of type " + type(value).__name__
    if len(text) > SHOWN:
        return "a longer value (not shown, in case it is a key)"
    return text


def cephx_rotate_input_refusal(tokens, min_age):
    """The first refusal of the input: entries that are not names (counted,
    not shown: one may be a key), no entries, an invalid min_age."""
    bad = [t for t in tokens if not NAME.fullmatch(t)]
    if bad:
        return (
            "ceph_rotate_keys takes entity names and keywords only, for example"
            " ceph_rotate_keys=client.glance or"
            " ceph_rotate_keys=client.cinder,client.nova; %d of its entries %s"
            " not (not shown, in case it is a key). Keys are generated by the"
            " monitors; this play takes none. %s"
            % (len(bad), "is" if len(bad) == 1 else "are", UNCHANGED)
        )
    if not tokens:
        return (
            "Set ceph_rotate_keys to the entities to rotate, for example osism"
            " apply cephadm-rotate-keys -e ceph_rotate_keys=client.glance. " + UNCHANGED
        )
    if _min_age(min_age) is None:
        return (
            "ceph_rotate_keys_min_age is a number of hours (default 24; 0"
            " disables the check), not %s. %s" % (_quoted(min_age), UNCHANGED)
        )
    return ""


def cephx_rotate_min_age(value):
    """ceph_rotate_keys_min_age as an int, once the input refusal has let
    it pass ("0024" is 24)."""
    hours = _min_age(value)
    if hours is None:
        raise AnsibleFilterError("ceph_rotate_keys_min_age is not a number of hours")
    return hours


def cephx_rotate_classes_asked(tokens):
    """The classes crash, rgw, bootstrap and lockbox (in this order) that
    the entries name, by keyword or by entity name."""
    return [
        c
        for c, prefix in PREFIXES.items()
        if c in tokens or any(t.startswith(prefix) for t in tokens)
    ]


# Stage 2: the cluster reads


def _unchanged(*refusals):
    """The refusals joined, and that nothing was changed; '' without any."""
    errs = [e for e in refusals if e]
    return " ".join(errs) + " " + UNCHANGED if errs else ""


def _starts(first, why="did not print JSON"):
    """A check of _read: the trimmed stdout starts with first (a str or a
    tuple of them)."""
    return lambda stdout: "" if stdout.strip().startswith(first) else why


def _read_one(cmd, result, check):
    if _state(result) == "skipped":
        return ""
    return _unchanged(_read(result, cmd, check))


def _read_auth_export(result):
    check = _starts(("{", "["), "failed to print JSON")
    return _unchanged(_read(result, "ceph auth export", check))


def _read_loop(registered, what, cmd, first):
    """The refusal for the results of a loop over cmd (formatted with each
    item): those that failed or printed no JSON."""
    return _unchanged(
        *(_read(r, cmd % r["item"], _starts(first)) for r in _loop(registered, what))
    )


def _found_host(stdout):
    """The host of `ceph osd find`: host, else crush_location.host; ''
    when neither names one or the output is not a JSON object."""
    try:
        found = json.loads(stdout)
    except ValueError:
        return ""
    if not isinstance(found, Mapping):
        return ""
    host = found.get("host")
    if not (isinstance(host, str) and host):
        location = found.get("crush_location")
        host = location.get("host") if isinstance(location, Mapping) else None
    return host if isinstance(host, str) else ""


def _read_osd_find(result):
    def describe(r):
        def check(stdout):
            if _found_host(stdout):
                return ""
            return "did not name the host of osd.%s" % r["item"]

        return _read(r, "ceph osd find %s" % r["item"], check)

    return _unchanged(*(describe(r) for r in _loop(result, "ceph osd find")))


# What a Tentacle manager prints without an upgrade, also with -f json.
NO_UPGRADE = "There are no upgrades in progress"


def _upgrade(stdout):
    """The status `ceph orch upgrade status` prints; None if it does not say
    whether an upgrade is in progress."""
    if stdout.strip().startswith(NO_UPGRADE):
        return {"in_progress": False}
    try:
        status = json.loads(stdout)
    except ValueError:
        return None
    if isinstance(status, Mapping) and isinstance(status.get("in_progress"), bool):
        return status
    return None


def _read_upgrade_status(result):
    """It failed, does not say whether an upgrade is in progress, or one is
    (a paused one is in progress too)."""
    cmd = "ceph orch upgrade status"
    unknown = "did not say whether an upgrade is in progress"
    refusal = _read(result, cmd, lambda out: "" if _upgrade(out) else unknown)
    if refusal:
        return _unchanged(refusal)
    status = _upgrade(result["stdout"])
    if not status["in_progress"]:
        return ""
    if status.get("is_paused"):
        return _unchanged(
            "A Ceph upgrade is paused (%s): cephadm restarts daemons and rotates"
            " keys itself once it is resumed. Finish the upgrade first (ceph"
            " health detail names why it is paused, ceph orch upgrade resume"
            " continues it)." % cmd
        )
    return _unchanged(
        "A Ceph upgrade is in progress (%s): cephadm restarts daemons and"
        " rotates keys itself meanwhile. Run the command again when the upgrade"
        " is complete." % cmd
    )


READS = {
    "upgrade_status": _read_upgrade_status,
    "auth_export": _read_auth_export,
    "orch_ps": lambda r: _read_loop(
        r, "ceph orch ps", "ceph orch ps --daemon-type %s", "["
    ),
    "osd_ls": lambda r: _read_one("ceph osd ls", r, _starts("[")),
    "osd_find": _read_osd_find,
    "osd_dump": lambda r: _read_one("ceph osd dump", r, _starts("{")),
    "mon_dump": lambda r: _read_one("ceph mon dump", r, _starts("{")),
    "lvs": lambda r: _read_loop(r, "lvs", "lvs on %s", "{"),
}


def cephx_rotate_read_refusal(name, result):
    """The refusal after the cluster read `name` (a key of READS): the
    command failed or printed no JSON. '' when it was skipped."""
    if name not in READS:
        raise AnsibleFilterError("cephx_rotate_read_refusal: no read %s" % name)
    return READS[name](result)


def cephx_rotate_preferred_type(stdout):
    """The type of the keys the monitors make (`ceph mon dump -f json`):
    auth_preferred_cipher, which ceph auth rotate and ceph auth
    get-or-create-pending use (1 aes, 2 aes256k). A monitor map without it
    is decoded by Ceph as aes (MonMap::decode)."""
    what = "ceph mon dump"
    monmap = _records(stdout, what, dict, {})
    if "auth_preferred_cipher" not in monmap:
        return 1
    cipher = monmap["auth_preferred_cipher"]
    if not (isinstance(cipher, Mapping) and _is(cipher.get("value"), int)):
        raise AnsibleFilterError("%s: unexpected auth_preferred_cipher" % what)
    return cipher["value"]


# Stage 2: what the reads found


def _nonempty(entry, fields, what):
    for f in fields:
        if not entry[f]:
            raise AnsibleFilterError("%s: an entry's %s is empty" % (what, f))


def cephx_daemons(orch_ps):
    """The daemons `ceph orch ps --daemon-type <class>` listed (the loop's
    registered result): {daemon, host, entity, class}, the entity being
    client.<daemon>."""
    out, seen = [], set()
    for r in _loop(orch_ps, "ceph orch ps"):
        cls = r["item"]
        what = "ceph orch ps --daemon-type %s" % cls
        listed = _records(
            _cmd(r, what)["stdout"], what, list, {"daemon_name": str, "hostname": str}
        )
        for d in listed:
            _nonempty(d, ("daemon_name", "hostname"), what)
            if d["daemon_name"] in seen:
                raise AnsibleFilterError(
                    "%s: %s is listed twice" % (what, d["daemon_name"])
                )
            seen.add(d["daemon_name"])
            out.append(
                {
                    "daemon": d["daemon_name"],
                    "host": d["hostname"],
                    "entity": "client." + d["daemon_name"],
                    "class": cls,
                }
            )
    return out


def _osd_id(item):
    """An item of the loop over `ceph osd ls`: an OSD id, an int (or its
    digits)."""
    if _is(item, int) and item >= 0:
        return item
    if isinstance(item, str) and DIGITS.fullmatch(item):
        return int(item)
    raise AnsibleFilterError("ceph osd find: an item is not an OSD id")


def cephx_osd_hosts(osd_find, osd_dump):
    """Each OSD `ceph osd find` found (the loop's registered result), with its
    osd_fsid, its host and whether `ceph osd dump` has it up (an OSD missing
    from the OSD map is not): {osd, osd_fsid, up, host}. The OSD map is not
    read when it was skipped (no lockbox key asked for, no OSD found)."""
    found = _loop(osd_find, "ceph osd find")
    if _state(osd_dump) == "skipped" and not found:
        return []
    up = _osds_up(osd_dump)
    out = []
    for r in found:
        n = _osd_id(r["item"])
        what = "ceph osd find %d" % n
        stdout = _cmd(r, what)["stdout"]
        f = _records(stdout, what, dict, {"osd_fsid": str})
        _nonempty(f, ("osd_fsid",), what)
        host = _found_host(stdout)
        if not host:
            raise AnsibleFilterError("%s did not name the host of osd.%d" % (what, n))
        out.append(
            {"osd": n, "osd_fsid": f["osd_fsid"], "up": up.get(n, False), "host": host}
        )
    return out


# Stage 2: the classification


def cephx_rotate_openstack_names(openstack_keys):
    """The names of the entries of openstack_keys, for ctx: a value that is
    not a list, or an entry without a name, stops."""
    return _openstack_key_names(openstack_keys)


def _openstack_names(ctx):
    """The entries of openstack_keys that are rotated as OpenStack keys: not
    client.admin, nor an entity of another class."""
    return [
        n
        for n in ctx["openstack_keys"]
        if n != "client.admin" and _class_by_prefix(n) is None
    ]


def _class_of(name, openstack):
    if name == "client.admin":
        return "admin"
    cls = _class_by_prefix(name)
    if cls:
        return cls
    if name in openstack:
        return "openstack"
    if CEPH_DAEMON.match(name):
        return "daemon"
    return "unknown"


def _keyword_names(keyword, ctx, openstack):
    existing = ctx["existing"]
    if keyword == "openstack":
        return [n for n in openstack if n in existing]
    if keyword in DAEMON_CLASSES:
        return list(
            dict.fromkeys(d["entity"] for d in ctx["daemons"] if d["class"] == keyword)
        )
    if keyword == "bootstrap":
        return [n for n in existing if n.startswith(PREFIXES["bootstrap"])]
    return [o["entity"] for o in ctx["lockbox_osds"] if o["encrypted"] and o["up"]]


def cephx_rotate_classify(tokens, ctx):
    """Each entity named, with its class and the keyword that named it ('' for
    a name given as such). A keyword stands for the entities of its class:
    openstack for the entries of openstack_keys that exist, crash and rgw for
    the keys of the daemons, bootstrap for the client.bootstrap-* entities,
    lockbox for the lockbox keys of the encrypted OSDs that are up."""
    openstack = _openstack_names(ctx)
    out = []
    for t in tokens:
        if t in KEYWORDS:
            out.extend(
                {"name": n, "class": t, "keyword": t}
                for n in _keyword_names(t, ctx, openstack)
            )
        else:
            out.append({"name": t, "keyword": "", "class": _class_of(t, openstack)})
    return out


def cephx_rotate_skipped(tokens, ctx):
    """The OpenStack keys the keyword openstack skipped: not on the cluster."""
    if "openstack" not in tokens:
        return []
    return [n for n in _openstack_names(ctx) if n not in ctx["existing"]]


def _names_of(classified, *classes):
    return [c["name"] for c in classified if c["class"] in classes]


def _refuse_ceph_daemons(classified, ctx):
    names = _names_of(classified, "daemon")
    if names:
        return (
            "%s: the keys of Ceph daemons (mon., mgr.*, osd.*, mds.*) are rotated"
            " by cephadm's upgrade, not by this play. %s"
            % (", ".join(names), UNCHANGED)
        )
    return ""


def _refuse_unknown(classified, ctx):
    names = _names_of(classified, "unknown")
    if names:
        return (
            "%s: not a key this play rotates. It takes the keywords openstack,"
            " crash, rgw, bootstrap and lockbox, the entries of openstack_keys"
            " (%s), client.admin, client.crash.*, client.rgw.*,"
            " client.bootstrap-* and client.osd-lockbox.*. Tenant keys (Manila)"
            " are rotated through Manila's access rules. %s"
            % (", ".join(names), ", ".join(ctx["openstack_keys"]), UNCHANGED)
        )
    return ""


def _refuse_twice(classified, ctx):
    tokens = ctx["tokens"]
    named = [t for t in tokens if t in KEYWORDS] + [c["name"] for c in classified]
    twice = list(dict.fromkeys(n for n in named if named.count(n) > 1))
    if not twice:
        return ""
    keywords = ctx["keywords"]
    used = [k for k in keywords if k in tokens]
    why = (
        " (%s)"
        % "; ".join("the keyword %s includes %s" % (k, keywords[k]) for k in used)
        if used
        else ""
    )
    return "ceph_rotate_keys names an entity more than once: %s%s. %s" % (
        ", ".join(twice),
        why,
        UNCHANGED,
    )


def _refuse_cinder_alone(classified, ctx):
    names = [c["name"] for c in classified]
    if ("client.cinder" in names) != ("client.nova" in names):
        return (
            "client.cinder and client.nova must be rotated together"
            " (ceph_rotate_keys=client.cinder,client.nova): Nova uses both, and"
            " every running guest is migrated after their rotation. " + UNCHANGED
        )
    return ""


def _refuse_daemon_keys_unused(classified, ctx):
    existing = ctx["existing"]
    used = [d["entity"] for d in ctx["daemons"]]
    names = [
        "%s: no %s daemon uses it"
        % (c["name"], "crash" if c["class"] == "crash" else "RGW")
        for c in classified
        if c["class"] in DAEMON_CLASSES
        and c["name"] in existing
        and c["name"] not in used
    ]
    if names:
        return (
            "%s (ceph orch ps). A key no daemon uses is deleted (ceph auth del"
            " <name>), not rotated. %s" % ("; ".join(names), UNCHANGED)
        )
    return ""


def _refuse_lockbox_unused(classified, ctx):
    existing = ctx["existing"]
    osds = ctx["lockbox_osds"]
    named = _names_of(classified, "lockbox")
    keyword = "lockbox" in ctx["tokens"]
    msgs = [
        "osd.%s has a lockbox key (%s), but no logical volume on %s with the tags"
        " ceph.osd_id=%s and ceph.osd_fsid=%s has a ceph.cephx_lockbox_secret"
        " tag (lvs -o vg_name,lv_name,lv_tags): the copies of its key cannot be"
        " found." % (o["osd"], o["entity"], o["host"], o["osd"], o["osd_fsid"])
        for o in osds
        if not o["encrypted"]
        and o["entity"] in existing
        and (keyword or o["entity"] in named)
    ]
    entities = [o["entity"] for o in osds]
    msgs += [
        "%s: no encrypted OSD uses it (ceph osd ls, ceph osd find, the LV tags on"
        " the OSD hosts). A key no OSD uses is deleted (ceph auth del %s), not"
        " rotated." % (n, n)
        for n in named
        if n in existing and n not in entities
    ]
    return _unchanged(*msgs)


def _refuse_lockbox_down(classified, ctx):
    named = [t for t in ctx["tokens"] if t.startswith(PREFIXES["lockbox"])]
    down = [
        "%s: osd.%s is down (ceph osd dump); its lockbox key is not rotated while"
        " it is down." % (o["entity"], o["osd"])
        for o in ctx["lockbox_osds"]
        if o["encrypted"] and not o["up"] and o["entity"] in named
    ]
    if down:
        return "%s Run the command again when it is up. %s" % (
            " ".join(down),
            UNCHANGED,
        )
    return ""


def _refuse_lockbox_doubled(classified, ctx):
    """An LV of an OSD whose lockbox key is rotated has two
    ceph.cephx_lockbox_secret tags: which copy is in force is not known
    (ceph-volume never writes two). Names the LVs, never a tag."""
    named = _names_of(classified, "lockbox")
    msgs = [
        "Two ceph.cephx_lockbox_secret tags on %s (osd.%s): refused." % (lv, o["osd"])
        for o in ctx["lockbox_osds"]
        if o["entity"] in named
        for lv in o["doubled"]
    ]
    return _unchanged(*msgs)


def _refuse_missing(classified, ctx):
    existing = ctx["existing"]
    names = [c["name"] for c in classified if c["name"] not in existing]
    if names:
        return (
            "%s: does not exist on the cluster (ceph auth export). This play"
            " gives existing entities new keys; cephadm-pools creates the keys of"
            " openstack_keys. %s" % (", ".join(names), UNCHANGED)
        )
    return ""


def _refuse_pending(classified, ctx):
    pending = ctx["pending"]
    names = [n for n in _names_of(classified, *ROTATED_CLASSES) if n in pending]
    if names:
        return (
            "%s: %s (ceph auth export), staged outside this play, which rotates"
            " the keys of crash, RGW and bootstrap without staging. Rotating"
            " would discard it. Decide for each: ceph auth commit-pending <name>"
            " puts the pending key in force, ceph auth clear-pending <name> drops"
            " it; then run the command again. %s"
            % (
                ", ".join(names),
                "has a pending key" if len(names) == 1 else "have pending keys",
                UNCHANGED,
            )
        )
    return ""


# In the play's order: the first that applies is the refusal.
CLASS_CHECKS = (
    _refuse_ceph_daemons,
    _refuse_unknown,
    _refuse_twice,
    _refuse_cinder_alone,
    _refuse_daemon_keys_unused,
    _refuse_lockbox_unused,
    _refuse_lockbox_down,
    _refuse_lockbox_doubled,
    _refuse_missing,
    _refuse_pending,
)


def cephx_rotate_class_refusal(classified, ctx):
    """The first refusal of the classification, or ''."""
    for check in CLASS_CHECKS:
        refusal = check(classified, ctx)
        if refusal:
            return refusal
    return ""


# The plan


def cephx_rotate_plan(classified, ctx):
    """The plan: entities ({name, class}, in order); staged (the OpenStack
    keys and client.admin); lockbox ({name, osd, host}, one OSD after the
    other); groups to rotate ({names, class, one_at_a_time, daemons}: the
    crash keys together, each RGW key on its own, the bootstrap keys
    together)."""
    entities = [{"name": c["name"], "class": c["class"]} for c in classified]
    lockbox = []
    for e in entities:
        if e["class"] != "lockbox":
            continue
        osds = [o for o in ctx["lockbox_osds"] if o["entity"] == e["name"]]
        if not osds:
            raise AnsibleFilterError("%s: no OSD in the plan" % e["name"])
        lockbox.append(
            {"name": e["name"], "osd": osds[0]["osd"], "host": osds[0]["host"]}
        )
    daemons = ctx["daemons"]
    groups = []
    crash = [e["name"] for e in entities if e["class"] == "crash"]
    if crash:
        groups.append(
            {
                "names": crash,
                "class": "crash",
                "one_at_a_time": False,
                "daemons": [d for d in daemons if d["entity"] in crash],
            }
        )
    for e in entities:
        if e["class"] == "rgw":
            groups.append(
                {
                    "names": [e["name"]],
                    "class": "rgw",
                    "one_at_a_time": True,
                    "daemons": [d for d in daemons if d["entity"] == e["name"]],
                }
            )
    boot = [e["name"] for e in entities if e["class"] == "bootstrap"]
    if boot:
        groups.append(
            {"names": boot, "class": "bootstrap", "one_at_a_time": False, "daemons": []}
        )
    return {
        "entities": entities,
        "staged": [e for e in entities if e["class"] in STAGED_CLASSES],
        "lockbox": lockbox,
        "groups": groups,
    }


# Stage 3: the hosts and the checkout, after the printed plan


def _stat_flag(stat, key, what):
    if key not in stat:
        raise AnsibleFilterError("%s: the stat has no %s" % (what, key))
    if not isinstance(stat[key], bool):
        raise AnsibleFilterError("%s: the stat's %s is not a bool" % (what, key))
    return stat[key]


def _host_monitors(result, ctx):
    """/etc/ceph on the monitor hosts (the stat loop; a skipped item was not
    checked): an existing /etc/ceph that is not a directory, then one that
    is not writable. A missing one is created when the keyrings are
    written."""
    what = "the monitor hosts"
    not_dirs, not_writable = [], []
    for r in _loop(result, what):
        state = _state(r)
        if state == "skipped":
            continue
        if state != "ok":
            raise AnsibleFilterError("%s: the stat %s" % (what, state))
        stat = r.get("stat")
        if not isinstance(stat, Mapping):
            raise AnsibleFilterError("%s: the result has no stat" % what)
        if not _stat_flag(stat, "exists", what):
            continue
        if not _stat_flag(stat, "isdir", what):
            not_dirs.append(r["item"])
        elif not _stat_flag(stat, "writeable", what):
            not_writable.append(r["item"])
    hosts = not_dirs + not_writable
    if hosts:
        return "/etc/ceph is not a writable directory on %s. %s" % (
            ", ".join(hosts),
            UNCHANGED,
        )
    return ""


def _host_fsid(result, ctx):
    return _read_one("ceph fsid", result, _fsid)


def _host_configuration_directory(result, ctx):
    """{staged, defined}: configuration_directory is needed for the staged
    keys; defined is false when it is unset or null."""
    if result["staged"] and not result["defined"]:
        return (
            "configuration_directory (the manager's checkout of the configuration"
            " repository) is not set. " + UNCHANGED
        )
    return ""


def _host_checkout_places(result, ctx):
    placed = [c["name"] for c in result["checked"]]
    names = [s["name"] for s in result["staged"] if s["name"] not in placed]
    if names:
        return (
            "%s: no directory for its keyring in the configuration repository's"
            " checkout (%s; copy-ceph-keys writes to the same places,"
            " ceph_custom_keys adds more). If the service is not run, delete the"
            " key (ceph auth del <name>) instead of rotating it. %s"
            % (", ".join(names), ctx["configuration_directory"], UNCHANGED)
        )
    return ""


def _host_checkout_writable(result, ctx):
    """The directories of the checkout that are missing, then those that
    cannot be written, each named once."""
    missing = [os.path.dirname(c["dest"]) for c in result if not c["exists"]]
    locked = [os.path.dirname(c["dest"]) for c in result if not c["writeable"]]
    dirs = list(dict.fromkeys(missing + locked))
    if dirs:
        return (
            "%s cannot be written (a directory for the keyrings in the checkout). %s"
            % (", ".join(dirs), UNCHANGED)
        )
    return ""


def _host_status(result, ctx):
    """`ceph orch host ls` ({hosts: its result, daemons: those to
    redeploy}): it failed or printed no JSON, or a daemon host is offline or
    in maintenance (any case; status "" is online). '' when it was skipped."""
    if _state(result["hosts"]) == "skipped":
        return ""
    what = "ceph orch host ls"
    refusal = _read(result["hosts"], what, _starts("["))
    if refusal:
        return _unchanged(refusal)
    fields = {"hostname": str, "status": str}
    entries = _records(result["hosts"]["stdout"], what, list, fields)
    names = [h["hostname"] for h in entries]
    if len(set(names)) != len(names):
        raise AnsibleFilterError("%s: a host is listed twice" % what)
    errs = []
    for h in entries:
        status = h["status"].lower()
        if status not in ("offline", "maintenance"):
            continue
        on = [d["daemon"] for d in result["daemons"] if d["host"] == h["hostname"]]
        if not on:
            continue
        errs.append(
            "%s is %s (ceph orch host ls): cephadm cannot redeploy %s there. Run"
            " the command again when the host is online."
            % (
                h["hostname"],
                "offline" if status == "offline" else "in maintenance",
                ", ".join(on),
            )
        )
    return _unchanged(*errs)


HOST_CHECKS = {
    "monitors": _host_monitors,
    "fsid": _host_fsid,
    "configuration_directory": _host_configuration_directory,
    "checkout_places": _host_checkout_places,
    "checkout_writable": _host_checkout_writable,
    "host_status": _host_status,
}


def cephx_rotate_host_refusal(name, result, ctx):
    """The refusal of the host check `name` (a key of HOST_CHECKS) on its
    result, or ''."""
    if name not in HOST_CHECKS:
        raise AnsibleFilterError("cephx_rotate_host_refusal: no check %s" % name)
    return HOST_CHECKS[name](result, ctx)


class FilterModule:
    def filters(self):
        return {
            f.__name__: _guarded(f.__name__)(f)
            for f in (
                cephx_rotate_tokens,
                cephx_rotate_input_refusal,
                cephx_rotate_min_age,
                cephx_rotate_classes_asked,
                cephx_rotate_openstack_names,
                cephx_rotate_read_refusal,
                cephx_rotate_preferred_type,
                cephx_rotate_classify,
                cephx_rotate_skipped,
                cephx_rotate_class_refusal,
                cephx_rotate_plan,
                cephx_rotate_host_refusal,
                cephx_daemons,
                cephx_osd_hosts,
            )
        }
