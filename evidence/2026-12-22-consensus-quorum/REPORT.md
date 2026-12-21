# Postfiatd consensus and quorum evidence

Pinned commit: `0085a1ff885d6a446369cf73a4430f75af22be55`
(postfiatorg/postfiatd). Every line citation below was verified with
`grep -n` / direct reads on a local checkout at that pin
(`git rev-parse HEAD` equal to the pin). Labels: **verified** =
citation plus harness case; **modelled** = arithmetic reproduced in
`harness/model.py`; **documented-only** = cited in source, not
modelled; **unproven** = not established by this pack.

Limits, stated plainly: no live node was run, no validator keys,
UNL, or network state were observed, and live consensus behaviour
is **unproven**. The harness is a synthetic Python-stdlib model
(integer arithmetic, plus float32 emulation for the two quorum
ceiling terms) over the cited rules; it does not execute postfiatd
code, proposal/validation signatures, UNL list fetching and expiry,
negative-UNL state, amendment pseudo-transaction application, or
ledger building. Those paths are **documented-only** where cited
and otherwise **unproven**. Which amendments are enabled, what any
node's trusted set or quorum currently is, and whether
`fixAmendmentMajorityCalc` is active on any network are
**unproven**.

Two values in this fork differ from upstream XRPL and are easy to
misstate from memory, so they are flagged where they appear: the
validation quorum uses 67% (comment in source says upstream uses
80%), and the post-fix amendment majority ratio is 67/100. Both are
read from the pinned source below, not assumed.

## 1. Ledger close time: resolution, rounding, parent close (F1)

- Possible close-time resolutions are the bins 10, 20, 30, 60, 90,
  120 seconds; the default is 30s and genesis uses 10s
  (`src/xrpld/consensus/LedgerTiming.h:35-47`). **verified**
  (`resolutions_table`, `default_resolution_30`,
  `genesis_resolution_10`)
- The next ledger's resolution is derived from the previous
  resolution, whether the previous close time was agreed, and the
  new sequence: disagreement steps one bin coarser (checked every
  ledger), agreement steps one bin finer only when the new
  sequence is a multiple of 8, and both ends clamp
  (`LedgerTiming.h:49-53,90-121`). A previous resolution outside
  the table is returned unchanged as a precaution
  (`LedgerTiming.h:99-101`). The new round computes this from the
  previous ledger at round start
  (`src/xrpld/consensus/Consensus.h:725-728`), and a successor
  ledger object recomputes the same way
  (`src/xrpld/app/ledger/Ledger.cpp:311-314`). **verified /
  modelled** (`res_*`)
- Rounding to a bin adds half the resolution then floors to a
  multiple, so a time exactly midway rounds up; the epoch time
  (zero) is left untouched (`LedgerTiming.h:124-143`). The
  effective close time is `max(rounded, priorClose + 1s)`, so
  close times strictly increase by at least one second even when
  rounding would collide with the parent
  (`LedgerTiming.h:145-169`). **verified / modelled**
  (`round_*`, `eff_*`)
- Header fields: `parentCloseTime`, `closeTimeResolution`, and
  `closeTime` are header members
  (`include/xrpl/protocol/LedgerHeader.h:42,66,72`); a successor
  ledger sets `parentCloseTime` to the previous ledger's
  `closeTime` (`Ledger.cpp:305-306`). Agreement is recorded in
  `closeFlags`: `sLCF_NoConsensusTime = 0x01`, and `getCloseAgree`
  is true exactly when that bit is clear
  (`LedgerHeader.h:82-88`); `setAccepted` writes flag 0 for a
  correct close time and the bit otherwise
  (`Ledger.cpp:380-390`). **verified** (`close_agree_*`)
- On accept, an epoch consensus close time means the round agreed
  to disagree: the built ledger uses previous close + 1s and is
  marked not-correct; otherwise the effective (rounded,
  parent-separated) time is used and marked correct
  (`src/xrpld/app/consensus/RCLConsensus.cpp:492-512`).
  **verified / modelled** (`accept_*`)
- Close-time voting inside a round: each fresh peer proposal votes
  for its binned close time, plus our own vote when proposing. A
  bin needs the avalanche needed-weight threshold
  (`participantsNeeded`: rounded percent, at least 1,
  `Consensus.h:1484-1491`) to become our position, and 75%
  (`avCT_CONSENSUS_PCT`, `ConsensusParms.h:159-160`) to declare
  close-time consensus. Bins are walked highest-time first and a
  bin at or above the running threshold replaces it, so among
  tied maxima the earliest time wins (`Consensus.h:1568-1640`).
  With no peer positions, our own binned time is taken as
  consensus (`Consensus.h:1573-1578`). **verified / modelled**
  (`participants_needed_*`, `ct_vote_*`)
- The idle interval before an empty ledger may close is
  `max(15s, 2 * previous resolution)` (`Consensus.h:1213-1215`,
  `ledgerIDLE_INTERVAL` at `ConsensusParms.h:81-83`), so a coarse
  120s bin stretches idle close to 240s. The phase-open timing
  fallback (using the internally seen close time when the
  previous close was not agreed, or equals parent+1s) is
  **documented-only** (`Consensus.h:1181-1212`).

## 2. Proposal and disputed-transaction thresholds (F2)

- Freshness: a peer proposal is stale when its seen time is at or
  before `now - 20s` (`proposeFRESHNESS`,
  `ConsensusParms.h:68-69`; removal and dispute un-voting at
  `Consensus.h:1502-1525`; `isStale` is `time <= cutoff`,
  `src/xrpld/consensus/ConsensusProposal.h:161-164`). Our own
  position is refreshed on a 12s interval (`proposeINTERVAL`,
  `ConsensusParms.h:71-72`; `Consensus.h:1503,1643-1646`).
  Boundary is inclusive: exactly 20s old is already stale.
  **verified / modelled** (`proposal_*`, `own_*`)
- Avalanche cutoffs for disputed transactions: init 50% yes, mid
  (after 50% of previous round time) 65%, late (85%) 70%, stuck
  (200%) 95%, and stuck loops to itself
  (`ConsensusParms.h:134-157`). Advancing requires the next state
  to differ, at least `avMIN_ROUNDS = 2` rounds in state, and the
  elapsed percent to reach the next cutoff
  (`ConsensusParms.h:162-165,172-199`). **verified / modelled**
  (`avalanche_*`)
- A proposing node's disputed vote weight is
  `(yays*100 + (ourVote ? 100 : 0)) / (nays + yays + 1)` in
  integer arithmetic, and the new position is yes only when the
  weight is **strictly greater** than the required percent, so
  landing exactly on the threshold does not flip the vote. A
  non-proposing node instead follows plain `yays > nays`
  (`src/xrpld/consensus/DisputedTx.h:279-342`). Early exits when
  unanimous on our side, and the stalled-vote counters
  (`avSTALLED_ROUNDS = 4`), are **documented-only**
  (`DisputedTx.h:285-289`, `ConsensusParms.h:167-169`).
  **verified / modelled** (`disputed_*`)
- Closing the open ledger (`shouldCloseLedger`,
  `src/xrpld/consensus/Consensus.cpp:40-103`): unexpected timing
  (previous round under -1s or over 10min, or over 10min since
  previous close) closes immediately; more than half of previous
  proposers closed-or-validated closes; with no transactions only
  the idle interval closes; otherwise a 2s minimum open time
  (`ledgerMIN_CLOSE`, `ConsensusParms.h:98-99`) and a
  not-twice-as-fast-as-previous-round gate both apply.
  **verified / modelled** (`close_*`)

## 3. Declaring consensus (F3)

- The declaration threshold is `minCONSENSUS_PCT = 67`
  (`ConsensusParms.h:78-79`). `checkConsensusReached` computes an
  integer percent `(agreeing*100)/total` and requires at least
  67; counting ourselves adds one to both agreeing and total. Two
  special cases precede the percent: with zero total proposers,
  consensus only after the maximum duration has passed; and a
  stalled round (all disputes unequivocally decided) counts as
  consensus outright (`Consensus.cpp:105-174`). **verified /
  modelled** (`reached_*`)
- `checkConsensus` (`Consensus.cpp:176-270`) layers timing gates:
  no declaration at or before 1950ms (`ledgerMIN_CONSENSUS`,
  `ConsensusParms.h:85-87`); if current proposers are under
  three-quarters of the previous round's, wait until previous
  agree time + 1950ms; then Yes at 67% agreement, else MovedOn
  when 67% have finished/moved on (self not counted), else
  Expired once agree time exceeds the abandon bound
  `clamp(prevAgree*10, 15s, 120s)` (`ledgerMAX_CONSENSUS` 15s,
  `ledgerABANDON_CONSENSUS` 120s, factor 10;
  `ConsensusParms.h:95-114`). The reached-max input to the
  zero-proposer case is agree time over 15s. **verified /
  modelled** (`check_*`)
- Negative cases are part of the model: 66% agreement is not
  consensus, exactly 1950ms is not yet consensus, and agree time
  exactly at the abandon bound is not yet Expired (strict
  greater-than). **verified** (`reached_66_no`,
  `check_too_early_no`, `check_not_expired_at_bound`)

## 4. Quorum and trusted-validation counting (F4)

- Quorum is the minimum number of validations for a ledger to be
  fully validated; it is recomputed when the trusted key set
  updates (`src/xrpld/app/misc/ValidatorList.h:496-509`).
  `calculateQuorum` (`src/xrpld/app/misc/detail/ValidatorList.cpp:1845-1936`):
  a command-line minimum quorum overrides everything (logged as
  potentially unsafe); if too many configured publishers are
  unavailable — at or above `min(listThreshold, publishers -
  listThreshold + 1)` — quorum is disabled by returning the
  maximum `size_t`, so no validation count can reach it;
  otherwise quorum is
  `max(ceil(effectiveUnlSize * 0.67f), ceil(unlSize * 0.6f))`.
  The source comment states the 67% choice explicitly and notes
  upstream XRPL uses 80% (`ValidatorList.cpp:1898-1900`); the
  60%-of-original-UNL floor is the negative-UNL absolute minimum
  (`ValidatorList.cpp:1930-1933`). **verified / modelled**
  (`quorum_*`)
- The ceiling terms use float32 literals as written, and the
  harness emulates float32 multiplication before ceiling. That
  matters at exact-looking sizes: 100 trusted keys give
  `ceil(100*0.67f) = 67` but the floor term is
  `ceil(100*0.6f) = 61`, not 60, because `0.6f` is slightly above
  0.6. The effective-UNL term can shrink with the negative UNL
  but the 60% floor binds instead (35-key UNL, 20 effective:
  quorum 21, not 14). **verified / modelled**
  (`quorum_100_float32_ceil`, `quorum_effective_shrinks_floor_binds`)
- Trusted counting counts only validations that are both trusted
  and full, optionally restricted to one sequence
  (`src/xrpld/consensus/Validations.h:995-1073`). Stored
  validations are not necessarily trusted, and the header warns
  callers to use the trusted accessors (`Validations.h:208-210`,
  **documented-only**). Trust-status updates when the trusted set
  changes are **documented-only** (`Validations.h:787-830`).
  **verified / modelled** (`trusted_full_count*`)
- Before fee/amendment voting, validations from negative-UNL
  validators are filtered out by trusted master key; a validation
  whose master key cannot be resolved is kept, not dropped
  (`ValidatorList.cpp:2162-2191`). **verified / modelled**
  (`negative_unl_*`)
- Validation currency (`isCurrent`, `Validations.h:149-166`) uses
  strict bounds with `validationCURRENT_EARLY = 3min`,
  `validationCURRENT_WALL = 5min`, `validationCURRENT_LOCAL =
  3min` (`Validations.h:46-71`): sign time must be after
  `now-3min` and before `now+5min`, and seen time (unless epoch)
  before `now+3min`. Exactly on a bound is not current. Note the
  seen-time test as written only rejects seen times too far in
  the future; how seen times are assigned is **documented-only**.
  **verified / modelled** (`val_*`)
- The same timing values also exist as `validationVALID_WALL /
  LOCAL / EARLY` in `ConsensusParms.h:51-66`; which struct a
  given call site uses is **documented-only** and not modelled.

## 5. Amendment voting windows (F5)

- Voting cadence: a flag ledger is `seq % 256 == 0` and a voting
  ledger is `(seq+1) % 256 == 0` (`FLAG_LEDGER_INTERVAL = 256`,
  `src/xrpld/app/ledger/Ledger.h:426`; `Ledger.cpp:970-984`).
  Fee and amendment pseudo-transactions are only added when the
  previous ledger was a flag ledger **and** the negative-UNL
  filtered trusted validations for the ledger before it reach
  quorum (`RCLConsensus.cpp:355-392`); below quorum, no voting
  actions are generated that round at all. **verified /
  modelled** (`flag_ledger_*`, `voting_ledger_*`, `voting_gate_*`)
- Majority threshold: pre-fix ratio 204/256, post-fix ratio
  67/100 (`include/xrpl/protocol/SystemParameters.h:83-85`),
  applied as `max(1, trusted * num / den)` in integer arithmetic
  (`src/xrpld/app/misc/detail/AmendmentTable.cpp:315-341`). The
  denominator is the number of trusted validators with a current
  recorded vote (see below), not the UNL size. Passing is
  `votes >= threshold` pre-fix, but **strictly greater**
  post-fix, with a single-trusted-validator exception keeping
  `>=` so majority stays reachable
  (`AmendmentTable.cpp:360-377`). So at 35 trusted, post-fix
  threshold is 23 and 23 votes do **not** pass; 24 do. An
  amendment with no recorded votes never passes.
  **verified / modelled** (`amend_threshold_*`, `amend_*_passes`,
  `amend_postfix_equal_fails`, `amend_absent_votes_never_pass`)
- Actions (`AmendmentTable.cpp:846-950`): already-enabled
  amendments are skipped; validator majority without ledger
  majority, plus a local up-vote, emits `tfGotMajority =
  0x00010000`; losing validator majority while the ledger records
  one emits `tfLostMajority = 0x00020000` (no local-vote
  condition); ledger majority held for at least the majority
  time, plus a local up-vote, emits the enable action (flag 0).
  Flag values are at `include/xrpl/protocol/TxFlags.h:128-129`.
  **verified / modelled** (`amend_action_*`)
- Hold time: `defaultAmendmentMajorityTime` is 2 weeks
  (1,209,600s, `SystemParameters.h:87-88`), wired through config
  `AMENDMENT_MAJORITY_TIME` (`src/xrpld/core/Config.h:248`,
  `src/xrpld/app/main/Application.cpp:1286-1292`). Config can
  override it in minutes/hours/days/weeks but values under 15
  minutes are rejected (`src/xrpld/core/detail/Config.cpp:871-900`,
  **documented-only**). The enable comparison is
  `majoritySince + hold <= closeTime`, so exactly at the hold
  boundary enables. **verified / modelled**
  (`amend_hold_two_weeks_seconds`, `amend_action_held_*`)
- Vote caching: the table records each trusted validator's last
  amendment up-votes to avoid flapping near a flag ledger, with a
  24h expiry after last seen; expiry clears the votes and removes
  the validator from the available count, and untrusted
  validations are ignored (`AmendmentTable.cpp:76-289`). A
  validator never heard from counts as unavailable with empty
  votes. Trust-set changes rebuild the record, preserving
  survivors and dropping removed validators
  (`AmendmentTable.cpp:118-146`, **documented-only**).
  **verified / modelled** (`trusted_vote_*`)
- Whether an amendment is supported, vetoed, or enabled locally,
  and the pseudo-transaction application in `Change.cpp`, are
  **documented-only** (`AmendmentTable.cpp:292-313,736-845`);
  live amendment state is **unproven**.

## Findings

- F1. Close time is binned, not exact: six resolutions from 10s
  to 120s, coarsening immediately on disagreement and refining
  only every eighth ledger on agreement, rounded half-up to the
  bin and forced at least parent+1s. Disagreement is recorded in
  the header flag and the built ledger falls back to parent+1s;
  close-time consensus itself needs 75%, with tied bins resolving
  to the earliest time.
- F2. Proposal thresholds are time-escalating and strict at the
  boundary: peer proposals die at exactly 20s old, disputed-tx
  yes thresholds climb 50/65/70/95% with round time, and a
  proposing node's weight must strictly exceed the threshold, so
  exact-threshold support never flips a vote.
- F3. Consensus declaration is 67% integer percent with timing
  gates (1950ms minimum, three-quarter proposer slowdown,
  clamped 15s-120s abandon bound) and two non-percent paths:
  stalled disputes, and alone-after-maximum-duration. MovedOn is
  the same 67% applied to finished peers.
- F4. Validation quorum in this fork is
  `max(ceil(0.67f * effectiveUNL), ceil(0.6f * UNL))` — 67%, not
  upstream's 80%, per the source comment — with a command-line
  override and a publisher-availability kill switch that makes
  quorum unreachable. Only trusted full validations count,
  negative-UNL validations are filtered before voting (unknown
  master keys kept), and float32 ceiling makes the 60% floor 61
  at a 100-key UNL.
- F5. Amendment voting happens only after flag ledgers (every
  256) and only at or above quorum. Post-fix majority is
  strictly more than `floor(67% of voting trusted validators)`
  (23 of 35 fails, 24 passes), held for 2 weeks by default
  before enabling, with 24h vote caching deciding who counts in
  the denominator.

## Unproven

Live consensus rounds, any node's trusted set, UNL contents,
publisher availability, negative-UNL state, current quorum,
enabled amendments, whether `fixAmendmentMajorityCalc` is active,
configured majority-time overrides, signature verification,
proposal/validation relay, ledger building and hash agreement,
and fork-safety of the 67% quorum under real UNL overlap are all
**unproven** by this pack. The harness proves the cited
arithmetic and decision taxonomy in a synthetic model only.
