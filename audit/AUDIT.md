# TxFlow Bridge — exploitability audit

Adversarial review of `Bridge2` (`0xcDE3F99bCB4c91e19124e41730489EAeFEc24565`, Arbitrum One), custodying
**14,780,289.11 USDC** at time of review. The question asked was narrow and economic, not stylistic: *can an
attacker with no keys, no privileges, and little capital extract protocol-scale value or seize control?*

A designed HTML version of this document is included at [`AUDIT.html`](./AUDIT.html) (open locally, or view
the [published artifact](https://claude.ai/code/artifact/0ac8209f-1220-43ec-bbdb-f39d1ea90b46)).

> ## Result: **0 qualifying findings.**
>
> No reachable state was found in which an unprivileged, low-capital attacker gains value or authority
> disproportionate to what they contribute. The contract has exactly one fund-egress path, it is gated by a
> 3-of-4 signature quorum *and* a dispute window *and* a separate finalizer role, and every gate holds under
> the adversarial models applied. What remains is **key-custody risk, not code risk** — see
> [§6](#6-not-findings-operating-posture) for why that is a real concern but not a finding under this bar.

## 0. Provenance — what was actually audited

Every layer of the "this is a clean fork" claim was re-verified from scratch rather than inherited from
[`mapping/REPORT.md`](../mapping/REPORT.md), because a doctored baseline would make a diff-based review
blind by construction.

| Check | Method | Result |
|---|---|---|
| Repo sources = deployed bytecode's sources | Byte-compare all 31 files in `verification/bridge2-etherscan-verification.json` (Etherscan standard-json-input) against the repo tree | **31/31 identical** |
| In-repo Hyperliquid baseline = real Hyperliquid | `curl` `raw.githubusercontent.com/hyperliquid-dex/contracts/master/{Bridge2,Signature}.sol` and diff | **Byte-identical** — the baseline is genuine, so the clean diff is meaningful |
| Bundled OpenZeppelin 5.4.0 = stock | Read the files that actually land in `Bridge2`'s runtime (`Pausable`, `ReentrancyGuard`, `SafeERC20`, `Context`, `IERC20`, `IERC20Permit`, `ArbSys`) | Unmodified; standard selectors |
| Live state = reported state | `eth_call` against Arbitrum One via Etherscan v2 | Confirmed (§0.1) |
| Validator set membership | Recomputed `keccak256(abi.encode(validators, powers, epoch))` locally | Matches live `hotValidatorSetHash` / `coldValidatorSetHash` exactly |
| Signature scheme model | Decoded a live `batchedRequestWithdrawals` tx, rebuilt the EIP-712 digest from source, ran `ecrecover` | **Recovered 3 real hot validators** — model confirmed on production data |

The TxFlow↔Hyperliquid delta is 4 hunks, none semantic: a comment rebrand, OZ 4.x→5.4.0 import paths, an
added `|| block.chainid == 31337` local-dev branch, and the EIP-712 domain change
(`"Exchange"/"1"` → `"TxFlow"/"869"`), which is the *correct* change — it is what prevents TxFlow validator
signatures from being replayable against Hyperliquid's own live bridge and vice versa.

### 0.1 Live state at review time

`paused=false` · `epoch=1` · `totalValidatorPower=4000` · `nValidators=4` · `disputePeriodSeconds=200` ·
`blockDurationMillis=350` · `lockerThreshold=1` · `pendingValidatorSetUpdate.updateTime=0` (nothing in flight) ·
`getLockersVotingLock()=[]` · `usdcToken=0xaf88…5831` (Circle native USDC).

Empirical confirmation of the critical path, from tx `0xbba4572e…6d2766`:

```
domainSeparator = 0x19a64929655c17c91003952f3f4446e67b7e6fb0201ae64735de525dc9a06922
  = keccak(EIP712Domain, keccak("TxFlow"), keccak("869"), 42161, address(0))       [derived from source]

message         = 0xf1fe9f82e103cb335a2637dca5b388caa3011679a0d5f8fb2132c94c2e63a168
  = hash(Agent("a", keccak(abi.encode(bridge, keccak(abi.encode(
        "requestWithdrawal", user, destination, 999000000, 1786817125397))))))

ecrecover(\x19\x01 ‖ domainSeparator ‖ message, sig[0..2]) →
  0x31f7babd…8134, 0xF4E71B19…26e7, 0xB4ff72F6…02a0     (validator indices 0, 1, 3)

quorum: 3 × 3000 = 9000 > 2 × 4000 = 8000  ✓
```

The three signatures form a strictly increasing *subsequence* of the validator set (0,1,3) — exactly what
`checkValidatorSignatures`'s single-cursor loop requires. The scheme behaves in production precisely as the
source predicts, which is what licenses the invariant reasoning below.

## 1. System model

**What backs each unit of value.** This contract keeps no internal ledger — there are no shares, no
balances, no pricing, no fees, and (verified by grep) **no division operation anywhere in `Bridge2.sol` or
`Signature.sol`**, nor any `unchecked` block or inline assembly. There is therefore no share-accounting or
rounding surface to attack. The economic identity it must uphold is purely authorization-shaped:

> Every USDC unit leaving the contract must correspond to exactly one hot-quorum-signed withdrawal message
> that (a) was never invalidated, (b) survived the dispute window in both wall-clock and L2-block terms, and
> (c) was released by a registered finalizer — and each such message may leave value at most once.

The solvency half of the identity (L1 credits ≤ bridge USDC) is maintained *off-chain* by the Tendermint L1,
which debits a user's L1 balance when it signs a withdrawal. The contract's job is to make signed intent
non-forgeable, non-replayable, and non-accelerable.

**Where value enters.**
1. **Direct ERC-20 transfer** to the bridge address. No contract code executes. Note that the declared
   `event Deposit(address indexed user, uint64 usd)` is **never emitted anywhere** in the contract — as in
   upstream Hyperliquid — so L1 deposit crediting must be driven by USDC `Transfer` logs, not by a bridge event.
2. **`batchedDepositWithPermit`** (`Bridge2.sol:829`) — fully permissionless: anyone may relay anyone's
   EIP-2612 permit. It can only move value *from the permit signer into the bridge*, never anywhere else.

**Where value leaves.** Exactly one line, `Bridge2.sol:366`:
`usdcToken.safeTransfer(withdrawal.destination, withdrawal.usd)`, reachable only from
`finalizeWithdrawal` ← `batchedFinalizeWithdrawals` (finalizer-gated, `nonReentrant`, `whenNotPaused`).

**Authority model.** No owner, no admin, no proxy, no upgrade path, no initializer — `usdcToken` and
`domainSeparator` are set once in the constructor and have no setter. All authority is off-chain EOA
signature quorum over two independent 4-key clusters sharing one `powers` array (1000 each, total 4000);
quorum is `3 × signed > 2 × total` ⇒ **3 of 4**.

| Capability | Gate | Where |
|---|---|---|
| Request withdrawal (any destination) | hot 3-of-4 | `batchedRequestWithdrawals` |
| Update validator set | hot 3-of-4 + dispute window | `updateValidatorSet` |
| **Add** locker / finalizer | hot 3-of-4 | `modifyLocker(_,true)` / `modifyFinalizer(_,true)` |
| **Remove** locker / finalizer | **cold** 3-of-4 | `modifyLocker(_,false)` / `modifyFinalizer(_,false)` |
| Invalidate pending withdrawals | **cold** 3-of-4 | `invalidateWithdrawals` |
| Retune dispute period / block duration / locker threshold | **cold** 3-of-4 | `changeX` |
| Pause the bridge | any 1 locker (`lockerThreshold=1`) | `voteEmergencyLock` |
| Unpause | **cold** 3-of-4, atomically installing a new set | `emergencyUnlock` (`whenPaused`) |
| Release funds / apply set update | any 1 finalizer | `batchedFinalizeWithdrawals`, `finalizeValidatorSetUpdate` |

Authority is transferred only by `updateValidatorSet` (hot, dispute-delayed, finalizer-applied) or
`emergencyUnlock` (cold, atomic). The asymmetry is deliberate and correct: **granting** privilege is hot,
**revoking** it is cold, so a hot-key compromise cannot strip the honest party's veto.

## 2. Invariants — the targets

A vulnerability here is a reachable state breaking one of these.

| # | Invariant |
|---|---|
| I1 | USDC leaves only via `finalizeWithdrawal`, and only for a message whose `requestedWithdrawals[message].requestedTime != 0`. |
| I2 | A withdrawal message can be requested at most once and finalized at most once (`finalizedWithdrawals` is one-way). |
| I3 | `cumulativePower` counted by `checkValidatorSignatures` never exceeds the summed power of validators whose signatures the caller actually holds. |
| I4 | A supplied `ValidatorSet` is authoritative only if it hashes to the stored checkpoint, and `totalValidatorPower` always equals the Σ of the powers inside that checkpoint. |
| I5 | Signatures are bound to this contract, this chain, and this protocol — no cross-contract, cross-chain, or cross-protocol replay. |
| I6 | Signed payload fields (`user`, `destination`, `usd`, `nonce`) cannot be altered by the relayer without invalidating the signature. |
| I7 | The dispute window cannot be shortened, skipped, or satisfied early by any caller. |
| I8 | The dispute window cannot be *reset* on an already-pending withdrawal (no starvation of honest withdrawals). |
| I9 | Locker and finalizer sets change only via signature-gated paths; nobody self-grants. |
| I10 | Once paused, only a cold quorum can unpause; a hot quorum cannot. |
| I11 | An admin-privilege escalation path (owner, initializer, upgrade, `delegatecall`, arbitrary external call) does not exist. |
| I12 | No permissionless entry point can move a third party's tokens without that party's own valid signature. |
| I13 | Validator-set epoch is strictly monotonic, so an old signed set cannot be re-installed. |

## 3. Triage — where the money is

Effort was concentrated by custody weight, not spread uniformly:

1. **`finalizeWithdrawal` / `batchedFinalizeWithdrawals`** — the only egress. 100% of TVL.
2. **`checkValidatorSignatures`** — the single gate every privileged action funnels through. Compromise it once and every other gate falls.
3. **`requestWithdrawal`** + `getDisputePeriodErrorCode` — creates the liability and times the only human-in-the-loop check.
4. **`updateValidatorSet` / `emergencyUnlock`** — authority transfer; a bad set here is equivalent to owning the bridge.
5. **`batchedDepositWithPermit`** — the only permissionless function that touches tokens, and therefore the only place an attacker with zero keys can make the contract call an external contract at all.
6. Locker/finalizer mutation and the pause state machine.
7. `Signature.sol` — 50 lines, but every line is load-bearing.

`USDCTestToken.sol` and `BatchDeposit.sol` were reviewed and deprioritized: neither is referenced by
`Bridge2`, and neither custodies anything (§5).

## 4. Findings

**None.** No candidate survived both falsification and the disproportionality gate.

To be explicit about the bar rather than hiding behind it — a finding here would have required a concrete
state, reachable by an attacker using only flash loans, atomic composition, Sybil addresses, repeated
interaction, hostile-but-standards-compliant token behavior, or boundary inputs, in which they end up ahead
by an amount not proportional to their own stake. Twenty-six candidates were generated and traced; the
material ones and their disposal are in §5. Several are *real defects* — they simply do not pay an attacker,
or they require the very keys that already own the money. Reporting them as findings would inflate the
signal, so they are listed as coverage, not elevated.

The two mechanisms most likely to hide a bug were attacked hardest and held:

**`checkValidatorSignatures` is sound (I3).** The loop keeps a single cursor `signatureIdx` into the
signature array and advances it only on a match, so counted power is `Σ powers[i]` over a set of *strictly
increasing, distinct* validator indices, each backed by a *distinct* signature-array entry. The supplied set
is hash-pinned to the checkpoint (I4), and `signatures[signatureIdx]` is provably in bounds because the
cursor breaks the moment it reaches `nSignatures`. Signature malleability (`s → n−s`, `v ^= 1`) yields a
second byte-distinct signature recovering the same address, but that buys nothing: dedup and replay
protection key off the *message*, never the signature bytes, and double-counting one validator would
additionally require that validator to occupy two indices of the set — which the live checkpoint (4 distinct
addresses, verified in §0) does not.

**The dispute window cannot be accelerated (I7).** Both conditions read only `block.timestamp`,
`ArbSys.arbBlockNumber()`, and stored values written at request time. No attacker-supplied quantity enters
either comparison. With the live parameters, the block condition needs
`Δblocks × 350 > 1000 × 200` ⇒ `Δ ≥ 572` blocks ≈ 143 s at Arbitrum's ~250 ms cadence, so the 200 s
wall-clock condition is the binding one. Both arithmetic expressions are checked `uint64` math on operands
that cannot approach overflow at live values.

## 5. Coverage — candidates considered and dismissed

Each line is a candidate that was traced to a conclusion, not a checklist item.

**Signature & quorum**
- Double-counting one validator's power via duplicate signature entries — *unreachable: cursor advances per match; live set has 4 distinct addresses.*
- Power amplification via duplicated addresses in the validator set (the source comment explicitly permits duplicates) — *would be real (3 duplicates of one key ⇒ that key alone reaches quorum), but installing such a set already requires quorum; live set verified duplicate-free.*
- Signature malleability (`s`/`v` twin) accepted by raw `ecrecover` — *no impact: dedup keys on message, not signature.*
- `ecrecover` returning `address(0)` on a malformed `v` — *explicitly rejected in `recoverSigner`.*
- Out-of-bounds `signatures[signatureIdx]` read — *cursor breaks at `nSignatures`; provably in bounds.*
- Cross-protocol replay of Hyperliquid validator signatures — *mitigated: EIP-712 domain name/version differ; digest confirmed distinct by construction.*
- Cross-contract replay — *mitigated: `address(this)` is inside `connectionId`.*
- ABI-encoding ambiguity between message types (`"requestWithdrawal"` vs `"modifyLocker"` …) — *unreachable: distinct literal tags of distinct lengths inside `abi.encode`; would need a keccak collision.*
- `totalValidatorPower` drifting from the powers inside the hashed checkpoint — *mitigated: both written atomically from the same array at finalize/construct.*
- Hot vs cold quorum threshold divergence — *cannot diverge: both sets share one `powers` array.*

**Withdrawal lifecycle**
- Relayer mutating `destination`/`usd` after signing — *unreachable: all four fields are inside the signed message (I6).*
- Replaying a signed withdrawal for a second payout — *mitigated by `requestedWithdrawals[...].requestedTime != 0` and one-way `finalizedWithdrawals`.*
- Resetting a pending withdrawal's dispute timer to starve it — *unreachable: re-request returns early before any state write (I8).*
- Finalizing before the window elapses — *unreachable: see §4.*
- `uint64` overflow in `time + disputePeriodSeconds` or `Δblocks × blockDurationMillis` — *not attacker-influenced; unreachable at live values.*
- Underflow of `curBlockNumber - blockNumber` — *requires `arbBlockNumber()` to decrease.*
- Requested withdrawals never expire; a finalizer may release an ancient request at any time — *real design property, but finalizer-gated, so not unprivileged.*
- One blacklisted/failing destination reverting an entire `batchedFinalizeWithdrawals` batch — *self-healing: the finalizer re-batches without that message; no attacker gain.*

**Authority & pause**
- Self-granting locker/finalizer status — *unreachable: both mutators are signature-gated (I9).*
- Hot quorum removing an honest locker to clear the way for a fraudulent withdrawal — *mitigated: removal requires **cold** quorum (I10).*
- Hot quorum unpausing a locked bridge — *mitigated: `emergencyUnlock` is cold-only and `whenPaused`.*
- Unbounded replay of a signed `updateValidatorSet` message to reset the update's dispute clock forever (~$0.01/tx, no `checkMessageNotUsed` on this path) — *real griefing vector, but zero attacker gain and it has a clean recovery path: pause + cold `emergencyUnlock`, which is replay-protected and cannot be griefed by an unpaused-state attacker. Fails the disproportionality gate.*
- Re-installing an old validator set — *unreachable: `newValidatorSet.epoch > activeValidatorSet.epoch`, with the active epoch itself hash-pinned (I13).*
- Bricking quorum math by installing powers summing above `uint64.max / 2` (making `2 * totalValidatorPower` revert), or an epoch of `uint64.max` (freezing all future updates), or `blockDurationMillis = 0` (freezing all finalization) — *latent footguns, all present upstream; each requires the quorum that already controls the funds.*
- A locker with `lockerThreshold=1` re-pausing immediately after every unlock — *real griefing loop, but requires a locker key, and cold quorum can revoke that locker while paused.*
- `voteEmergencyLock` lacking `whenNotPaused`, letting votes accumulate while paused — *benign: `emergencyUnlock` clears the array.*

**Permissionless surface & token behavior**
- `batchedDepositWithPermit` pulling more than the permit-signed amount — *unreachable: EIP-2612 `permit` **overwrites** the allowance to exactly `usd`, and `transferFrom` consumes exactly `usd`.*
- Dangling allowance when `permit` succeeds but `transferFrom` reverts (caught, not bubbled) — *unusable: the only consumer is `depositWithPermit`, which needs a fresh signature that would overwrite the allowance anyway, and the funds would land in the bridge, not with the attacker.*
- Reentrancy via USDC's EIP-1271 path — **confirmed live**: `FiatTokenV2_2.permit` routes through `SignatureChecker.isValidSignatureNow`, so a contract `user` receives a staticcall inside `batchedDepositWithPermit`. *Dead end: the function is `nonReentrant`, and every non-guarded function requires signatures or role membership the attacker lacks.*
- Setting `user = address(this)` to make the bridge permit itself and drain its own balance — *unreachable: the bridge has no `isValidSignature` and no fallback, so `SignatureChecker` returns false and `permit` reverts into the catch.*
- Hostile token semantics (fee-on-transfer, rebasing, returns-false, multi-entrypoint) — *out of reach: `usdcToken` is immutable, set to Circle's native USDC, with no setter anywhere in the ABI.*
- Forging a creditable deposit without moving value — *no on-chain lever: the contract emits no deposit-success event at all, so crediting is necessarily driven by real USDC `Transfer` logs.*
- Reentrancy on the egress path — *USDC is non-callback; `batchedFinalizeWithdrawals` is `nonReentrant` regardless.*
- Precision, rounding, first-depositor, empty-pool, share-inflation classes — *structurally absent: no division, no shares, no internal balances anywhere in the contract.*

**Bundled non-bridge code**
- `USDCTestToken.mint()` has **no access control** — anyone can mint unlimited supply, and `INITIAL_SUPPLY = 1000000 * 1000000**6 = 10^42` is a decimals bug — *dismissed: not the bridge's token (immutable `usdcToken` is Circle USDC), not referenced by `Bridge2`, custodies nothing, and appears in the verification payload only because Etherscan submits the whole compilation unit. It would be catastrophic **if** it were ever wired as a bridge asset or granted approvals — see §7.*
- `BatchDeposit.batchDeposit()` ignores `transferFrom` return values — *dismissed: `from` is hardcoded to `msg.sender`, so it cannot spend a third party's approval; it emits nothing, so no indexer can be fooled; not referenced by `Bridge2`.*

**Explicitly out of scope per the brief**
- Sequencer/mempool ordering: front-running an honest locker's `voteEmergencyLock`; front-running a permit to grief a depositor.
- Upstream Circle authority: USDC proxy-admin upgrade, blacklisting the bridge, network-wide pause.
- Arbitrum infrastructure: `ArbSys` semantics, sequencer timestamp discretion, force-inclusion latency.

## 6. Not findings — operating posture

These do not meet the bar (each requires the keys that already control the funds), but an audit that stayed
silent about them would be misleading about where this bridge's actual risk lives.

**The dispute period is structurally unwitnessed.** Lockers and finalizers are *exactly* the four hot
validator addresses — confirmed live (`lockers(0x31f7babd…)=true`, `finalizers(…)=true`; both `false` for all
cold keys) and by the complete absence of `ModifiedLocker`/`ModifiedFinalizer` events since deployment. So a
party holding 3 of 4 hot keys can sign a withdrawal for the full $14.78 M, relay it, wait **200 seconds**, and
finalize it with one of those same keys. The dispute window's only defenders are (a) the 4th hot key, held by
the same operator set, or (b) the cold quorum noticing and landing `invalidateWithdrawals` inside 200 seconds
— which for air-gapped keys that have never sent a transaction (nonce 0, zero ETH, so a relayer must also be
arranged) is not a realistic response time. The two-of-two design intent — "hot signs, an *independent* party
watches" — is not instantiated. Raising `disputePeriodSeconds`, or registering a finalizer/locker outside the
hot set, would restore it; both are cold-quorum operations requiring no redeploy.

**`lockerThreshold = 1` cuts both ways.** It is the right setting for fast defense, and it means a single
compromised hot key can halt the bridge until a cold quorum convenes. That trade is defensible, but it should
be a chosen trade.

**Concentration.** All four hot keys behave like one automated relayer fleet (nonces 6.4k–8k, ~0.09 ETH each,
100% of recent privileged calls). No on-chain evidence distinguishes four independent operators from one.

## 7. Assumptions & limitations

1. **The TxFlow L1 is out of reach.** No public source exists for the Tendermint side that decides *what*
   validators sign, or for the indexer that credits deposits. This audit covers only the custody leg. A bug
   in L1 withdrawal authorization would be invisible here and would need no smart-contract flaw to drain the
   bridge.
2. **Deposit crediting is assumed to key off USDC `Transfer` logs** with `from` as the credited party. This
   is forced by the code (the contract emits no deposit-success event), but not verified against the L1. *If*
   the indexer instead credited `msg.sender`/`tx.origin` of a `batchedDepositWithPermit` call, or credited
   from calldata rather than realized transfers, that would be an unprivileged theft primitive — the contract
   deliberately swallows permit/transfer failures with `FailedPermitDeposit` and continues the batch, so a
   calldata-trusting indexer would credit deposits that never moved. **This is the single highest-value thing
   to verify next**, and it is an off-chain check.
3. **EIP-712 domain reuse is unverified.** `version = "869"` is presumed to be TxFlow's L1 chain id. Because
   the bridge signs under `Agent("a", …)` — the same envelope Hyperliquid-derived L1s use for *user* actions —
   an L1 API that signs user actions under the identical domain would put user-action digests and bridge
   digests in one namespace, separated only by `connectionId` construction. No preimage-grinding path to a
   specific bridge message was identified, and validators are not expected to sign user actions with hot
   keys, so this did not become a finding; it would need re-examination against the real L1 signing code.
4. **`USDCTestToken` / `BatchDeposit` deployment status is unresolved.** Both were dismissed as unwired test
   scaffolding. A full Arbitrum bytecode-similarity sweep was not run, so a stray mainnet deployment holding
   live approvals cannot be excluded. If `USDCTestToken` is live and anyone treats it as USDC, its open
   `mint()` is a total loss of that token — this changes nothing about `Bridge2` itself, whose `usdcToken` is
   immutable and verified as Circle's.
5. **Circle's USDC is assumed to behave as its verified source does** (6 decimals, no fee-on-transfer, no
   rebasing, no transfer callback). Its proxy admin can change that; treated as shared industry infrastructure.
6. **`ArbSys.arbBlockNumber()` is assumed monotonic and honest**, and Arbitrum block cadence assumed ~250 ms
   for the "which dispute condition binds" arithmetic. If cadence fell below ~350 ms sustained, the block
   condition would become the binding one and the effective window would lengthen — safe direction.
7. **Live-state readings are point-in-time** (this session, via Etherscan v2 against chain 42161). Parameters
   are cold-quorum mutable; a future `changeDisputePeriodSeconds`/`changeBlockDurationMillis` would change
   §4's arithmetic. Re-run `verification/scripts/read_live_state.py` before relying on the numbers.
8. **Not attempted:** formal verification, fuzzing/symbolic execution against the deployed bytecode,
   gas-griefing analysis of maximum-size batches, and off-chain relayer/key-management review.

## 8. Calibration

Zero findings here is a statement about this contract, not about the protocol as a whole. `Bridge2` is a
faithful fork of a battle-tested design whose two non-cosmetic changes are both correct, and it presents an
unusually small attack surface to an unprivileged attacker: one egress path, no internal accounting, no
arithmetic beyond two comparisons, no external calls other than an immutable Circle USDC and an Arbitrum
precompile, and no admin role to hijack. The realistic threat to the $14.78 M is **key compromise or operator
collusion**, amplified by the fact that the dispute period's defenders and the withdrawal's signers are the
same four keys (§6) — that is a custody and operational-independence problem, and no change to this Solidity
would fix it.

Confidence in the negative result is high for `Bridge2.sol` and `Signature.sol` — the reasoning is
first-principles, not diff-derived, and the critical path was confirmed against production data (§0.1). It is
necessarily bounded by assumptions 1–3: the L1 and its indexer are where an equivalent-severity bug could
still live, and they were not in reach of this review.

---

*Reviewed against `0xcDE3F99bCB4c91e19124e41730489EAeFEc24565` on Arbitrum One (chainid 42161). Balance,
parameters, and role flags read live via the Etherscan v2 unified API; validator-set hashes, EIP-712 domain
separator, and withdrawal-message digests independently recomputed and signature recovery reproduced locally.*
