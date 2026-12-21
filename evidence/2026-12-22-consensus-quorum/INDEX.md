# Index — 2026-12-22 consensus and quorum

Pinned postfiatd `0085a1ff885d6a446369cf73a4430f75af22be55`.
Every claim in REPORT.md maps to a pinned citation or a harness case
(`harness/model.py`, output in `logs/harness.json` / `logs/harness.log`).
LedgerTiming.h = `src/xrpld/consensus/LedgerTiming.h`;
ConsensusParms.h = `src/xrpld/consensus/ConsensusParms.h`;
Consensus.cpp/.h = `src/xrpld/consensus/Consensus.cpp` / `.h`;
DisputedTx.h = `src/xrpld/consensus/DisputedTx.h`;
Validations.h = `src/xrpld/consensus/Validations.h`;
RCLConsensus.cpp = `src/xrpld/app/consensus/RCLConsensus.cpp`;
ValidatorList.cpp = `src/xrpld/app/misc/detail/ValidatorList.cpp`;
AmendmentTable.cpp = `src/xrpld/app/misc/detail/AmendmentTable.cpp`;
Ledger.cpp = `src/xrpld/app/ledger/Ledger.cpp`.

| Claim | Source / case | Label |
|---|---|---|
| resolution bins 10-120, default 30, genesis 10 (F1) | LedgerTiming.h:35-47; resolutions_table, *_resolution_* | verified |
| next resolution coarsen/finer-every-8/clamp (F1) | LedgerTiming.h:49-53,90-121; Consensus.h:725-728; Ledger.cpp:311-314; res_* | verified |
| round half-up, epoch untouched (F1) | LedgerTiming.h:124-143; round_* | verified |
| effective close max(rounded, prior+1) (F1) | LedgerTiming.h:145-169; eff_* | verified |
| header parentClose/resolution/closeTime (F1) | include/xrpl/protocol/LedgerHeader.h:42,66,72; Ledger.cpp:305-306 | documented-only |
| closeAgree flag 0x01, setAccepted (F1) | LedgerHeader.h:82-88; Ledger.cpp:380-390; close_agree_* | verified |
| accept epoch -> prev+1 not-correct (F1) | RCLConsensus.cpp:492-512; accept_* | verified |
| close-time vote 75%, tie earliest (F1) | ConsensusParms.h:159-160; Consensus.h:1484-1491,1568-1640; ct_vote_*, participants_needed_* | verified |
| idle max(15s, 2*resolution) (F1) | Consensus.h:1213-1215; ConsensusParms.h:81-83 | documented-only |
| phase-open timing fallback | Consensus.h:1181-1212 | documented-only |
| proposal stale 20s inclusive, own 12s (F2) | ConsensusParms.h:68-72; Consensus.h:1502-1525,1643-1646; ConsensusProposal.h:161-164; proposal_*, own_* | verified |
| avalanche cutoffs 50/65/70/95 (F2) | ConsensusParms.h:134-157,162-165,172-199; avalanche_* | verified |
| disputed weight strict >, non-proposing majority (F2) | DisputedTx.h:279-342; disputed_* | verified |
| shouldCloseLedger gates (F2) | Consensus.cpp:40-103; ConsensusParms.h:98-99; close_* | verified |
| min consensus 67% integer percent (F3) | ConsensusParms.h:78-79; Consensus.cpp:105-174; reached_* | verified |
| alone/stalled special cases (F3) | Consensus.cpp:129-151; reached_alone_*, reached_stalled_yes | verified |
| checkConsensus timing/MovedOn/Expired (F3) | Consensus.cpp:176-270; ConsensusParms.h:85-114; check_* | verified |
| quorum definition/recompute | src/xrpld/app/misc/ValidatorList.h:496-509 | documented-only |
| quorum formula 67% eff / 60% floor (F4) | ValidatorList.cpp:1898-1936; quorum_35/20/3/1, quorum_effective_* | verified |
| quorum float32 ceiling terms (F4) | ValidatorList.cpp:1934-1936; quorum_100_float32_ceil | modelled |
| quorum override + publisher kill switch (F4) | ValidatorList.cpp:1850-1897; quorum_override, quorum_disabled_*, quorum_available_enough | verified |
| trusted full counting, seq filter (F4) | Validations.h:995-1073; trusted_full_count* | verified |
| stored validations not necessarily trusted | Validations.h:208-210,787-830 | documented-only |
| negative-UNL filter, unknown master kept (F4) | ValidatorList.cpp:2162-2191; negative_unl_* | verified |
| validation currency strict bounds (F4) | Validations.h:46-71,149-166; val_* | verified |
| duplicate validationVALID_* parms | ConsensusParms.h:51-66 | documented-only |
| flag/voting ledger every 256 (F5) | src/xrpld/app/ledger/Ledger.h:426; Ledger.cpp:970-984; flag_ledger_*, voting_ledger_* | verified |
| voting gate flag + quorum (F5) | RCLConsensus.cpp:355-392; voting_gate_* | verified |
| amendment ratios 204/256 and 67/100 (F5) | include/xrpl/protocol/SystemParameters.h:83-85; AmendmentTable.cpp:315-341; amend_threshold_* | verified |
| passes >= pre-fix, strict > post-fix (F5) | AmendmentTable.cpp:360-377; amend_*_passes, amend_postfix_equal_fails | verified |
| got/lost/enable actions + flags (F5) | AmendmentTable.cpp:846-950; include/xrpl/protocol/TxFlags.h:128-129; amend_action_* | verified |
| majority hold 2 weeks default (F5) | SystemParameters.h:87-88; src/xrpld/core/Config.h:248; Application.cpp:1286-1292; amend_hold_*, amend_action_held_* | verified |
| majority-time config override, 15min floor | src/xrpld/core/detail/Config.cpp:871-900 | documented-only |
| trusted vote 24h cache/expiry (F5) | AmendmentTable.cpp:76-289; trusted_vote_* | verified |
| trust-set rebuild, support/veto/enable state | AmendmentTable.cpp:118-146,292-313,736-845 | documented-only |
| constants canonical digest | constants_canonical_sha256_full (full SHA-256 in logs/harness.json) | verified |
| upstream pin fetch + rev-parse | scripts/verify-upstream-pin.sh; CI step 'Verify upstream postfiatd pin (fetch + rev-parse HEAD)'; clean-clone-transcript.txt | verified |
| live UNL/quorum/amendments/execution | — | unproven |

Files: REPORT.md, INDEX.md, harness/model.py,
scripts/verify-upstream-pin.sh, logs/harness.json, logs/harness.log,
clean-clone-transcript.txt, MANIFEST.sha256.
CI: ../../.github/workflows/ci.yml and tamper-abort.yml.
