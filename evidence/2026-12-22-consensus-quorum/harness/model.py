#!/usr/bin/env python3
"""Offline consensus and quorum model.

Pinned postfiatd 0085a1ff885d6a446369cf73a4430f75af22be55.
Close-time bins/rounding: src/xrpld/consensus/LedgerTiming.h:35-169.
Parameters/avalanche: src/xrpld/consensus/ConsensusParms.h:51-199.
Close/consensus decisions: src/xrpld/consensus/Consensus.cpp:40-270;
close-time voting src/xrpld/consensus/Consensus.h:1484-1491,1568-1650;
stale proposals Consensus.h:1502-1525 and
src/xrpld/consensus/ConsensusProposal.h:161-164.
Disputed votes: src/xrpld/consensus/DisputedTx.h:279-342.
Validation currency/trusted counting:
src/xrpld/consensus/Validations.h:46-71,149-166,995-1073.
Quorum: src/xrpld/app/misc/detail/ValidatorList.cpp:1845-1936,2162-2191;
src/xrpld/app/misc/ValidatorList.h:496-509.
Amendments: src/xrpld/app/misc/detail/AmendmentTable.cpp:76-402,
846-950; include/xrpl/protocol/SystemParameters.h:83-88;
flag interval src/xrpld/app/ledger/Ledger.h:426,
Ledger.cpp:970-984; voting gate
src/xrpld/app/consensus/RCLConsensus.cpp:355-392.
Header/parent close: include/xrpl/protocol/LedgerHeader.h:42,66,72,
82-88; src/xrpld/app/ledger/Ledger.cpp:300-324,380-390;
accept path RCLConsensus.cpp:492-512.
Synthetic integer arithmetic only (float32 emulation for the quorum
ceil terms); it does not execute postfiatd code, signatures, UNL
list fetching, negative-UNL state, or a live ledger. No ledger,
no funds, no live node, no transaction.
"""
import hashlib, json, struct, sys
from math import ceil

RESOLUTIONS = [10, 20, 30, 60, 90, 120]  # LedgerTiming.h:35-41
DEFAULT_RESOLUTION = RESOLUTIONS[2]       # 30, LedgerTiming.h:44
GENESIS_RESOLUTION = RESOLUTIONS[0]       # 10, LedgerTiming.h:47
MIN_CONSENSUS_PCT = 67                    # ConsensusParms.h:79
CT_CONSENSUS_PCT = 75                     # ConsensusParms.h:160
FLAG_INTERVAL = 256                       # Ledger.h:426
TF_GOT_MAJORITY = 0x00010000              # TxFlags.h:128
TF_LOST_MAJORITY = 0x00020000             # TxFlags.h:129
MAJORITY_HOLD_SECONDS = 2 * 7 * 24 * 3600  # SystemParameters.h:88

# ---- F1: close-time resolution and rounding ----
def next_resolution(prev, prev_agree, seq):
    # LedgerTiming.h:90-121. Disagreement steps to the next coarser
    # bin (every ledger); agreement steps finer only every 8th seq.
    # Both ends clamp: coarsest/finest stays.
    if prev not in RESOLUTIONS:
        return prev  # precautionary return, LedgerTiming.h:100-101
    i = RESOLUTIONS.index(prev)
    if not prev_agree and seq % 1 == 0:
        if i + 1 < len(RESOLUTIONS):
            return RESOLUTIONS[i + 1]
    if prev_agree and seq % 8 == 0:
        if i > 0:
            return RESOLUTIONS[i - 1]
    return prev

def round_close_time(t, resolution):
    # LedgerTiming.h:138-142: epoch stays; add half, floor to bin.
    # Midway rounds up.
    if t == 0:
        return 0
    t2 = t + resolution // 2
    return t2 - (t2 % resolution)

def eff_close_time(t, resolution, prior):
    # LedgerTiming.h:164-168: max(rounded, prior + 1s); epoch stays.
    if t == 0:
        return 0
    return max(round_close_time(t, resolution), prior + 1)

def accepted_close_time(consensus_t, resolution, prev_close):
    # RCLConsensus.cpp:496-512: epoch means agreed to disagree ->
    # prev + 1s, closeTimeCorrect false; else effCloseTime, true.
    if consensus_t == 0:
        return (prev_close + 1, False)
    return (eff_close_time(consensus_t, resolution, prev_close), True)

def close_agree(close_flags):
    # LedgerHeader.h:82-88: sLCF_NoConsensusTime = 0x01.
    return (close_flags & 0x01) == 0

def participants_needed(participants, percent):
    # Consensus.h:1484-1491: rounded percent, at least 1.
    result = ((participants * percent) + (percent // 2)) // 100
    return 1 if result == 0 else result

def close_time_vote(votes, participants, needed_weight):
    # Consensus.h:1586-1640: threshVote from avalanche weight,
    # threshConsensus at 75%. Walk highest time first; a bin at or
    # above the running threshold replaces it, so among tied maxima
    # the earliest time wins. Returns (winner or 0, have_consensus).
    thresh_vote = participants_needed(participants, needed_weight)
    thresh_consensus = participants_needed(participants, CT_CONSENSUS_PCT)
    winner, have = 0, False
    for t in sorted(votes, reverse=True):
        v = votes[t]
        if v >= thresh_vote:
            winner = t
            thresh_vote = v
            if thresh_vote >= thresh_consensus:
                have = True
    return (winner, have)

# ---- F2: proposal / disputed-tx thresholds ----
CUTOFFS = {  # ConsensusParms.h:146-157 {state: (time, pct, next)}
    "init": (0, 50, "mid"), "mid": (50, 65, "late"),
    "late": (85, 70, "stuck"), "stuck": (200, 95, "stuck")}

def needed_weight(state, percent_time, rounds, minimum_rounds):
    # ConsensusParms.h:184-198: advance only if next differs, rounds
    # met, and percent_time reached the next cutoff time.
    _, pct, nxt = CUTOFFS[state]
    if nxt != state and rounds >= minimum_rounds:
        if percent_time >= CUTOFFS[nxt][0]:
            return (CUTOFFS[nxt][1], nxt)
    return (pct, None)

def disputed_new_position(yays, nays, our_vote, proposing, required_pct):
    # DisputedTx.h:314-326: proposing weight includes self, strict
    # greater-than; non-proposing is plain yays > nays.
    if proposing:
        weight = (yays * 100 + (100 if our_vote else 0)) // (nays + yays + 1)
        return weight > required_pct
    return yays > nays

def proposal_stale(seen, now):
    # Consensus.h:1502,1514 + ConsensusProposal.h:161-164:
    # peer cutoff now-20s, stale when time <= cutoff.
    return seen <= now - 20

def own_position_stale(seen, now):
    # Consensus.h:1503,1645: own cutoff now-12s (proposeINTERVAL).
    return seen <= now - 12

def should_close(any_tx, prev_proposers, closed, validated,
                 prev_round_ms, since_close_ms, open_ms, idle_ms):
    # Consensus.cpp:52-103. idle = max(15s, 2*prev resolution) is
    # computed by the caller (Consensus.h:1214-1216).
    if prev_round_ms < -1000 or prev_round_ms > 600000 \
            or since_close_ms > 600000:
        return True
    if closed + validated > prev_proposers // 2:
        return True
    if not any_tx:
        return since_close_ms >= idle_ms
    if open_ms < 2000:  # ledgerMIN_CLOSE
        return False
    if open_ms < prev_round_ms / 2:
        return False
    return True

# ---- F3: consensus declaration ----
def consensus_reached(agreeing, total, count_self, reached_max, stalled,
                      pct=MIN_CONSENSUS_PCT):
    # Consensus.cpp:129-173: total 0 needs reachedMax; stalled is
    # consensus; count_self adds one to both; integer percent.
    if total == 0:
        return reached_max
    if stalled:
        return True
    if count_self:
        agreeing += 1
        total += 1
    return (agreeing * 100) // total >= pct

def check_consensus(prev_proposers, proposers, agree, finished,
                    prev_agree_ms, agree_ms, stalled, proposing):
    # Consensus.cpp:202-270: min 1950ms, 3/4-proposer slowdown,
    # Yes / MovedOn at 67%, Expired past clamped abandon bound.
    if agree_ms <= 1950:
        return "No"
    if proposers < (prev_proposers * 3 // 4):
        if agree_ms < prev_agree_ms + 1950:
            return "No"
    reached_max = agree_ms > 15000  # ledgerMAX_CONSENSUS
    if consensus_reached(agree, proposers, proposing, reached_max, stalled):
        return "Yes"
    if consensus_reached(finished, proposers, False, reached_max, False):
        return "MovedOn"
    abandon = max(15000, min(prev_agree_ms * 10, 120000))
    if agree_ms > abandon:
        return "Expired"
    return "No"

# ---- F4: validation currency, trusted counting, quorum ----
def validation_current(now, sign_time, seen_time):
    # Validations.h:162-165: strict bounds; seen epoch exempt.
    return (sign_time > now - 180 and sign_time < now + 300
            and (seen_time == 0 or seen_time < now + 180))

def count_trusted_full(validations, seq=None):
    # Validations.h:1038-1073: trusted and full (and seq match).
    return sum(1 for v in validations if v["trusted"] and v["full"]
               and (seq is None or v["seq"] == seq))

def negative_unl_filter(validations, negative_unl):
    # ValidatorList.cpp:2169-2188: drop only when the trusted master
    # key is on the negative UNL; unknown master key is kept.
    return [v for v in validations
            if not (v.get("master") is not None
                    and v["master"] in negative_unl)]

def _f32(x):
    return struct.unpack("f", struct.pack("f", x))[0]

def quorum(unl_size, effective_unl_size, minimum_quorum=0,
           publishers=0, unavailable=0, list_threshold=0):
    # ValidatorList.cpp:1850-1936. Command-line minimum overrides.
    # Too many unavailable publishers disables quorum (SIZE_MAX,
    # modelled as None). Otherwise max(ceil(eff*0.67f),
    # ceil(unl*0.6f)) with float32 arithmetic as written.
    if minimum_quorum > 0:
        return minimum_quorum
    if publishers > 0:
        error_threshold = min(list_threshold,
                              publishers - list_threshold + 1)
        if unavailable >= error_threshold:
            return None
    return max(ceil(_f32(_f32(effective_unl_size) * _f32(0.67))),
               ceil(_f32(_f32(unl_size) * _f32(0.6))))

def voting_gate(prev_is_flag, validations_after_filter, quorum_value):
    # RCLConsensus.cpp:364-379: fee/amendment voting only after a
    # flag ledger and only with at least quorum validations.
    return bool(prev_is_flag and quorum_value is not None
                and validations_after_filter >= quorum_value)

# ---- F5: amendment voting windows ----
def is_flag_ledger(seq):
    return seq % FLAG_INTERVAL == 0  # Ledger.cpp:970-973

def is_voting_ledger(seq):
    return (seq + 1) % FLAG_INTERVAL == 0  # Ledger.cpp:975-978

def amendment_threshold(trusted, post_fix):
    # AmendmentTable.cpp:326-341: pre-fix 204/256, post-fix 67/100,
    # integer division, at least 1.
    if post_fix:
        return max(1, (trusted * 67) // 100)
    return max(1, (trusted * 204) // 256)

def amendment_passes(votes, trusted, post_fix):
    # AmendmentTable.cpp:360-377: absent votes never pass; pre-fix
    # (or a single trusted validator) uses >=, post-fix strict >.
    if votes is None:
        return False
    thr = amendment_threshold(trusted, post_fix)
    if not post_fix or trusted == 1:
        return votes >= thr
    return votes > thr

def amendment_action(enabled, val_majority, ledger_majority_since,
                     close_time, local_vote_up,
                     hold=MAJORITY_HOLD_SECONDS):
    # AmendmentTable.cpp:878-929. Returns flag value, 0 for the
    # majority-held enable action, or None for no action.
    if enabled:
        return None
    has_ledger = ledger_majority_since is not None
    if val_majority and not has_ledger and local_vote_up:
        return TF_GOT_MAJORITY
    if not val_majority and has_ledger:
        return TF_LOST_MAJORITY
    if has_ledger and ledger_majority_since + hold <= close_time \
            and local_vote_up:
        return 0
    return None

def trusted_vote_available(recorded_at, close_time):
    # AmendmentTable.cpp:168-176,236-258: cached trusted votes
    # expire 24h after last seen; expiry is closeTime > timeout.
    if recorded_at is None:
        return False
    return not (close_time > recorded_at + 24 * 3600)

def run():
    cases = []
    def rec(name, expected, actual):
        cases.append({"case": name, "expected": expected,
                      "actual": actual, "pass": expected == actual})

    # F1 resolution / rounding / parent close
    rec("resolutions_table", [10, 20, 30, 60, 90, 120], RESOLUTIONS)
    rec("default_resolution_30", 30, DEFAULT_RESOLUTION)
    rec("genesis_resolution_10", 10, GENESIS_RESOLUTION)
    rec("res_disagree_coarsens", 60, next_resolution(30, False, 101))
    rec("res_disagree_coarsens_any_seq", 20, next_resolution(10, False, 7))
    rec("res_disagree_clamps_coarsest", 120, next_resolution(120, False, 8))
    rec("res_agree_finer_every_8th", 20, next_resolution(30, True, 104))
    rec("res_agree_unchanged_off_cycle", 30, next_resolution(30, True, 101))
    rec("res_agree_clamps_finest", 10, next_resolution(10, True, 16))
    rec("res_invalid_prev_unchanged", 45, next_resolution(45, False, 8))
    rec("round_epoch_stays", 0, round_close_time(0, 30))
    rec("round_down_below_half", 90, round_close_time(104, 30))
    rec("round_midway_up", 120, round_close_time(105, 30))
    rec("round_exact_bin", 90, round_close_time(90, 30))
    rec("round_just_above_bin", 90, round_close_time(91, 30))
    rec("eff_prior_plus_one_binds", 101, eff_close_time(95, 30, 100))
    rec("eff_rounded_wins", 120, eff_close_time(118, 30, 100))
    rec("eff_epoch_stays", 0, eff_close_time(0, 30, 100))
    rec("accept_no_consensus_time", [101, False],
        list(accepted_close_time(0, 30, 100)))
    rec("accept_consensus_time", [120, True],
        list(accepted_close_time(118, 30, 100)))
    rec("close_agree_flag_clear", True, close_agree(0))
    rec("close_agree_flag_set", False, close_agree(0x01))
    rec("participants_needed_75_of_20", 15, participants_needed(20, 75))
    rec("participants_needed_rounds", 2, participants_needed(4, 65))
    rec("participants_needed_at_least_one", 1, participants_needed(1, 50))
    rec("ct_vote_consensus_75", [120, True],
        list(close_time_vote({120: 15, 90: 5}, 20, 50)))
    rec("ct_vote_below_75_no_consensus", [120, False],
        list(close_time_vote({120: 14, 90: 6}, 20, 50)))
    rec("ct_vote_tie_earliest_wins", [90, False],
        list(close_time_vote({120: 10, 90: 10}, 20, 50)))
    rec("ct_vote_below_vote_threshold_none", [0, False],
        list(close_time_vote({120: 9, 90: 9}, 20, 50)))
    rec("ct_vote_late_weight_raises_bar", [0, False],
        list(close_time_vote({120: 18, 90: 2}, 20, 95)))

    # F2 avalanche / disputed / freshness / should-close
    rec("avalanche_init_stays", [50, None], list(needed_weight("init", 49, 2, 2)))
    rec("avalanche_init_to_mid", [65, "mid"], list(needed_weight("init", 50, 2, 2)))
    rec("avalanche_min_rounds_gate", [50, None], list(needed_weight("init", 90, 1, 2)))
    rec("avalanche_mid_to_late", [70, "late"], list(needed_weight("mid", 85, 2, 2)))
    rec("avalanche_late_to_stuck", [95, "stuck"], list(needed_weight("late", 200, 2, 2)))
    rec("avalanche_stuck_loops", [95, None], list(needed_weight("stuck", 500, 9, 2)))
    rec("disputed_strict_greater", False,
        disputed_new_position(4, 4, True, True, 55))
    rec("disputed_above_threshold", True,
        disputed_new_position(5, 3, True, True, 55))
    rec("disputed_exact_pct_not_enough", False,
        disputed_new_position(1, 1, True, True, 66))
    rec("disputed_nonproposing_majority", True,
        disputed_new_position(3, 2, False, False, 95))
    rec("disputed_nonproposing_tie_no", False,
        disputed_new_position(2, 2, False, False, 50))
    rec("proposal_fresh_19s", False, proposal_stale(981, 1000))
    rec("proposal_stale_at_20s", True, proposal_stale(980, 1000))
    rec("own_fresh_11s", False, own_position_stale(989, 1000))
    rec("own_stale_at_12s", True, own_position_stale(988, 1000))
    rec("close_others_closed", True,
        should_close(True, 20, 11, 0, 4000, 3000, 100, 15000))
    rec("close_idle_no_tx", True,
        should_close(False, 20, 0, 0, 4000, 15000, 15000, 15000))
    rec("close_idle_not_yet", False,
        should_close(False, 20, 0, 0, 4000, 14999, 14999, 15000))
    rec("close_min_close_gate", False,
        should_close(True, 20, 0, 0, 1000, 3000, 1999, 15000))
    rec("close_twice_as_fast_gate", False,
        should_close(True, 20, 0, 0, 8000, 3000, 3999, 15000))
    rec("close_normal", True,
        should_close(True, 20, 0, 0, 4000, 3000, 2000, 15000))
    rec("close_unexpected_prev_round", True,
        should_close(True, 20, 0, 0, 600001, 0, 0, 15000))

    # F3 consensus declaration
    rec("reached_67_exact", True, consensus_reached(67, 100, False, False, False))
    rec("reached_66_no", False, consensus_reached(66, 100, False, False, False))
    rec("reached_count_self_tips", True, consensus_reached(2, 3, True, False, False))
    rec("reached_count_self_still_no", False, consensus_reached(1, 3, True, False, False))
    rec("reached_alone_before_max_no", False, consensus_reached(0, 0, True, False, False))
    rec("reached_alone_after_max_yes", True, consensus_reached(0, 0, True, True, False))
    rec("reached_stalled_yes", True, consensus_reached(1, 10, False, False, True))
    rec("check_too_early_no", "No", check_consensus(20, 20, 20, 0, 4000, 1950, False, True))
    rec("check_yes", "Yes", check_consensus(20, 20, 14, 0, 4000, 2000, False, False))
    rec("check_below_67_no", "No", check_consensus(20, 20, 13, 0, 4000, 3000, False, False))
    rec("check_moved_on", "MovedOn", check_consensus(20, 20, 5, 14, 4000, 3000, False, False))
    rec("check_few_proposers_slowdown", "No",
        check_consensus(20, 14, 14, 0, 4000, 5000, False, False))
    rec("check_few_proposers_after_wait_yes", "Yes",
        check_consensus(20, 14, 14, 0, 4000, 5950, False, False))
    rec("check_expired_clamped_max", "Expired",
        check_consensus(20, 20, 5, 0, 20000, 120001, False, False))
    rec("check_not_expired_at_bound", "No",
        check_consensus(20, 20, 5, 0, 20000, 120000, False, False))
    rec("check_expired_floor_15s", "Expired",
        check_consensus(20, 20, 5, 0, 1000, 15001, False, False))

    # F4 validations / quorum
    rec("val_current_ok", True, validation_current(1000, 1000, 1000))
    rec("val_sign_too_early_strict", False, validation_current(1000, 820, 1000))
    rec("val_sign_early_edge_ok", True, validation_current(1000, 821, 1000))
    rec("val_sign_too_late_strict", False, validation_current(1000, 1300, 1000))
    rec("val_seen_epoch_exempt", True, validation_current(1000, 1000, 0))
    rec("val_seen_too_far_future", False, validation_current(1000, 1000, 1180))
    vals = [{"trusted": True, "full": True, "seq": 10, "master": "a"},
            {"trusted": True, "full": False, "seq": 10, "master": "b"},
            {"trusted": False, "full": True, "seq": 10, "master": "c"},
            {"trusted": True, "full": True, "seq": 9, "master": "d"},
            {"trusted": True, "full": True, "seq": 10, "master": None}]
    rec("trusted_full_count", 3, count_trusted_full(vals))
    rec("trusted_full_count_seq", 2, count_trusted_full(vals, seq=10))
    rec("negative_unl_drops_listed", 4,
        len(negative_unl_filter(vals, {"a"})))
    rec("negative_unl_unknown_master_kept", 5,
        len(negative_unl_filter(vals, {"zzz"})))
    rec("quorum_35", 24, quorum(35, 35))
    rec("quorum_20", 14, quorum(20, 20))
    rec("quorum_3", 3, quorum(3, 3))
    rec("quorum_1", 1, quorum(1, 1))
    rec("quorum_effective_shrinks_floor_binds", 21, quorum(35, 20))
    rec("quorum_100_float32_ceil", 67, quorum(100, 100))
    rec("quorum_override", 5, quorum(35, 35, minimum_quorum=5))
    rec("quorum_disabled_unavailable", None,
        quorum(35, 35, publishers=5, unavailable=2, list_threshold=2))
    rec("quorum_available_enough", 24,
        quorum(35, 35, publishers=5, unavailable=1, list_threshold=2))
    rec("voting_gate_flag_and_quorum", True, voting_gate(True, 24, 24))
    rec("voting_gate_below_quorum_no", False, voting_gate(True, 23, 24))
    rec("voting_gate_not_flag_no", False, voting_gate(False, 30, 24))
    rec("voting_gate_disabled_quorum_no", False, voting_gate(True, 30, None))

    # F5 amendments
    rec("flag_ledger_256", True, is_flag_ledger(256))
    rec("flag_ledger_255_no", False, is_flag_ledger(255))
    rec("voting_ledger_255", True, is_voting_ledger(255))
    rec("voting_ledger_256_no", False, is_voting_ledger(256))
    rec("amend_threshold_prefix_35", 27, amendment_threshold(35, False))
    rec("amend_threshold_postfix_35", 23, amendment_threshold(35, True))
    rec("amend_threshold_postfix_100", 67, amendment_threshold(100, True))
    rec("amend_threshold_at_least_one", 1, amendment_threshold(1, True))
    rec("amend_prefix_equal_passes", True, amendment_passes(27, 35, False))
    rec("amend_postfix_equal_fails", False, amendment_passes(23, 35, True))
    rec("amend_postfix_above_passes", True, amendment_passes(24, 35, True))
    rec("amend_single_validator_equal_passes", True, amendment_passes(1, 1, True))
    rec("amend_absent_votes_never_pass", False, amendment_passes(None, 35, True))
    rec("amend_action_got_majority", TF_GOT_MAJORITY,
        amendment_action(False, True, None, 1000, True))
    rec("amend_action_got_needs_local_up", None,
        amendment_action(False, True, None, 1000, False))
    rec("amend_action_lost_majority", TF_LOST_MAJORITY,
        amendment_action(False, False, 500, 1000, True))
    rec("amend_action_held_enables", 0,
        amendment_action(False, True, 1000, 1000 + MAJORITY_HOLD_SECONDS, True))
    rec("amend_action_held_not_yet", None,
        amendment_action(False, True, 1000,
                         1000 + MAJORITY_HOLD_SECONDS - 1, True))
    rec("amend_action_enabled_skipped", None,
        amendment_action(True, True, None, 1000, True))
    rec("amend_hold_two_weeks_seconds", 1209600, MAJORITY_HOLD_SECONDS)
    rec("trusted_vote_cached_23h", True, trusted_vote_available(0, 23 * 3600))
    rec("trusted_vote_expired_after_24h", False,
        trusted_vote_available(0, 24 * 3600 + 1))
    rec("trusted_vote_never_seen", False, trusted_vote_available(None, 1000))

    canonical = json.dumps(
        {"resolutions": RESOLUTIONS, "min_consensus_pct": MIN_CONSENSUS_PCT,
         "ct_consensus_pct": CT_CONSENSUS_PCT, "flag_interval": FLAG_INTERVAL,
         "tf_got_majority": TF_GOT_MAJORITY,
         "tf_lost_majority": TF_LOST_MAJORITY,
         "majority_hold_seconds": MAJORITY_HOLD_SECONDS},
        sort_keys=True).encode()
    digest = hashlib.sha256(canonical).hexdigest()
    rec("constants_canonical_sha256_full", digest,
        hashlib.sha256(json.dumps(
            {"majority_hold_seconds": MAJORITY_HOLD_SECONDS,
             "tf_lost_majority": TF_LOST_MAJORITY,
             "tf_got_majority": TF_GOT_MAJORITY,
             "flag_interval": FLAG_INTERVAL,
             "ct_consensus_pct": CT_CONSENSUS_PCT,
             "min_consensus_pct": MIN_CONSENSUS_PCT,
             "resolutions": RESOLUTIONS},
            sort_keys=True).encode()).hexdigest())
    for c in cases:
        for key in ("expected", "actual"):
            if isinstance(c[key], tuple):
                c[key] = list(c[key])
    return {"pinned_commit": "0085a1ff885d6a446369cf73a4430f75af22be55",
            "constants_canonical_sha256": digest,
            "cases": cases,
            "overall_pass": all(c["pass"] for c in cases)}

def main():
    result = run()
    print(json.dumps(result, indent=2, sort_keys=True))
    if not result["overall_pass"]:
        print("HARNESS ABORT", file=sys.stderr)
        return 1
    print("HARNESS PASS: all %d cases passed" % len(result["cases"]),
          file=sys.stderr)
    return 0

if __name__ == "__main__":
    sys.exit(main())
