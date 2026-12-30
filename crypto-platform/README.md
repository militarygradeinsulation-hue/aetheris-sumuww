# Chain Observatory

Independent crypto-project intelligence platform (working name). This is a new
application in the research fork, not an official SUMUWW release and not part of
any other product ecosystem. No coin sale, custody, exchange, or transferable
financial asset is launched by this application.

## Run locally

Python 3.12+, no pip packages required for the web platform.

```sh
cd crypto-platform
python server.py
```

Open http://127.0.0.1:8080. A persistent SQLite database is created under
`data/`. Do not publish that directory or workspace credentials. The UI
includes public project scans, report passports, private workspaces, persistent
watchlists and in-app change alerts, project directory submissions, unsigned
transaction preview, a read-only native explorer adapter and developer API.

### Configuration

Set environment variables in the process manager before starting:

| Variable | Default / description |
|---|---|
| HOST | 127.0.0.1 (local only) |
| PORT | 8080 |
| DB_PATH | data/observatory.sqlite |
| MONITOR_SECONDS | 300; 0 disables background polling; otherwise at least 120 |
| RPC_ETHEREUM | https://ethereum-rpc.publicnode.com |
| RPC_BASE | https://mainnet.base.org |
| RPC_BNB | https://bsc-dataseed.bnbchain.org |
| RPC_SOLANA | https://api.mainnet.solana.com |
| GOPLUS_TOKEN | Optional configured provider access token |
| ADMIN_TOKEN | Optional private strong random token for listing moderation |
| NATIVE_RPC_URL | Optional local isolated node endpoint, e.g. http://127.0.0.1:18443/rpc |
| NATIVE_RPC_TOKEN | Optional private node bearer token |

Public providers are shared, best-effort and rate-limited. Configure dedicated
HTTPS endpoints if needed. Do not ever place credentials in frontend code.

Sources: [Ethereum PublicNode](https://ethereum.publicnode.com/),
[Base documentation](https://docs.base.org/get-started/connect-to-base),
[BNB Chain documentation](https://docs.bnbchain.org/bnb-smart-chain/developers/wallet-configuration/),
[Solana RPC](https://solana.com/developers/docs/references/clusters),
[ERC-1967](https://eips.ethereum.org/EIPS/eip-1967),
[DEX Screener](https://docs.dexscreener.com/api/reference),
[GoPlus security API](https://docs.gopluslabs.io/reference/tokensecurityusingget_1).
Review provider usage terms and quotas before hosting a commercial service.

## Evidence model

Ethereum, Base and BNB Smart Chain: check chain ID, block height/hash, runtime
code fingerprint and conventional ABI calls for owner, supply, decimals, pause
and ERC-1967 implementation/admin slots. Recheck the block hash after reads.
Solana: check genesis identity, finalized account slot, parsed token mint,
mint/freeze authority, supply and decimals when available.

A report is a saved timestamped observation with a SHA-256 digest of canonical
JSON (sorted keys, compact separators, UTF-8). It is not a verified source-code
audit, an on-chain attestation or proof of project legitimacy. The direct
findings show observed, attention and unknown; **zero attention flags is not a
safety result**. Public report links are unlisted but shareable.

DEX Screener enrichment shows up to ten indexed pairs ranked by provider-reported
liquidity; no pairs does not prove no liquidity. GoPlus enrichment for EVM
addresses provides heuristic flags and reported top holder addresses, where
available. Indexed information is labeled separately and can be unavailable.
Neither provider's flags establish legal ownership, beneficial ownership, safety,
a token's value or suitability as an investment.

Watch alerts cover changes to observed direct fields and available GoPlus risk
flags, including visibility changes. They do not provide guaranteed real-time
coverage, market-price alerts, or email/SMS delivery. Reports and alerts are
stored in SQLite. Monitoring is bounded and runs while the server is running.

## API

Requests with JSON bodies use Content-Type: application/json.
Public endpoints are rate-limited. Workspace tokens are generated with 256 bits
of randomness, returned once, and stored hashed on the server. The browser
keeps its token locally; users should securely save it for restore. No email
or wallet login is required. Production authentication and recovery need review.

| Method | Path | Input / authorization |
|---|---|---|
| GET | /api/config | Supported chains, monitor interval |
| POST | /api/scan | chain, address |
| GET | /api/reports/{id} | Shareable public report |
| POST | /api/preview | chain, sender, recipient, amount (positive integer in base units), optional token |
| POST | /api/workspaces | Empty JSON; returns a workspace token |
| GET | /api/workspace | Bearer workspace token |
| POST | /api/watch | chain, address; workspace token |
| POST | /api/watch/{id}/refresh | workspace token; at least 2 min between checks |
| DELETE | /api/watch/{id} | workspace token |
| GET | /api/projects | Published directory listings |
| POST | /api/projects | name, chain, address, kind, website, proof, description, authorized=true; workspace token |
| GET | /api/admin/listings | Admin token, only if configured |
| POST | /api/admin/listings/{id} | status: published or rejected; admin token |
| GET | /api/native?action=status | Configured local network health |
| GET | /api/native?action=block&q=0 | Block height or hash |
| GET | /api/native?action=tx&q=... | Transaction hash |

The listing workflow is moderated. Applicants must supply publicly accessible
authorization evidence and confirm they have authority to list. A moderator must
independently evaluate ownership/licensing and contact information. Publication
is not proof of rights. Listings neither execute transfers nor hold funds.
Review links independently and reject suspicious submissions. Disable admin
endpoints by leaving ADMIN_TOKEN unset.

Transaction preview is an unsigned native EVM or ERC-20 transfer simulation.
Use integer smallest units; for native ETH, 1 ETH = 10^18 wei. The platform
does not connect wallets, request keys, approve tokens or broadcast transactions.
A completed eth_call does not guarantee a transfer will succeed later.

## Independent native lab

The new profile **observatory-lab** is a separate local development network.
Profile ID: observatory-isolated-lab-v1; address prefix: obslab; wire magic:
b74e4c01. Genesis SHA-256d display hash:
493b5706109845b43dfb76db44152a436898c511c8d7be178acceeea7d3334be.
Genesis has zero allocation. Easy regtest proof of work and existing test
subsidy schedule; final monetary economics are not defined.

The former lab profile is retained only for historical compatibility and is not
used by this app. No state, wallet credentials or funds are imported. Node
network guard rejects external connectivity for both isolated profiles. The app
refuses native peers whose profile or genesis does not match the new lab.

Before starting the native node, audit/install its dependencies in an isolated
environment, test wallet/consensus/relay, then use fresh paths and explicit
observatory-lab selection. The explorer is read-only and will report no node
configured until the local node endpoint and token are provided. Do not start
the original SUMUWW GUI, public node, bootstrap scripts or other main networks
as part of this experiment. No public native network is authorized.

## Validation

```sh
cd crypto-platform
python -m unittest discover -s tests -v
node --check static/app.js
python live_smoke.py
```

The first two use synthetic fixtures and check code/HTTP mechanics.
The live smoke test makes read-only calls to the configured external networks
and reports actual provider availability. It does not sign or broadcast.

From PC/Source, run the dependency-free profile tests:

```sh
python -m unittest discover -s tests -p 'test_observatory_lab.py' -v
python -m unittest discover -s tests -p 'test_profiles.py' -v
python -m unittest discover -s tests -p 'test_aetheris_lab.py' -v
```

## Deployment gates

This version is a runnable local/pilot implementation, not yet a production
financial system. A Dockerfile is included for reproducible packaging; build/run
it on an authorized host, not a managed wallet or financial account.

```sh
docker build -t chain-observatory .
docker run --rm -p 127.0.0.1:8080:8080 -v observatory-data:/app/data chain-observatory
```

For a public beta: choose hosting/domain, configure TLS reverse proxy with
request limits, restrict administrative access, configure persistent volume and
backups, test browser/device flows, configure provider quotas, add abuse controls,
review privacy/terms and retention, and conduct an independent security review.
The standard-library HTTP server is designed for local development/pilot use;
do not expose it directly to the public internet as-is. Local native wallet, mining and relay integration have passed pinned-dependency tests; public-network security and readiness remain unverified.
Do not issue, sell, trade, custodian-hold or list a native coin until network
security, economic design and applicable legal requirements are independently
reviewed. No public launch is represented by this source commit.

## Hosted beta (independent from Lovable)

The hosted Worker under `hosted/` uses the shared frontend and a separate D1
database. It supports the same read-only chain scans, saved report links,
workspace tokens, manual watch checks and change alerts, moderated directory
submissions and unsigned EVM preview. A hosted native node is deliberately
not exposed. Unlike the local Python server, the hosted beta does **not** poll
watchlists automatically: users select Check now. The configured admin token
enables moderation API; without it, submissions remain pending. A deployment
administrator may configure `ADMIN_TOKEN` (64 random hexadecimal characters),
`GOPLUS_TOKEN` and HTTPS RPC overrides as private environment variables.
No secrets belong in the repository or browser code.

The hosted beta maintains global and per-IP quotas and bounds request/provider
response sizes. These are pilot controls, not a complete security audit.
Reports are unlisted public observations; workspace records are private to
the bearer. Users must retain their workspace token securely. Do not enter
personal information, private keys or seed phrases.

Build/test the hosted Worker with Python 3.12 and Node 24:

```sh
python hosted/build.py /tmp/observatory-worker.mjs
node --check /tmp/observatory-worker.mjs
node hosted/test.mjs /tmp/observatory-worker.mjs
```

The hosted integration uses a fresh local SQLite adapter and synthetic provider
responses; it verifies four chain paths, cached and shared reports, workspace
separation, change alerts, moderated publication, unsigned simulation and
chain-reorganization rejection. The separately installed pinned native
dependencies were also tested: 104 tests passed, including the independent
lab's encrypted wallet creation and reload, test mining, signed transfer,
two-node loopback relay, local RPC dispatch, restart and network segregation.
Run the new native integration from PC/Source with the pinned requirements:

```sh
python -m unittest discover -s tests -p 'test_observatory_integration.py' -v
```

These tests do not prove consensus or public-network production readiness.
