# TxFlow Bridge — resolved graph

Full upstream/downstream contract graph, live on-chain state, and unresolved gaps for TxFlow's Arbitrum `Bridge2` contract, prepared for audit handoff. See [`REPORT.html`](./REPORT.html) for the designed version of this document, or [the published artifact](https://claude.ai/code/artifact/af7da76c-a26b-4108-b154-37f76c1dec54).

| | |
|---|---|
| **Target** | `0xcDE3F99bCB4c91e19124e41730489EAeFEc24565` |
| **Chain** | Arbitrum One (chainid 42161) |
| **Custodies** | 14,777,369.29 USDC |
| **Validators** | 4 hot + 4 cold, all EOAs |
| **Deployed** | 2026-03-09T18:14:35Z |

> **Chain check.** The discovery brief's explorer link pointed at Ethereum mainnet — that's wrong. `eth_getCode` on chain 1 returns `0x` for this address; nothing is deployed there. The real, verified contract lives on **Arbitrum One** (chainid 42161), confirmed by matching bytecode and by DeFiLlama listing TxFlow as live on Arbitrum + TxFlow L1. Everything below was read from Arbitrum.

---

## 1. Target identity

What's actually deployed at the given address, and whether it's a proxy hiding real logic somewhere else.

| | |
|---|---|
| Contract | Bridge2 |
| Address | `0xcDE3F99bCB4c91e19124e41730489EAeFEc24565` |
| Chain | Arbitrum One |
| Deployed | 2026-03-09T18:14:35Z (block 440,058,526, tx [`0x2ebb1ced884e98e40b3477c35f7f9096381a7f4d4f09475c7f4eb286a8f1978d`](https://arbiscan.io/tx/0x2ebb1ced884e98e40b3477c35f7f9096381a7f4d4f09475c7f4eb286a8f1978d)) |
| Compiler | v0.8.28+commit.7893614a |
| Optimizer | 200 runs |
| EVM target | cancun |
| Proxy? | **No.** Etherscan auto-flag = not a proxy. Confirmed by source review: no fallback(), no delegatecall, concrete state variables, immutable-style domainSeparator set directly in constructor. |

Deployer `0x24E2A6af03F80F8600d60c0b7DE061dF47898A4a` — nonce 1 (its only-ever transaction is this deployment), 0.0079 ETH. Retains **zero** ongoing privilege: the contract has no owner/admin pattern at all — every privileged action is gated purely by validator signature quorum.

Source obtained in full: `Bridge2.sol` (842 lines), `Signature.sol` (50 lines), `BatchDeposit.sol` (28 lines, test-only), `USDCTestToken.sol` (248 lines, test-only), plus stock OpenZeppelin 5.4.0 and the Arbitrum `ArbSys` precompile interface. Full tree in [`contracts/txflow/`](../contracts/txflow/).

## 2. Known-good-original comparison

TxFlow is architecturally a Hyperliquid-style perp L1, and its bridge is a direct fork of Hyperliquid's own public, battle-tested `Bridge2.sol` (`github.com/hyperliquid-dex/contracts`) — so the question that matters is whether anything was quietly changed underneath the rebrand. Diffed byte-for-byte against the live GitHub source (see [`mapping/diffs/`](./diffs/)).

**`Bridge2.sol` diff:**
- Comment: "Hyperliquid L1" → "Txflow L1" (cosmetic)
- Imports: @openzeppelin/contracts/security/{Pausable,ReentrancyGuard}.sol → utils/{...}.sol, and draft-ERC20Permit.sol → ERC20Permit.sol (OZ 5.4.0 path rename vs Hyperliquid's older OZ version — no behavior change)
- getCurBlockNumber(): added `|| block.chainid == 31337` alongside existing `1337` local-dev check (Hardhat vs Foundry default chain id — both are no-ops on Arbitrum mainnet, real path always calls ArbSys)

**`Signature.sol` diff** (the most security-critical file — signature recovery and the EIP-712 domain):
- EIP-712 domain name "Exchange" → "TxFlow"
- EIP-712 domain version "1" → "869" (presumed TxFlow L1 chain id — not independently confirmed)

> ✅ **Zero changes to quorum math, signature verification, access control, or fund-movement logic. The domain-separator rebrand is the *correct*, necessary change (prevents cross-protocol signature replay against Hyperliquid's own live bridge). BatchDeposit.sol has no counterpart in the Hyperliquid repo (404) — confirmed TxFlow-only test scaffolding.**

## 3. Upstream authority — what can move the funds

Bridge2 has no owner or admin role. Every privileged action is gated by off-chain EOA signature quorum. Contract stores only keccak256 checkpoints (hotValidatorSetHash / coldValidatorSetHash), not raw address lists. Decoded constructor calldata for the epoch-0 set, then recomputed makeValidatorSetHash(addrs, powers, epoch=1) locally — it matches the live on-chain hotValidatorSetHash/coldValidatorSetHash exactly, cryptographically proving membership is UNCHANGED since deployment; only the epoch counter advanced.

### Hot validator set — epoch 1

3 × signed power > 2 × total power ⇒ need > 2666.67 of 4000 ⇒ 3 of 4 equal-weight keys. Confirmed unchanged since deployment (epoch 0 → 1 rollover tx [`0x2f804ef8a78397de9d07f9e990bd7d031359066d6fc77d80fbcec401578938ec`](https://arbiscan.io/tx/0x2f804ef8a78397de9d07f9e990bd7d031359066d6fc77d80fbcec401578938ec) on 2026-03-24T03:15:09Z re-signed the identical member set).

| Address (EOA) | Power | Nonce (txs sent) | ETH balance |
|---|---:|---:|---:|
| `0x31f7babd4e0649983aA2c5D4229fd4B0A53C8134` | 1000 | 7,729 | 0.0912 |
| `0xF4E71B19749df62b1696FA017D07806BA7e426e7` | 1000 | 7,862 | 0.0923 |
| `0xE715d160cB48afaacC29716c39FE8e3925388Aa0` | 1000 | 6,455 | 0.0976 |
| `0xB4ff72F641E32CDccE4eD47BF729108fc6F102a0` | 1000 | 8,035 | 0.0948 |

Grants:
- requestWithdrawal — move usdcToken to ANY destination address (subject to dispute period before finalize)
- updateValidatorSet — replace the active validator set (subject to dispute period; new epoch must exceed current)
- modifyLocker(add) / modifyFinalizer(add) — grant locker/finalizer status to a new address

Actively used: nonces 6,455–8,035, each funded with ~0.09 ETH (gas only). In the most recent 200 bridge transactions, 100% of batchedRequestWithdrawals/batchedFinalizeWithdrawals calls came directly from these 4 addresses, near-evenly split (47–50 each) — consistent with one automated relayer per validator.

### Cold validator set — epoch 1

| Address (EOA) | Power | Nonce (txs sent) | ETH balance |
|---|---:|---:|---:|
| `0xC20cA0E8D9EB1d4C68f4ea38F3cE3DBC848f0fd6` | 1000 | 0 | 0 |
| `0xaE4f28b7eE42Cb0B0bE6ebe279ef4846197c96e2` | 1000 | 0 | 0 |
| `0x5121a8245C820613f1787734D7dA0d9cc50960Cf` | 1000 | 0 | 0 |
| `0xd8048E11796d96b41b685c9420fB7d9E98946aA9` | 1000 | 0 | 0 |

Grants:
- emergencyUnlock — while paused: atomically install an entirely new hot+cold validator set AND unpause, in one transaction
- invalidateWithdrawals — permanently kill specific pending withdrawals before they finalize (the honest backstop)
- changeDisputePeriodSeconds / changeBlockDurationMillis / changeLockerThreshold — retune every timing/threshold parameter
- modifyLocker(remove) / modifyFinalizer(remove) — revoke locker/finalizer status

Pristine: nonce = 0 and ETH balance = 0 for all 4 — have never sent a single on-chain transaction. Textbook air-gapped cold-key hygiene; signatures (when produced) must be relayed by someone else's transaction.

### Lockers & finalizers

Exactly the 4 hot addresses — nothing more. Locker threshold: `1` — a single locker vote freezes the entire bridge.

- Constructor auto-registers all hot addresses as both lockers and finalizers at deployment
- Zero ModifiedLocker and zero ModifiedFinalizer events emitted in full contract history (block 0 → latest)
- Direct current-state eth_call: lockers()/finalizers() = true for all 4 hot addresses, false for all 4 cold addresses

Lockers and finalizers are currently the SAME 4 keys as the hot validator set — no operationally independent third party holds either role today. The only checks on a fraudulent hot-quorum withdrawal inside the live 200-second window are (a) one of those same 4 hot keys acting as an honest locker, or (b) the separately-keyed cold quorum calling invalidateWithdrawals in time.

getLockersVotingLock() currently returns an empty array — nobody is voting to pause right now.

### Withdrawal lifecycle

| Step | What happens |
|---|---|
| 1. Request | Hot 3-of-4 signs → pending withdrawal recorded on-chain |
| 2. Dispute window | 200s **and** ~571 L2 blocks must both pass. Any of the 4 lockers can pause; cold 3-of-4 can invalidate |
| 3. Finalize | Any of the 4 finalizers calls `finalizeWithdrawal` → USDC released |

EOA, appears 4 times in the most recent 200 bridge transactions calling batchedDepositWithPermit — a fully permissionless function gated only by the depositor's own permit signature, not validator signatures. No special privilege; observed for completeness. `0xCf7c9D9F1673154258FddE8A88200020E3e4AcF6`

## 4. Downstream dependencies — what the target trusts

Full source review confirms Bridge2's only external call surface is {usdcToken.permit/transferFrom/safeTransfer} and {ArbSys.arbBlockNumber}. No router, oracle, treasury, or minter contract is referenced anywhere in the logic.

### USDC — the only asset the bridge moves

`0xaf88d065e77c8cC2239327C5EDb3A432268e5831`

✅ **Verified genuine.** Confirmed as Circle-issued native USDC on Arbitrum One via Circle's own public announcement (address matches Circle's official tweet) and Arbiscan's "Circle: USDC Token" label.

Set once in Bridge2's constructor as usdcToken; no setter function exists anywhere in the ABI — cannot be changed post-deployment short of a full redeploy.

**Resolved through its proxy:** FiatTokenProxy (Circle's own legacy pre-EIP1967 admin-upgradeable proxy) → implementation `0x86E721b43d4ECFa71119Dd38c0f938A75Fdb57B3` (**FiatTokenV2_2**, compiler v0.6.12+commit.27d51765). Full source in [`contracts/reference/usdc/`](../contracts/reference/usdc/).

EIP-1967 admin slot is empty (0x0). Admin lives in legacy slot 0 instead, confirming Circle's own older AdminUpgradeabilityProxy convention rather than EIP-1967. Proxy admin: `0xc7a599037fDa4Ff8029df9a042Af6053d061ebc9`. Can swap USDC's entire implementation logic. Circle's own well-known, industry-standard governance shared by virtually every USDC integration on Arbitrum — not TxFlow-specific, noted for completeness rather than re-audited.

FiatTokenV2_2 carries Circle's standard owner / masterMinter / pauser / blacklister roles, which have power over the bridge's held balance (e.g. Circle could blacklist the bridge address or pause USDC network-wide). Out of TxFlow's control, standard/expected, not decomposed further here.

Bridge balance at snapshot time: **14,777,369.29 USDC** (14777369288863 raw units). Brief states TVL $14,758,741. On-chain balanceOf(bridge) = $14,777,369.29 — within normal snapshot-timing variance, not a discrepancy.

### ArbSys precompile

`0x0000000000000000000000000000000000000064`

Arbitrum Nitro system precompile, called only for arbBlockNumber() to measure the dispute period in L2 blocks. Fixed protocol infrastructure, not a private-key-controlled or upgradeable contract — no Solidity source to audit in the conventional sense; behavior is defined by the Nitro node software itself.

## 5. Live state

Read directly from the contract this session — what's currently true, not just what the code allows.

| Field | Value |
|---|---|
| `paused` | false |
| `epoch` | 1 |
| `totalValidatorPower` | 4,000 |
| `nValidators` | 4 |
| `disputePeriodSeconds` | 200 (≈ 3.3 minutes) |
| `blockDurationMillis` | 350 |
| `lockerThreshold` | 1 |
| `pendingValidatorSetUpdate` | none in-flight |
| ETH balance of bridge | 0 |

Zero ChangedDisputePeriodSeconds / ChangedBlockDurationMillis / ChangedLockerThreshold events ever — every config value is still exactly what it was set to at deployment. 0 = no update currently mid-flight; last one fully finalized 2026-03-24.

## 6. Surroundings check

Swept the bridge's complete token-transfer history — 10,000 rows across 10 pages, confirmed complete. 9 distinct ERC-20 contracts have ever moved tokens against this address; 9,971 of 10,000 transfers are genuine USDC.

**8 lookalike / spam contracts found in the bridge's history — none genuine:**

| Contract | Self-reported symbol / name | Transfers to bridge | What it's mimicking |
|---|---|---:|---|
| `0x7C1803b7FF650e602DB598285391750C674A5783` | ỤSDC / ỤSDC | 5 | dotted-U homoglyph of USDC (U+1EE4) |
| `0xC09978783365361538c50c1036f3958509886418` | UṢDC / USḌ Coin | 9 | dotted-S / dotted-D homoglyphs of USD Coin (U+1E62, U+1E0C) |
| `0xcB1a2aA3F7825841D77554f9CEfbB3C892a36a76` | TWBC / TW Bridge Coin | 7 | impersonates a "bridge coin" brand |
| `0xFC1c85Af1708f62EAD997D76dECB9c8A8363bcd7` | *(no symbol / no name set)* | 1 | no metadata set |
| `0x58DE8393FDf9Bfe088006Ea3C7bE06ab95fEB325` | *(no symbol / no name set)* | 1 | no metadata set |
| `0x8B8E8693519A6f4670eEE92B516d848072324A25` | *(no symbol / no name set)* | 2 | no metadata set |
| `0x6A3Aa93e1b92190BBf77CedCbcb80B5C2a22727d` | *(no symbol / no name set)* | 3 | no metadata set |
| `0xa1259f96d61665b6FD2f70A8070971893E559E5B` | *(no symbol / no name set)* | 1 | no metadata set |

Every single transfer from all 8 lookalike contracts flows INTO the bridge address, never out. Bridge2's own code has zero path to call, hold meaningfully, or be tricked by any token other than its immutable usdcToken. Classic address-poisoning/dust-spam pattern targeting a high-TVL address — not a custody threat, but a trap for anyone (human or tooling) who reads ‘token transfer’ history without checking contract identity, and for users who might later copy a lookalike address from the bridge's own history. Two of the blank-metadata contracts were funded from the same origin address (0x76B37Dec80c504B5F179Cc26B352Bafcd7Ba86BC), suggesting one automated operator sweeping many high-TVL addresses, not something aimed uniquely at TxFlow.

## 7. Bundled test code

BatchDeposit.sol — generic double-transferFrom helper, explicitly commented "Helper contract for testing batch deposits". No counterpart in Hyperliquid's repo. Not referenced anywhere in Bridge2.sol.

USDCTestToken.sol — a mintable mock USDC clone for local testing. Not referenced anywhere in Bridge2.sol.

Both appear only because Etherscan verification submits the full compiler input (every file in the same compilation unit as Bridge2.sol), not because either is part of the deployed contract's own logic.

⚠️ **Unresolved.** No on-chain evidence either was separately deployed to Arbitrum mainnet in connection with this bridge — flagged in gaps since a full bytecode-similarity sweep of Arbitrum wasn't possible with available tooling.

Bridge2.sol's header comment — "'Bridge2' is to distinguish from the legacy Bridge contract" — is inherited verbatim from Hyperliquid's own template. The deployer's nonce is 1 (its only-ever transaction is this Bridge2 deployment), so there's no on-chain evidence TxFlow itself has a predecessor "Bridge" v1 contract from this deployer.

## 8. Unresolved / gaps

Every reference this pass could not fully close out, and what each gap might be hiding — so the audit knows its own blind spots going in.

**1. TxFlow L1 side of the bridge**
The tendermint-based consensus that actually decides what validators sign is off-chain and outside smart-contract analysis. No public TxFlow L1 source repository was found. Could be hiding: any bug in how the L1 selects/signs withdrawals before they ever reach this contract.

**2. EIP-712 domain version "869"**
Presumed to be TxFlow L1's chain ID (matching the Hyperliquid template's convention) but not independently confirmed against any public TxFlow document. Could be hiding: nothing security-relevant on its own, but the assumption is unverified.

**3. No public TxFlow contracts repository**
The Hyperliquid diff is the closest available known-good baseline; TxFlow's own claimed/audited source (if any separate audit exists) was not located. Could be hiding: whether TxFlow has already been independently audited, and by whom.

**4. BatchDeposit.sol / USDCTestToken.sol stray deployment**
Confirmed as bundled compiler input, not part of Bridge2's logic — but a full bytecode-similarity sweep of all of Arbitrum wasn't possible with the available free-tier API, so a separate mainnet deployment of either can't be fully ruled out. Could be hiding: a forgotten test contract with live approvals, if one exists.

**5. Circle's USDC proxy-admin composition**
Identified the admin address (`0xc7a599037fDa4Ff8029df9a042Af6053d061ebc9`) but did not decompose who controls it (e.g. multisig signers). Treated as shared, well-documented Circle infrastructure rather than re-audited. Could be hiding: nothing TxFlow-specific, but it is a real upstream authority over the custodied asset.

**6. Internals of the 8 lookalike token contracts**
Characterized only by self-reported metadata and transfer direction — none are verified, so their bytecode wasn't reverse-engineered. Could be hiding: an exotic approval-drain mechanism, but only relevant if some unrelated party ever approved one of them.

**7. ArbSys precompile behavior**
Trusted as part of Arbitrum Nitro's protocol layer per public documentation, not independently source-audited here — it has no Solidity source in the conventional sense. Could be hiding: nothing under normal operation; flagged for completeness as a dependency outside the contract-audit surface.

**8. Real-world identity behind every key**
No KYC/entity attribution was attempted for the 8 validator EOAs, the deployer, or the deposit-relayer address — nonce/balance hygiene is reported as the best available proxy for operational reality. Could be hiding: whether the same operator controls multiple "independent" keys.

**9. Depth of historical sweep**
Validator-set membership is cryptographically certain (hash-matched), and the 10-page/10,000-row token-transfer sweep is confirmed complete (page 11 empty). A full txlist beyond the most recent 200 direct calls was not pulled, since it wasn't decision-relevant to the graph. Could be hiding: an earlier anomalous call outside that 200-tx window.

---

*Snapshot read live against Arbitrum One via the Etherscan v2 unified API. Balances and validator-set membership are point-in-time as of this session. Scope: `0xcDE3F99bCB4c91e19124e41730489EAeFEc24565` and its full resolved graph only.*
