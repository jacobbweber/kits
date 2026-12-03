# Governed Wiki Taxonomy & Canonical Ontology Authority

> Canonical registry of approved domains, tags, and cross-domain `ontology` bridge concepts.

## Approved Domains
- `homelab` — Servers, hypervisors, GPU nodes, networking, storage, and lab services
- `automation` — Ansible, Terraform, scripts, CI/CD, and configuration management
- `software-dev` — Architecture, Python/TypeScript patterns, AI engineering, and APIs
- `equipment-ops` — Home, yard, lawn-care equipment manuals, parts, and seasonal maintenance
- `health-performance` — Nutrition, weight-loss science, fitness metrics, and habits
- `cooking` — Culinary recipes, techniques, pantry staples, and meal planning
- `household` — Home maintenance, personal finance, family logistics, and projects
- `work-ops` — Sanitized work procedures, architecture notes, and external document proxies
- `general` — Cross-cutting reference notes and miscellaneous facts

## Approved Tags
- `vmware`, `esxi`, `vsphere`, `cisco-ucs`, `proxmox`, `docker`, `gpu`, `nvidia`, `gpu-node`, `networking`, `vlan`, `ipam`, `firewall`, `storage`, `ups`
- `ansible`, `playbook`, `linux`, `windows`, `winrm`, `ssh`, `systemd`, `backup`
- `lawn-care`, `mower`, `small-engine`, `oil-change`, `seasonal-service`, `parts-manual`
- `nutrition`, `weight-loss`, `metabolism`, `training`, `recovery`, `recipe`, `meal-prep`, `cooking`
- `adr`, `runbook`, `comparison`, `moc`, `worklog`, `pdf-proxy`, `asset-proxy`, `attachment`

## Canonical Ontology Concepts (Indirect Cross-Domain Bridges)
- `datacenter-compute` — Blade chassis, hypervisors, GPU servers, and cluster compute nodes (`vmware` <-> `cisco-ucs` <-> `gpu-node`)
- `virtualization-fabric` — Hypervisors, VM lifecycle, vSwitches, and container runtimes
- `network-fabric` — Switching, VLANs, IPAM, routing, DNS, and firewall segmentation
- `infrastructure-hardware` — Physical servers, blades, power/UPS, storage media, and thermals
- `infrastructure-security` — Credentials, segmentation, hardening, and least-privilege access
- `configuration-automation` — Declarative provisioning, Ansible roles, and idempotent automation
- `preventive-maintenance` — Scheduled servicing, wear-part replacement, and health checks across equipment (`equipment-ops` <-> `homelab`)
- `equipment-lifecycle` — Manuals, specifications, serial/part tracking, and replacement schedules
- `operational-runbook` — Step-by-step execution, verification, and rollback procedures
- `architecture-governance` — System boundaries, ADRs, contracts, and design tradeoffs
- `decision-rationale` — Evaluated alternatives and selection criteria
- `comparative-analysis` — Multi-option benchmarks and tradeoff matrices
- `system-topology` — Domain maps, subsystem indexes, and architectural topology hubs
- `knowledge-synthesis` — Atomic concepts, MOCs, and higher-order mental models
- `telemetry-observability` — Metrics, logs, diagnostics, and performance baselines
- `metabolic-health` — Caloric balance, body composition, nutrition, and physiology
- `culinary-technique` — Cooking methods, flavor pairing, sauces, and recipe execution
- `asset-provenance` — Searchable Markdown proxies for binary PDFs, diagrams, and external artifacts
- `operational-history` — Chronological engineering, lab, and maintenance logs
- `reference-knowledge` — Durable factual lookup sheets and specifications

## Ontology Synonym Aliases (alias -> canonical)
- `server-compute` -> `datacenter-compute`
- `compute-nodes` -> `datacenter-compute`
- `cluster-compute` -> `datacenter-compute`
- `hypervisor-fabric` -> `virtualization-fabric`
- `esxi-virtualization` -> `virtualization-fabric`
- `small-engine-maintenance` -> `preventive-maintenance`
- `routine-maintenance` -> `preventive-maintenance`
- `equipment-maintenance` -> `preventive-maintenance`
- `configuration-management` -> `configuration-automation`
- `automation-orchestration` -> `configuration-automation`
- `ansible-automation` -> `configuration-automation`
- `fat-loss` -> `metabolic-health`
- `nutrition-science` -> `metabolic-health`
- `culinary-recipe` -> `culinary-technique`
- `pdf-proxy` -> `asset-provenance`
