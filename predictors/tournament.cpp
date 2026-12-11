// tournament.cpp — Part A: local + global predictors; 2-bit chooser counters pick one.
//
// Keep ALL state in storage.h objects declared as members below (Register,
// Table, DirectMappedCache, SetAssocCache). No other member variables, statics,
// globals, containers, or heap allocation. Sizes are your choice; bpsim counts
// the bits and the total must stay within 64 Kbit (check with ./bpsim -s tournament).
#include "predictor.h"

class TournamentPredictor : public BranchPredictor {
  // TODO: constants, e.g.  static constexpr unsigned INDEX_BITS = ...;
  // TODO: storage,   e.g.  Table counters_{1u << INDEX_BITS, 2, 1, Unsigned, "counters"};
  static constexpr unsigned INDEX_BITS = 12;
  Table counters_g_{1u << INDEX_BITS, 2, 1, Unsigned, "counters for gshare"};
  static constexpr unsigned HIST_BITS = 6;
  Register bhr_{HIST_BITS, /*init=*/0, Unsigned, "history"};
  Table counters_t_{1u << INDEX_BITS, 5, 2, Unsigned, "counters for two bit"};
  Table counters_s_{1u << INDEX_BITS, 2, 1, Unsigned, "counters for two selector array"};

 public:
  bool predict(uint64_t pc) override {
    // TODO
    uint64_t index_g = (((pc) & ((1u << 15)-1))>>3) ^ (bhr_.get());
    uint64_t index_t = ((pc) & ((1u << 15)-1))>>3;
    uint64_t index_s = ((pc) & ((1u << 15)-1))>>3;
    if(counters_s_.get(index_s)<=1){
      return counters_g_.get(index_g)>=2;
    }
    return counters_t_.get(index_t)>=2;
  }

  void update(uint64_t pc, bool taken) override {
    // TODO
    uint64_t index_g = (((pc) & ((1u << 15)-1))>>3) ^ (bhr_.get());
    uint64_t index_t = ((pc) & ((1u << 15)-1))>>3;
    uint64_t index_s = ((pc) & ((1u << 15)-1))>>3;
    bool gpr = counters_g_.get(index_g)>=2;
    bool tpr = counters_t_.get(index_t)>=2;
    if(taken){
      counters_g_.inc(index_g);
      bhr_.shiftIn(1);
      counters_t_.inc(index_t);
    }else{
      counters_g_.dec(index_g);
      bhr_.shiftIn(0);
      counters_t_.dec(index_t);
    }
    if(gpr==tpr){
      return;
    }else if(taken == gpr){
      counters_s_.dec(index_s);
    }else{
      counters_s_.inc(index_s);
    }
  }
};

REGISTER_PREDICTOR("tournament", TournamentPredictor);
