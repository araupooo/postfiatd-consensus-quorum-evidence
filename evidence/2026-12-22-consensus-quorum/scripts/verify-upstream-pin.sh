#!/usr/bin/env bash
# Fetch postfiatd at the pinned commit and verify HEAD + cited lines.
set -euo pipefail
PIN=0085a1ff885d6a446369cf73a4430f75af22be55
WORK="$(mktemp -d)"
echo "+ git init $WORK && cd $WORK"
git init -q "$WORK" && cd "$WORK"
echo "+ git remote add origin https://github.com/postfiatorg/postfiatd.git"
git remote add origin https://github.com/postfiatorg/postfiatd.git
echo "+ git fetch --depth 1 origin $PIN"
git fetch -q --depth 1 origin "$PIN"
echo "+ git checkout FETCH_HEAD"
git checkout -q FETCH_HEAD
echo "+ git rev-parse HEAD"
HEAD_SHA="$(git rev-parse HEAD)"
echo "$HEAD_SHA"
test "$HEAD_SHA" = "$PIN"
echo "PIN VERIFIED: HEAD == $PIN"
echo "+ grep -n minCONSENSUS_PCT src/xrpld/consensus/ConsensusParms.h"
grep -n "minCONSENSUS_PCT" src/xrpld/consensus/ConsensusParms.h
echo "+ grep -n avCT_CONSENSUS_PCT src/xrpld/consensus/ConsensusParms.h"
grep -n "avCT_CONSENSUS_PCT" src/xrpld/consensus/ConsensusParms.h
echo "+ grep -n ledgerPossibleTimeResolutions src/xrpld/consensus/LedgerTiming.h"
grep -n "ledgerPossibleTimeResolutions" src/xrpld/consensus/LedgerTiming.h
echo "+ grep -n calculateQuorum src/xrpld/app/misc/detail/ValidatorList.cpp"
grep -n "calculateQuorum" src/xrpld/app/misc/detail/ValidatorList.cpp
echo "+ grep -n postFixAmendmentMajorityCalcThreshold include/xrpl/protocol/SystemParameters.h"
grep -n "postFixAmendmentMajorityCalcThreshold" include/xrpl/protocol/SystemParameters.h
echo "+ grep -n tfGotMajority include/xrpl/protocol/TxFlags.h"
grep -n "tfGotMajority" include/xrpl/protocol/TxFlags.h
echo "UPSTREAM PIN CHECK PASS"
