// twobit.cpp — Part A: a table of 2-bit saturating counters, indexed by PC (bimodal).
//
// Keep ALL state in storage.h objects declared as members below (Register,
// Table, DirectMappedCache, SetAssocCache). No other member variables, statics,
// globals, containers, or heap allocation. Sizes are your choice; bpsim counts
// the bits and the total must stay within 64 Kbit (check with ./bpsim -s twobit).
#include "predictor.h"

class TwoBitPredictor : public BranchPredictor {
  // TODO: constants, e.g.  static constexpr unsigned INDEX_BITS = ...;
  // TODO: storage,   e.g.  Table counters_{1u << INDEX_BITS, 2, 1, Unsigned, "counters"};
  static constexpr unsigned INDEX_BITS = 15;
  Table counters_{1u << INDEX_BITS, 2, 2, Unsigned, "counters"};

 public:
  bool predict(uint64_t pc) override {
    // TODO
    uint64_t index = ((pc) & ((1u << 18)-1))>>3;
    return counters_.get(index)>=2;
  }

  void update(uint64_t pc, bool taken) override {
    // TODO
    uint64_t index = ((pc) & ((1u << 18)-1))>>3;
    if(taken){
      counters_.inc(index);
    }else{
      counters_.dec(index);
    }
  }
};

REGISTER_PREDICTOR("twobit", TwoBitPredictor);
