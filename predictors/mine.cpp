// mine.cpp — Part B: your own predictor (perceptron, loop, TAGE-style, or a new idea).
//
// Keep ALL state in storage.h objects declared as members below (Register,
// Table, DirectMappedCache, SetAssocCache). No other member variables, statics,
// globals, containers, or heap allocation. Sizes are your choice; bpsim counts
// the bits and the total must stay within 64 Kbit (check with ./bpsim -s mine).
#include "predictor.h"

class MyPredictor : public BranchPredictor {
  // TODO: constants, e.g.  static constexpr unsigned INDEX_BITS = ...;
  // TODO: storage,   e.g.  Table counters_{1u << INDEX_BITS, 2, 1, Unsigned, "counters"};

  // mode0: sample mode - Select which predictor to use.
  // mode1: Low correlation - 1bit gshare
  // mode2: Medium Correlation - tournament predictor with local predictor and 1bit global Predictor
  // mode3: High Correlation - 5bit gshare

  // static constexpr unsigned INDEX_BITS = 14;
  static constexpr unsigned HIST_BITS = 8;
  static constexpr unsigned SAMPLE_BITS = 11;
  static constexpr unsigned SAMPLE_SIZE = 1024;
  static constexpr unsigned LOCAL_SIZE = 14000 ;
  static constexpr unsigned GLOBAL_SIZE = 16000 ;
  static constexpr unsigned TOTAL_LG_SIZE = 30000 ;

  // Table counters_l_{1u << (INDEX_BITS-1), 2, 1, Unsigned, "counters for local predictor"};
  // Table counters_g_{1u << INDEX_BITS, 2, 1, Unsigned, "counters for global predictor"};
  Table counters_l_{LOCAL_SIZE, 2, 1, Unsigned, "counters for local predictor"};
  Table counters_g_{GLOBAL_SIZE, 2, 1, Unsigned, "counters for global predictor"};
  Table counters_lh_{1u << 8, 8, 1, Unsigned, "counters for local history"}; 
  Table counters_s_{1u << 10, 2, 1, Unsigned, "counters for selector "}; 
  DirectMappedCache sampler_{1<<6,15,1,Unsigned,"Sampler"};

  Register bhr_{HIST_BITS, /*init=*/0, Unsigned, "history"};
  Register samplecount_{SAMPLE_BITS, /*init=*/0, Unsigned, "samples"};
  Register hits_{SAMPLE_BITS, /*init=*/0, Unsigned, "hits"};
  Register mode_{2, /*init=*/0, Unsigned, "mode"};

  //For gshare predictors both local and global counters will act as a single counter table.
  uint64_t gsget(uint64_t index) const {
    if (index < LOCAL_SIZE){
      return counters_l_.get(index);
    }
    return counters_g_.get(index - LOCAL_SIZE);
  }

  void gsinc(uint64_t index) {
    if (index < LOCAL_SIZE){
      counters_l_.inc(index);
    }
    else{
      counters_g_.inc(index - LOCAL_SIZE);
    }
  }

  void gsdec(uint64_t index) {
    if (index < LOCAL_SIZE)
      counters_l_.dec(index);
    else
      counters_g_.dec(index - LOCAL_SIZE);
  }

 public:
  bool predict(uint64_t pc) override {
    // TODO
    pc = pc>>3;
    uint64_t mode = mode_.get();
    if (mode == 0){// base two bit prediction
      return gsget((pc) % TOTAL_LG_SIZE) >= 2;
    }

    if (mode == 1){// gshare with 1 global history prediction
      return gsget((pc ^ (bhr_.get() & 1u)) % TOTAL_LG_SIZE) >= 2;
    }

    if (mode == 3) {// gshare with 5 global history prediction
      return gsget((pc ^ bhr_.get())% TOTAL_LG_SIZE) >= 2;
    }
    //tournament prediction 
    uint64_t lhr = counters_lh_.get(pc & ((1u<<8)-1));
    uint64_t index_l = (pc ^ lhr)% LOCAL_SIZE;
    uint64_t index_g = (pc ^ (bhr_.get() & 1u))% GLOBAL_SIZE;
    bool lpr = counters_l_.get(index_l) >= 2;
    bool gpr = counters_g_.get(index_g) >= 2;

    return (counters_s_.get(pc & ((1u<<10)-1)) <= 1) ? gpr : lpr;
  }

  void update(uint64_t pc, bool taken) override {
    // TODO
    pc = pc>>3;
    uint64_t mode = mode_.get();

    if (mode == 0) {//base two bit counters update
      uint64_t index = (pc) % TOTAL_LG_SIZE;
      if (taken){
        gsinc(index);
      }
      else{
        gsdec(index);
      }
    } else if (mode == 1) {//1bit gshare
      uint64_t index = (pc ^ (bhr_.get() & 1u))% TOTAL_LG_SIZE;
      if (taken) {
        gsinc(index);
       }
      else {
        gsdec(index);
      }
    } else if (mode == 3) {//5bit gshare
      uint64_t index = (pc ^ bhr_.get())% TOTAL_LG_SIZE;
      if (taken){
        gsinc(index);
      }
      else{
        gsdec(index);
      }
    } else {
      uint64_t lhr = counters_lh_.get((pc & ((1u<<8)-1)));
      uint64_t index_l = (pc ^ lhr)% LOCAL_SIZE;
      uint64_t index_g = (pc ^ (bhr_.get() & 1u))% GLOBAL_SIZE;
      uint64_t index_s = pc & ((1u<<10)-1);
      bool lpr = counters_l_.get(index_l) >= 2;
      bool gpr = counters_g_.get(index_g) >= 2;
      //update counters
      if (taken) {
        counters_l_.inc(index_l);
        counters_g_.inc(index_g);
        counters_lh_.set((pc & ((1u<<8)-1)), ((lhr << 1) | 1u) & ((1u<<8)-1));
      } else {
        counters_l_.dec(index_l);
        counters_g_.dec(index_g);
        counters_lh_.set((pc & ((1u<<8)-1)), ((lhr << 1) | 0) & ((1u<<8)-1));
      }

      //selector update
      if (lpr != gpr) {
        if (gpr == taken){
          counters_s_.dec(index_s);
        }
        else{
          counters_s_.inc(index_s);
        }
      }
    }

    if(taken){
      bhr_.shiftIn(1);
    }else{
      bhr_.shiftIn(0);
    }

    // Sampling to select predictor

    if (mode == 0) {
      uint64_t index_sa = pc & ((1<<6)-1);
      uint64_t tag = pc >> 6;

      if (sampler_.hit(index_sa, tag)){
        hits_.inc();
      }
      else{
        sampler_.insert(index_sa, tag, 0);
      }
      samplecount_.inc();
      if (samplecount_.get() == SAMPLE_SIZE) {
        uint64_t hits = hits_.get();
        if (hits >= 100){
          mode_.set(3); 
        }
        else if (hits >= 10){
          mode_.set(2); 
        }
        else{
          mode_.set(1); 
        }
        //std::printf("trace %lld",mode_.get());
      }
    }

  }
};

REGISTER_PREDICTOR("mine", MyPredictor);
