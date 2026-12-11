// gshare.cpp — Part A: global history XOR PC indexes a table of 2-bit counters.
//
// Keep ALL state in storage.h objects declared as members below (Register,
// Table, DirectMappedCache, SetAssocCache). No other member variables, statics,
// globals, containers, or heap allocation. Sizes are your choice; bpsim counts
// the bits and the total must stay within 64 Kbit (check with ./bpsim -s gshare).
#include "predictor.h"

class GsharePredictor : public BranchPredictor {
  // TODO: constants, e.g.  static constexpr unsigned INDEX_BITS = ...;
  // TODO: storage,   e.g.  Table counters_{1u << INDEX_BITS, 2, 1, Unsigned, "counters"};
  static constexpr unsigned INDEX_BITS = 14;
  Table counters_{1u << INDEX_BITS, 2, 1, Unsigned, "counters"};
  static constexpr unsigned HIST_BITS = 6;
  Register bhr_{HIST_BITS, /*init=*/0, Unsigned, "history"};

 public:
  bool predict(uint64_t pc) override {
    // TODO
    uint64_t index = (((pc) & ((1u << 17)-1))>>3) ^ (bhr_.get());
    return counters_.get(index)>=2;
  }

  void update(uint64_t pc, bool taken) override {
    // TODO
    uint64_t index = (((pc) & ((1u << 17)-1))>>3) ^ (bhr_.get());
    if(taken){
      counters_.inc(index);
      bhr_.shiftIn(1);
    }else{
      counters_.dec(index);
      bhr_.shiftIn(0);
    }
  }
};

REGISTER_PREDICTOR("gshare", GsharePredictor);
