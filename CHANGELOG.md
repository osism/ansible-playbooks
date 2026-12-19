# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [v0.20261219.0] - 2026-12-19

### Fixed
- Validate-ceph-rgws now runs keystone EC2 credential and endpoint lookups via `osism openstack` on the manager instead of the plain openstack CLI in osismclient, fixing failed ec2-credentials, s3-functions and endpoint tests on deployments without a plaintext secure.yml, and reports the keystone catalog error when the endpoint lookup itself fails (osism/ansible-playbooks#614)

## [v0.20261218.0] - 2026-12-18

### Added
- Add snmp-exporter play deploying the SNMP exporter via osism.services.snmp_exporter (osism/ansible-playbooks#609, contributed by Freerk-Ole Zakfeld (@fzakfeld))
- Add ipmi-exporter play deploying the IPMI exporter via osism.services.ipmi_exporter (osism/ansible-playbooks#610, contributed by Freerk-Ole Zakfeld (@fzakfeld))
- Copy the cinder key to glance's overlay for sites using Glance's cinder store (osism/ansible-playbooks#611)
- Validate glance's copy of the cinder keyring in validate-ceph-keys to catch stale credentials left after a client.cinder key rotation (osism/ansible-playbooks#611)
- Warn when a ceph key rotation leaves a key unchanged due to its age or type (osism/ansible-playbooks#606)
- Refuse to rotate Ceph keys while a Ceph upgrade is in progress or paused, since cephadm restarts daemons and rotates keys on its own during an upgrade (osism/ansible-playbooks#612)

### Changed
- Reword the old-key-type validation note to describe what it lists instead of a false pass criterion (osism/ansible-playbooks#607)
- Wait for all PGs to be active+clean before redeploying crash and RGW daemons during key rotation, not just before lockbox key rotation (osism/ansible-playbooks#612)

### Fixed
- Fix ceph key rotation silently skipping aes keys younger than the minimum age during the move to aes256k (osism/ansible-playbooks#606)
- Fix ceph key validation reporting client.admin's key as pending when its own first use just committed it (osism/ansible-playbooks#608)
- Treat scrubbing and snapshot-trimming PGs as active+clean so key rotation no longer times out waiting on busy clusters (osism/ansible-playbooks#612)

## [v0.20261202.1] - 2026-12-02

### Added
- Add `cephx_keyring` module to inspect Ceph keyrings and fingerprint keys without exposing them, for use in key rotation (osism/ansible-playbooks#602)
- Add Python lint (flake8, black) and unit test jobs to CI (osism/ansible-playbooks#602)
- Add validate-ceph-keys to check cephx key rotation for pending keys, old key types, monitor and checkout consistency, and guests still running on old keys (osism/ansible-playbooks#602)
- Add tasks to stage and rotate cephx entity keys and write them to the manager's configuration checkout (osism/ansible-playbooks#603)
- Add `cephadm-rotate-keys` play to rotate cephx keys for OpenStack services and client.admin, with staging, distribution to monitors and the configuration checkout, and safety checks before any key change (osism/ansible-playbooks#603)
- cephadm-rotate-keys: rotate crash, RGW and bootstrap keys, redeploying their daemons as needed (osism/ansible-playbooks#603)
- Add lockbox key rotation to cephadm-rotate-keys for encrypted OSDs (osism/ansible-playbooks#603)

### Changed
- Pull the Ceph image in its own cephadm-bootstrap task so download time is no longer hidden inside the cephadm extraction step (osism/ansible-playbooks#600)
- Share copy-ceph-keys' keyring paths via a vars file so other plays can reuse them (osism/ansible-playbooks#602)

### Fixed
- Let the fire-and-forget reboot/halt job outlive its own sleep so `osism apply reboot`/`halt` actually reboot or halt nodes on ansible-core 2.19+ (osism/ansible-playbooks#598)
- Fix KeyError when rgw-validator reports an S3 ClientError, and remove unused global declarations flagged by flake8 (osism/ansible-playbooks#599, osism/ansible-playbooks#601)
- Only enable strict cluster-health validation in validate-ceph-mons when `ceph_validate_strict` is true, not merely defined (osism/ansible-playbooks#602)
- Ceph: fix keyrings written to monitor hosts being unreadable by clients while a key rotation is staged, and avoid overwriting the client.admin keyring that cephadm manages during a rotation (osism/ansible-playbooks#603)
- Fix wait-for-connection failing fast instead of waiting when a host is not yet reachable (osism/ansible-playbooks#604)

## [v0.20261111.0] - 2026-11-11

### Added
- Bootstrap now checks the host clock against the manager before package operations and applies chrony to correct drift, failing with a clear message if the offset remains too large (osism/ansible-playbooks#590)

### Changed
- Ceph LVM plays refresh device facts at the start instead of relying on the cached ones (osism/ansible-playbooks#593)
- Publish workflow now runs on Python 3.12 and ansible-core 2.18.18 (osism/ansible-playbooks#595)

### Fixed
- cephadm-rgw now binds each RGW host to its own address instead of a shared anycast VIP, and fails early when RGW hosts share a radosgw_address (osism/ansible-playbooks#591)
- Ceph LVM plays now fail early with a clear message instead of silently skipping OSD/DB/WAL devices whose key matches no disk or that would get no VG (osism/ansible-playbooks#592)
- Kolla connectivity validation now checks each network by its kolla network name instead of a derived CIDR, fixing checks that silently passed on routed fabrics (osism/ansible-playbooks#594)

## [v0.20261023.0] - 2026-10-23

### Fixed
- Register the osd.default service as unmanaged before adding OSDs to work around a cephadm bug that could leave a cluster's first OSD unencrypted when dmcrypt is enabled (osism/ansible-playbooks#585)

## [v0.20261019.0] - 2026-10-19

### Removed
- Remove the nexus playbook since Nexus is being removed from OSISM (osism/ansible-playbooks#583)

## [v0.20261010.0] - 2026-10-10

### Changed
- Clarify cephadm-config comment to reference cfg-cookiecutter and the Ceph configuration guide as the source of the RGW per-daemon section name (osism/ansible-playbooks#581)

## [v0.20261005.0] - 2026-10-05

### Added
- Cephadm bootstrap play that installs cephadm from the Ceph image and bootstraps the cluster on the monitor hosts (osism/ansible-playbooks#576)
- Cephadm play that registers the Ceph hosts with the orchestrator and pins the container image and networks (osism/ansible-playbooks#576)
- Cephadm play that moves the Ceph configuration overrides into the monitor config store (osism/ansible-playbooks#576)
- Enabling of the configured mgr modules in the cephadm configuration play (osism/ansible-playbooks#576)
- Cephadm play that deploys the MON, MGR and crash services and waits for their daemons to run (osism/ansible-playbooks#576)
- Ceph LVM preparation plays `configure-lvm-volumes` and `create-lvm-devices` in osism-ansible, so cephadm deployments can prepare OSD devices (osism/ansible-playbooks#576)
- Cephadm play that creates OSD daemons from the prepared LVM volumes and skips volumes that already have an OSD (osism/ansible-playbooks#576)
- Cephadm play that creates the OpenStack pools and keys and writes the keyrings to the monitor hosts (osism/ansible-playbooks#576)
- Cephadm dashboard play that configures the dashboard on plain HTTP with standby handling (osism/ansible-playbooks#576)
- Deploy the RGW service with cephadm and create its pools when RGW is enabled (osism/ansible-playbooks#576)
- Deploy the CephFS filesystem and its MDS service with cephadm and create its pools when CephFS is enabled (osism/ansible-playbooks#576)

### Changed
- Write the public and cluster networks to the cephadm config store instead of inferring them during bootstrap (osism/ansible-playbooks#576)
- Cephadm OSD play now names the `configure-lvm-volumes` and `create-lvm-devices` plays when LVM volumes are missing (osism/ansible-playbooks#576)

### Fixed
- Fix cephadm bootstrap aborting when the monitor address is host-scoped and has no matching network route (osism/ansible-playbooks#576)
- Ceph RGW validation testing S3 at the address the gateway listens on instead of the inventory hostname (osism/ansible-playbooks#578)
- Ceph mons, mgrs, osds and rgws validations failing the play when a validation fails so `osism validate` reports the failure (osism/ansible-playbooks#578)

## [v0.20261001.0] - 2026-10-01

### Changed
- Run the hostname split check during bootstrap, after hostname, hosts and resolvconf roles, to catch kernel/libvirt/Cyrus SASL/ovn-controller hostname mismatches (osism/ansible-playbooks#575)

## [v0.20260924.0] - 2026-09-24

### Added
- Wazuh-proxy playbook to deploy the wazuh-proxy role (osism/ansible-playbooks#568)
- Port, haproxy-backend-port and endpoint tests in the ceph-rgws validator (osism/ansible-playbooks#569)
- Add manager-modules-serving test to the ceph-mgrs validator that probes the endpoints advertised by `ceph mgr services` (osism/ansible-playbooks#572)

### Changed
- Use keystone EC2 credentials for the S3 test in the ceph-rgws validator and run it in the osism-ansible container (osism/ansible-playbooks#569)
- Remove the container-name, user-list, bucket-list, user-create and user-delete tests from the ceph-rgws validator (osism/ansible-playbooks#569)
- Reach Ceph via the cephclient container in the mon, mgr and osd validators (osism/ansible-playbooks@3117c2e)

### Fixed
- Create the octavia overlay directory before copying the certificates (osism/ansible-playbooks#567)
- Make the ceph-rgws validator work by dropping the virtualenv, removing the S3 test bucket and object after the run, and hiding the EC2 credentials in the output (osism/ansible-playbooks#569)
- Skip the encryption and CRUSH location tests in the osd validator on hosts without OSDs (osism/ansible-playbooks#570)
- Match cephadm container names in the mon and mgr validators (osism/ansible-playbooks@051ba3f)
- Match cephadm OSD container names in the OSD validator so healthy cephadm clusters no longer fail the OSD count and CRUSH placement tests (osism/ansible-playbooks#571)

## [v0.20260721.0] - 2026-07-21

### Fixed
- Fix project-board automation for fork PRs by using `pull_request_target` and passing only the required secret (osism/ansible-playbooks#564)

### Removed
- Remove the thanos_sidecar deploy playbook as the role is being retired (osism/ansible-playbooks#565)

## [v0.20260615.0] - 2026-06-15

### Added
- Automatically add all opened issues and pull requests to the project board (osism/ansible-playbooks#562)

### Fixed
- Fix crash in ceph OSD validator when a host has zero ceph-osd containers (osism/ansible-playbooks#563)
- Gather live facts in ceph OSD validator instead of using stale cached container data (osism/ansible-playbooks#563)
- Correctly aggregate ceph OSD validator test results and failures across all hosts (osism/ansible-playbooks#563)

## [v0.20260320.0] - 2026-03-20

### Fixed
- Fix queue purging in cleanup-queues by removing the interactive flag and outdated `versioned_` prefix from queue names (osism/ansible-playbooks#561)

## [v0.20260129.0] - 2026-01-29

### Added
- New playbook for updating Nova cell mappings via `nova-manage cell_v2 update_cell`, with automatic discovery of non-cell0 cells (osism/ansible-playbooks#560)
- CHANGELOG.md file to track project changes (osism/ansible-playbooks#559)

## [v0.20251022.0] - 2025-10-22

### Added
- Kepler monitoring playbook for applying the kepler role

### Changed
- Moved stepca playbook from infrastructure to kolla environment

## [v0.20251013.0] - 2025-10-13

### Added
- New playbook for OpenTelemetry Collector service (`opentelemetry-collector`)
- New playbook for Step CA service (`stepca`)

## [v0.20251006.0] - 2025-10-06

### Added
- New playbook for Substation TUI (`substation`)

## [v0.20250927.0] - 2025-09-27

### Changed
- Improved Ceph keys handling in copy-ceph-keys playbook with directory existence checks before writing keys
- Replaced ignore_errors with proper file existence checks when fetching Ceph keys for cleaner error handling

## [v0.20250902.0] - 2025-09-02

### Changed
- Zuul CI configuration: removed gate pipeline, added cosign secrets for container image signing
- Bootstrap play now allows disabling smartd service via `enable_smartd` variable (defaults to true)

## [v0.20250710.0] - 2025-07-10

### Added
- New playbook for gNMIc (gRPC Network Management Interface client) (`gnmic`)

## [v0.20250619.0] - 2025-06-19

### Added
- New playbook for Docker version validation (`validate-docker-version.yml`)

## [v0.20250602.0] - 2025-06-02

### Changed
- Manager service restart now handled by the manager role's built-in handlers instead of a separate playbook task

### Added
- New playbook for Wazuh agent service (`wazuh-agent`)

### Changed
- Registry for tenks play from quay.io to registry.osism.tech
- Tenks play now displays a message indicating that the 'Run tenks' task takes some time to complete
- Zuul CI secrets refreshed

## [v0.20250428.0] - 2025-04-28

### Removed
- Kubernetes-monitoring playbook (moved to osism/osism-kubernetes)

## [v0.20250407.0] - 2025-04-07

### Added
- New playbook running stress validations (`validate-stress`)

### Removed
- Rook playbooks (moved to osism/osism-kubernetes)
- K3s playbooks (moved to osism/osism-kubernetes)
- Kubernetes playbooks including kubeconfig and kubernetes-label-nodes (moved to osism/osism-kubernetes)
- Clusterapi playbook (moved to osism/osism-kubernetes)
- Cloudnative_pg play (moved to osism/osism-kubernetes)
- Kubectl playbook (moved to osism/osism-kubernetes)
- K9s playbook (moved to osism/osism-kubernetes)

## [v0.20250314.0] - 2025-03-14

### Added
- Share directory creation task in copy-ceph-keys play to ensure directory exists before copying keys

### Changed
- File permissions for ceph keys in copy-ceph-keys play from 0644 to 0640 for improved security

## [v0.20250219.0] - 2025-02-19

### Added
- New playbook for deploying containerlab wrapper script and clab symlink (`containerlab`)
- New playbook for Dnsmasq (`dnsmasq`)
- New playbook for Httpd (`httpd`)
- New playbook for testing baremetal deployments in virtualized environments (`tenks`)

### Changed
- Copy-ceph-keys play now fetches Ceph keys directly from the first monitor node instead of using the ceph-ansible container, simplifying the key retrieval process

### Removed
- Old keycloak plays (keycloak.yml and keycloak-oidc-client-config.yml)
- Virtualbmc play

## [v0.20241219.0] - 2024-12-19

### Added
- Play to run specific DebOps roles (`debops`)
