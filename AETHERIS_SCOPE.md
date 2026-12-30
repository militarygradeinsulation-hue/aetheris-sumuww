# Aetheris SUMUWW development scope

This repository is an independent research fork of [jack-cal/SUMUWW](https://github.com/jack-cal/SUMUWW). It does not represent the original SUMUWW project or its live SMW network. Upstream authorship and history are retained.

## Reuse inventory

The following paths have identifiable MIT licensing statements in the upstream project. Apply each license only to the material within its verified scope; retain all copyright and license notices, and independently check bundled dependencies and other assets.

| Component | Evidence |
| --- | --- |
| PC node source | `PC/Source/LICENSE` |
| Wallet source | `Wallet/Source/LICENSE` |
| P2P source | `P2P/Source/LICENSE` |
| Whitepaper | `Documentation/Whitepaper/LICENSE` |
| Exchange package | MIT declaration in `Exchange/pyproject.toml` |

No repository-wide license is assumed. Android, explorer, standalone packaged wallets, graphics, branding, and other assets with unresolved licensing must be reviewed individually before modification, packaging, or redistribution. Replace unlicensed or uncertain assets with original or appropriately licensed alternatives. Do not use upstream trademarks to imply affiliation.

## Independent network boundary

- Development takes place in this fork only.
- Do not transmit transactions, connect experimental nodes, or make administrative changes to the live SMW network.
- Do not import or claim upstream wallet funds, private keys, user balances, exchange accounts, or infrastructure.
- Before running code, review network configuration, dependencies, and startup scripts.
- Any experimental chain must use isolated local networking, a distinct chain identity and genesis configuration, and newly generated test-only wallets.
- No production launch, token sale, financial promise, or exchange listing is authorized by this document.

## Development sequence

1. Complete the per-component license and third-party asset inventory.
2. Map protocol, consensus, wallet, networking, and storage interfaces.
3. Review dependency and startup behavior without running unknown executables.
4. Design and test independent network identity and local-only configuration.
5. Run reviewed unit and integration tests in an isolated environment.
6. Document results, unresolved risks, and requirements for any future deployment.

A public GitHub fork is a copy of the repository, not a transfer of upstream ownership or financial assets.
