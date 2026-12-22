拆解注释 03：NFA、BitState、DFA 与 OnePass 执行引擎

本篇围绕 RE2 标签 `2026-12-08` 的四个执行引擎：`re2/nfa.cc` 的线程模拟、`re2/bitstate.cc` 的位图回溯、`re2/dfa.cc` 的状态缓存与预算、`re2/onepass.cc` 的单遍匹配，节选 22 处上游源码并逐段说明。所有行号均对应固定提交 `bacc11854a14cb9dc628f95a489c611a15268431`（标签 `2026-12-08`，提交日期 2026-12-07）的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 RE2、Abseil 或任何依赖，未运行任何匹配、DFA 构建或测试，结论未执行、未实测。

## 一、NFA 线程模拟

### 1. NFA 类、线程队列与显式栈

原文件 `re2/nfa.cc` L49-132：
```cpp
class NFA {
 public:
  NFA(Prog* prog);
  ~NFA();

  // Searches for a matching string.
  //   * If anchored is true, only considers matches starting at offset.
  //     Otherwise finds lefmost match at or after offset.
  //   * If longest is true, returns the longest match starting
  //     at the chosen start point.  Otherwise returns the so-called
  //     left-biased match, the one traditional backtracking engines
  //     (like Perl and PCRE) find.
  // Records submatch boundaries in submatch[1..nsubmatch-1].
  // Submatch[0] is the entire match.  When there is a choice in
  // which text matches each subexpression, the submatch boundaries
  // are chosen to match what a backtracking implementation would choose.
  bool Search(absl::string_view text, absl::string_view context, bool anchored,
              bool longest, absl::string_view* submatch, int nsubmatch);

 private:
  struct Thread {
    union {
      int ref;
      Thread* next;  // when on free list
    };
    const char** capture;
  };

  // State for explicit stack in AddToThreadq.
  struct AddState {
    int id;     // Inst to process
    Thread* t;  // if not null, set t0 = t before processing id
  };

  // Threadq is a list of threads.  The list is sorted by the order
  // in which Perl would explore that particular state -- the earlier
  // choices appear earlier in the list.
  typedef SparseArray<Thread*> Threadq;

  inline Thread* AllocThread();
  inline Thread* Incref(Thread* t);
  inline void Decref(Thread* t);

  // Follows all empty arrows from id0 and enqueues all the states reached.
  // Enqueues only the ByteRange instructions that match byte c.
  // context is used (with p) for evaluating empty-width specials.
  // p is the current input position, and t0 is the current thread.
  void AddToThreadq(Threadq* q, int id0, int c, absl::string_view context,
                    const char* p, Thread* t0);

  // Run runq on byte c, appending new states to nextq.
  // Updates matched_ and match_ as new, better matches are found.
  // context is used (with p) for evaluating empty-width specials.
  // p is the position of byte c in the input string for AddToThreadq;
  // p-1 will be used when processing Match instructions.
  // Frees all the threads on runq.
  // If there is a shortcut to the end, returns that shortcut.
  int Step(Threadq* runq, Threadq* nextq, int c, absl::string_view context,
           const char* p);

  // Returns text version of capture information, for debugging.
  std::string FormatCapture(const char** capture);

  void CopyCapture(const char** dst, const char** src) {
    memmove(dst, src, ncapture_*sizeof src[0]);
  }

  Prog* prog_;                // underlying program
  int start_;                 // start instruction in program
  int ncapture_;              // number of submatches to track
  bool longest_;              // whether searching for longest match
  bool endmatch_;             // whether match must end at text.end()
  const char* btext_;         // beginning of text (for FormatSubmatch)
  const char* etext_;         // end of text (for endmatch_)
  Threadq q0_, q1_;           // pre-allocated for Search.
  PODArray<AddState> stack_;  // pre-allocated for AddToThreadq
  std::deque<Thread> arena_;  // thread arena
  Thread* freelist_;          // thread freelist
  const char** match_;        // best match so far
  bool matched_;              // any match so far?

  NFA(const NFA&) = delete;
  NFA& operator=(const NFA&) = delete;
};
```

类注释说明 `Search` 的两种模式：`anchored` 为真只考虑从偏移处开始的匹配，否则寻找最靠左的匹配；`longest` 为假时返回传统回溯引擎的左偏匹配，为真时返回最长匹配，子匹配边界尽量模拟回溯实现的选择。`Thread` 是带引用计数的捕获数组指针；`AddState` 用 `{id, t}` 表示待处理指令以及切换线程前的旧线程，用于在显式栈上模拟 `AddToThreadq` 的递归；`Threadq` 定义为 `SparseArray<Thread*>`，按 Perl 会探索的顺序排列线程。成员包含两个预分配队列 `q0_`/`q1_`、预分配栈 `stack_`、线程 arena 与 freelist、当前最佳匹配 `match_` 与标志 `matched_`。

### 2. AddToThreadq 的栈与去重占位

原文件 `re2/nfa.cc` L196-245：
```cpp
void NFA::AddToThreadq(Threadq* q, int id0, int c, absl::string_view context,
                       const char* p, Thread* t0) {
  if (id0 == 0)
    return;

  // Use stack_ to hold our stack of instructions yet to process.
  // It was preallocated as follows:
  //   two entries per Capture;
  //   one entry per EmptyWidth; and
  //   one entry per Nop.
  // This reflects the maximum number of stack pushes that each can
  // perform. (Each instruction can be processed at most once.)
  AddState* stk = stack_.data();
  int nstk = 0;

  stk[nstk++] = {id0, NULL};
  while (nstk > 0) {
    ABSL_DCHECK_LE(nstk, stack_.size());
    AddState a = stk[--nstk];

  Loop:
    if (a.t != NULL) {
      // t0 was a thread that we allocated and copied in order to
      // record the capture, so we must now decref it.
      Decref(t0);
      t0 = a.t;
    }

    int id = a.id;
    if (id == 0)
      continue;
    if (q->has_index(id)) {
      if (ExtraDebug)
        absl::FPrintF(stderr, "  [%d%s]\n", id, FormatCapture(t0->capture));
      continue;
    }

    // Create entry in q no matter what.  We might fill it in below,
    // or we might not.  Even if not, it is necessary to have it,
    // so that we don't revisit id0 during the recursion.
    q->set_new(id, NULL);
    Thread** tp = &q->get_existing(id);
    int j;
    Thread* t;
    Prog::Inst* ip = prog_->inst(id);
    switch (ip->opcode()) {
    default:
      ABSL_LOG(DFATAL) << "unhandled " << ip->opcode() << " in AddToThreadq";
      break;

```

`AddToThreadq` 忽略入口 0，使用成员 `stack_` 作为显式栈；源码注释写明它按“两个条目/每个 Capture、一个/EmptyWidth、一个/Nop”预分配，对应每种指令最多产生的压栈次数。循环弹出 `AddState`，若携带新线程 `a.t` 则先 `Decref(t0)` 再切换；`id==0` 跳过；若目标队列已含 `id` 则直接跳过，否则先 `q->set_new(id, NULL)` 占位，注释强调即使后面不填线程也必须占位，以免在递归过程中重复访问同一 `id`。随后按操作码分派，当前片段展示到 `kInstFail` 直接丢弃，`q` 与 `Program*` 的指令指针也已取好。

### 3. ByteRange、Match 与 EmptyWidth 的出边

原文件 `re2/nfa.cc` L290-323：
```cpp
      *tp = t;
      if (ExtraDebug)
        absl::FPrintF(stderr, " + %d%s\n", id, FormatCapture(t0->capture));

      if (ip->hint() == 0)
        break;
      a = {id+ip->hint(), NULL};
      goto Loop;

    case kInstMatch:
      // Save state; will pick up at next byte.
      t = Incref(t0);
      *tp = t;
      if (ExtraDebug)
        absl::FPrintF(stderr, " ! %d%s\n", id, FormatCapture(t0->capture));

    Next:
      if (ip->last())
        break;
      a = {id+1, NULL};
      goto Loop;

    case kInstEmptyWidth:
      if (!ip->last())
        stk[nstk++] = {id+1, NULL};

      // Continue on if we have all the right flag bits.
      if (ip->empty() & ~Prog::EmptyFlags(context, p))
        break;
      a = {ip->out(), NULL};
      goto Loop;
    }
  }
}
```

这一段继续 `AddToThreadq` 的分派：`kInstByteRange` 命中后把线程保存到当前队列槽；若指令带 `hint()` 则把 `{id+ip->hint(), NULL}` 压回栈，用于在后续位置尝试备用出边；`kInstMatch` 保存线程并跳转到 `Next`，在 `last()` 未置位时继续处理 `id+1`；`Next` 标签把同列表下一条指令按顺序压栈或继续，因此一个列表内的指令按扁平顺序被遍历。`kInstEmptyWidth` 先检查是否还有后续指令，再调用 `Prog::EmptyFlags(context, p)`，若指令要求的空宽位未被满足则不再沿 `out` 前进，否则把 `{ip->out(), NULL}` 设为下一条。

### 4. Step 的两套匹配策略

原文件 `re2/nfa.cc` L332-431：
```cpp
int NFA::Step(Threadq* runq, Threadq* nextq, int c, absl::string_view context,
              const char* p) {
  nextq->clear();

  for (Threadq::iterator i = runq->begin(); i != runq->end(); ++i) {
    Thread* t = i->value();
    if (t == NULL)
      continue;

    if (longest_) {
      // Can skip any threads started after our current best match.
      if (matched_ && match_[0] < t->capture[0]) {
        Decref(t);
        continue;
      }
    }

    int id = i->index();
    Prog::Inst* ip = prog_->inst(id);

    switch (ip->opcode()) {
      default:
        // Should only see the values handled below.
        ABSL_LOG(DFATAL) << "Unhandled " << ip->opcode() << " in step";
        break;

      case kInstByteRange:
        AddToThreadq(nextq, ip->out(), c, context, p, t);
        break;

      case kInstAltMatch:
        if (i != runq->begin())
          break;
        // The match is ours if we want it.
        if (ip->greedy(prog_) || longest_) {
          CopyCapture(match_, t->capture);
          matched_ = true;

          Decref(t);
          for (++i; i != runq->end(); ++i) {
            if (i->value() != NULL)
              Decref(i->value());
          }
          runq->clear();
          if (ip->greedy(prog_))
            return ip->out1();
          return ip->out();
        }
        break;

      case kInstMatch: {
        // Avoid invoking undefined behavior (arithmetic on a null pointer)
        // by storing p instead of p-1. (What would the latter even mean?!)
        // This complements the special case in NFA::Search().
        if (p == NULL) {
          CopyCapture(match_, t->capture);
          match_[1] = p;
          matched_ = true;
          break;
        }

        if (endmatch_ && p-1 != etext_)
          break;

        if (longest_) {
          // Leftmost-longest mode: save this match only if
          // it is either farther to the left or at the same
          // point but longer than an existing match.
          if (!matched_ || t->capture[0] < match_[0] ||
              (t->capture[0] == match_[0] && p-1 > match_[1])) {
            CopyCapture(match_, t->capture);
            match_[1] = p-1;
            matched_ = true;
          }
        } else {
          // Leftmost-biased mode: this match is by definition
          // better than what we've already found (see next line).
          CopyCapture(match_, t->capture);
          match_[1] = p-1;
          matched_ = true;

          // Cut off the threads that can only find matches
          // worse than the one we just found: don't run the
          // rest of the current Threadq.
          Decref(t);
          for (++i; i != runq->end(); ++i) {
            if (i->value() != NULL)
              Decref(i->value());
          }
          runq->clear();
          return 0;
        }
        break;
      }
    }
    Decref(t);
  }
  runq->clear();
  return 0;
}
```

`Step` 遍历当前 `runq`，先处理 `longest_` 优化：若已有匹配且当前线程起点在最佳匹配起点之后，直接 `Decref` 丢弃。`kInstByteRange` 把线程交给 `AddToThreadq(nextq, ip->out(), c, ...)`；`kInstAltMatch` 只在队列首项生效，若其贪婪方向成立或处于最长模式，就复制捕获、清空并释放后续线程，然后返回用于短路的出边编号；`kInstMatch` 用 `p-1` 作为匹配终点，先处理 `endmatch_` 限制，再按最长模式比较起点与终点、或按左偏模式直接接受当前匹配并清空队列后返回 0。`p==NULL` 的情况被单独处理以避免空指针算术，匹配终点写成 `p`。末尾释放每个线程并清空 `runq`。

### 5. Search 的参数检查与上下文约束

原文件 `re2/nfa.cc` L449-492：
```cpp
bool NFA::Search(absl::string_view text, absl::string_view context,
                 bool anchored, bool longest, absl::string_view* submatch,
                 int nsubmatch) {
  if (start_ == 0)
    return false;

  if (context.data() == NULL)
    context = text;

  // Sanity check: make sure that text lies within context.
  if (BeginPtr(text) < BeginPtr(context) || EndPtr(text) > EndPtr(context)) {
    ABSL_LOG(DFATAL) << "context does not contain text";
    return false;
  }

  if (prog_->anchor_start() && BeginPtr(context) != BeginPtr(text))
    return false;
  if (prog_->anchor_end() && EndPtr(context) != EndPtr(text))
    return false;
  anchored |= prog_->anchor_start();
  if (prog_->anchor_end()) {
    longest = true;
    endmatch_ = true;
  }

  if (nsubmatch < 0) {
    ABSL_LOG(DFATAL) << "Bad args: nsubmatch=" << nsubmatch;
    return false;
  }

  // Save search parameters.
  ncapture_ = 2*nsubmatch;
  longest_ = longest;

  if (nsubmatch == 0) {
    // We need to maintain match[0], both to distinguish the
    // longest match (if longest is true) and also to tell
    // whether we've seen any matches at all.
    ncapture_ = 2;
  }

  match_ = new const char*[ncapture_];
  memset(match_, 0, ncapture_*sizeof match_[0]);
  matched_ = false;
```

`NFA::Search` 在 `start_==0` 时直接无匹配；`context` 为空时退化为 `text`；检查 `text` 必须完全落在 `context` 内，否则 `DFATAL` 并返回 false；若程序有起始锚点而 `context` 起点不等于 `text` 起点，或程序有结束锚点而两者终点不等，立即返回 false。否则把程序的锚点并入局部 `anchored`，结束锚点会强制 `longest=true` 与 `endmatch_=true`。`nsubmatch < 0` 记录 `DFATAL`；随后设置 `ncapture_ = 2*nsubmatch`，当调用者不关心子匹配时仍保留 2 个指针以维护 `match[0]`。最后按 `ncapture_` 分配并清零当前最佳匹配数组，重置 `matched_`。

### 6. Search 主循环、线程启动与前缀加速

原文件 `re2/nfa.cc` L530-610：
```cpp
    // This is a no-op the first time around the loop because runq is empty.
    int id = Step(runq, nextq, p < etext_ ? p[0] & 0xFF : -1, context, p);
    ABSL_DCHECK_EQ(runq->size(), 0);
    using std::swap;
    swap(nextq, runq);
    nextq->clear();
    if (id != 0) {
      // We're done: full match ahead.
      p = etext_;
      for (;;) {
        Prog::Inst* ip = prog_->inst(id);
        switch (ip->opcode()) {
          default:
            ABSL_LOG(DFATAL) << "Unexpected opcode in short circuit: "
                             << ip->opcode();
            break;

          case kInstCapture:
            if (ip->cap() < ncapture_)
              match_[ip->cap()] = p;
            id = ip->out();
            continue;

          case kInstNop:
            id = ip->out();
            continue;

          case kInstMatch:
            match_[1] = p;
            matched_ = true;
            break;
        }
        break;
      }
      break;
    }

    if (p > etext_)
      break;

    // Start a new thread if there have not been any matches.
    // (No point in starting a new thread if there have been
    // matches, since it would be to the right of the match
    // we already found.)
    if (!matched_ && (!anchored || p == text.data())) {
      // Try to use prefix accel (e.g. memchr) to skip ahead.
      // The search must be unanchored and there must be zero
      // possible matches already.
      if (!anchored && runq->size() == 0 &&
          p < etext_ && prog_->can_prefix_accel()) {
        p = reinterpret_cast<const char*>(prog_->PrefixAccel(p, etext_ - p));
        if (p == NULL)
          p = etext_;
      }

      Thread* t = AllocThread();
      CopyCapture(t->capture, match_);
      t->capture[0] = p;
      AddToThreadq(runq, start_, p < etext_ ? p[0] & 0xFF : -1, context, p,
                   t);
      Decref(t);
    }

    // If all the threads have died, stop early.
    if (runq->size() == 0) {
      if (ExtraDebug)
        absl::FPrintF(stderr, "dead\n");
      break;
    }

    // Avoid invoking undefined behavior (arithmetic on a null pointer)
    // by simply not continuing the loop.
    // This complements the special case in NFA::Step().
    if (p == NULL) {
      (void) Step(runq, nextq, -1, context, p);
      ABSL_DCHECK_EQ(runq->size(), 0);
      using std::swap;
      swap(nextq, runq);
      nextq->clear();
      break;
    }
```

循环先对当前字节调用 `Step` 并交换 `runq`/`nextq`，若返回值非 0 表示找到直达末尾的短路，沿 Capture/Nop/Match 链填充捕获终点并结束。若 `p` 已越过文本末尾则退出。只要还没有找到匹配，且搜索未锚定或位于文本起点，就分配新线程、复制当前 `match_` 并把起点设为 `p`，再从 `start_` 调用 `AddToThreadq`；在未锚定、当前队列为空且有前缀加速时，会调用 `PrefixAccel` 把 `p` 直接跳到下一个可能起点，找不到就把 `p` 设为文本末尾。若所有线程都死亡则提前结束；`p==NULL` 时单独调用一次 `Step(..., -1, ...)` 后退出，避免对空指针做算术。

## 二、BitState 位图回溯

### 7. 位图回溯的设计声明

原文件 `re2/bitstate.cc` L7-18：
```cpp
// Prog::SearchBitState is a regular expression search with submatch
// tracking for small regular expressions and texts.  Similarly to
// testing/backtrack.cc, it allocates a bitmap with (count of
// lists) * (length of text) bits to make sure it never explores the
// same (instruction list, character position) multiple times.  This
// limits the search to run in time linear in the length of the text.
//
// Unlike testing/backtrack.cc, SearchBitState is not recursive
// on the text.
//
// SearchBitState is a fast replacement for the NFA code on small
// regexps and texts when SearchOnePass cannot be used.
```

文件头注释说明 `Prog::SearchBitState` 面向小正则和小文本，带子匹配跟踪；与测试目录的 `backtrack.cc` 类似，它分配大小为“列表数 × 文本长度”位的位图，确保不会对同一 `(指令列表, 字符位置)` 对重复探索，从而使搜索时间与文本长度成线性。与 `backtrack.cc` 不同，`SearchBitState` 对文本不是递归的。注释还定位它的角色：当 `SearchOnePass` 不能使用时，它是小正则与小文本上对 NFA 的快速替代。这里“列表”来自扁平化 `Flatten` 得到的 `list_count_` 与 `list_heads_`。

### 8. ShouldVisit 索引与 Push 的游程合并

原文件 `re2/bitstate.cc` L90-139：
```cpp
// If so, remember that it was visited so that the next time,
// we don't repeat the visit.
// We pass text and visited to this as a static method so that the
// caller can do those loads once instead of this code dereferencing
// them multiple times.
bool BitState::ShouldVisit(absl::string_view text, uint64_t* visited, uint16_t list_id, const char* p) {
  int n = list_id * static_cast<int>(text.size()+1) +
          static_cast<int>(p-text.data());
  if (visited[n/kVisitedBits] & (uint64_t{1} << (n & (kVisitedBits-1))))
    return false;
  visited[n/kVisitedBits] |= uint64_t{1} << (n & (kVisitedBits-1));
  return true;
}

// Grow the stack.
void BitState::GrowStack() {
  PODArray<Job> tmp(2*job_.size());
  memmove(tmp.data(), job_.data(), njob_*sizeof job_[0]);
  job_ = std::move(tmp);
}

// Push (id, p) onto the stack, growing it if necessary.
void BitState::Push(int id, const char* p) {
  if (njob_ >= job_.size()) {
    GrowStack();
    if (njob_ >= job_.size()) {
      ABSL_LOG(DFATAL) << "GrowStack() failed: "
                       << "njob_ = " << njob_ << ", "
                       << "job_.size() = " << job_.size();
      return;
    }
  }

  // If id < 0, it's undoing a Capture,
  // so we mustn't interfere with that.
  if (id >= 0 && njob_ > 0) {
    Job* top = &job_[njob_-1];
    if (id == top->id &&
        p == top->p + top->rle + 1 &&
        top->rle < std::numeric_limits<int>::max()) {
      ++top->rle;
      return;
    }
  }

  Job* top = &job_[njob_++];
  top->id = id;
  top->rle = 0;
  top->p = p;
}
```

`ShouldVisit` 以 `list_id * (text.size()+1) + (p - text.data())` 作为位编号，在 `visited` 位图中检查并设置对应位；位图按 64 位字存储，所以用 `n/64` 与 `1<<(n&63)` 定位。`Push` 在栈满时把容量翻倍，扩容失败只记 `DFATAL` 并返回；当 `id >= 0`、栈非空且新任务与栈顶同 `id`、位置恰好是栈顶 `p + rle + 1`、且 `rle` 未到 `INT_MAX` 时，只递增 `rle` 完成游程合并，避免对连续相同指令重复压栈；负 `id` 表示撤销捕获，源码规定不能参与合并。新任务才写入 `njob_` 位置的 `Job{id, rle=0, p}`。

### 9. TrySearch 的字节匹配与捕获撤销

原文件 `re2/bitstate.cc` L200-247：
```cpp
      case kInstByteRange: {
        int c = -1;
        if (p < end)
          c = *p & 0xFF;
        if (!ip->Matches(c))
          goto Next;

        if (ip->hint() != 0)
          Push(id+ip->hint(), p);  // try the next when we're done
        id = ip->out();
        p++;
        goto CheckAndLoop;
      }

      case kInstCapture:
        if (!ip->last())
          Push(id+1, p);  // try the next when we're done

        if (0 <= ip->cap() && ip->cap() < cap_.size()) {
          // Capture p to register, but save old value first.
          Push(-id, cap_[ip->cap()]);  // undo when we're done
          cap_[ip->cap()] = p;
        }

        id = ip->out();
        goto CheckAndLoop;

      case kInstEmptyWidth:
        if (ip->empty() & ~Prog::EmptyFlags(context_, p))
          goto Next;

        if (!ip->last())
          Push(id+1, p);  // try the next when we're done
        id = ip->out();
        goto CheckAndLoop;

      case kInstNop:
        if (!ip->last())
          Push(id+1, p);  // try the next when we're done
        id = ip->out();

      CheckAndLoop:
        // Sanity check: id is the head of its list, which must
        // be the case if id-1 is the last of *its* list. :)
        ABSL_DCHECK(id == 0 || prog_->inst(id-1)->last());
        if (ShouldVisit(text_, visited, list_heads[id], p))
          goto Loop;
        break;
```

`kInstByteRange` 读取当前字节 `c`（越界时为 -1），调用 `Matches(c)` 失败则跳到 `Next`；若指令带 `hint`，先把 `id+hint` 压栈作为稍后要尝试的备用分支，再沿 `out` 前进并 `p++`。`kInstCapture` 在列表未结束时把 `id+1` 压栈，若捕获编号在 `cap_` 范围内，先压入 `-id` 作为撤销任务并用 `cap_[cap] = p` 记录旧位置。`kInstEmptyWidth` 用 `Prog::EmptyFlags` 判定条件，`kInstNop` 直接沿 `out` 前进；两者在需要时都会压入 `id+1`。`CheckAndLoop` 用 `list_heads[id]` 作为列表编号调用 `ShouldVisit`，并断言 `id==0` 或前一条指令已是 `last`，保证此处进入的是列表头。

### 10. BitState 搜索分配与线性声明

原文件 `re2/bitstate.cc` L295-360：
```cpp
bool BitState::Search(absl::string_view text, absl::string_view context,
                      bool anchored, bool longest, absl::string_view* submatch,
                      int nsubmatch) {
  // Search parameters.
  text_ = text;
  context_ = context;
  if (context_.data() == NULL)
    context_ = text;
  if (prog_->anchor_start() && BeginPtr(context_) != BeginPtr(text))
    return false;
  if (prog_->anchor_end() && EndPtr(context_) != EndPtr(text))
    return false;
  anchored_ = anchored || prog_->anchor_start();
  longest_ = longest || prog_->anchor_end();
  endmatch_ = prog_->anchor_end();
  submatch_ = submatch;
  nsubmatch_ = nsubmatch;
  for (int i = 0; i < nsubmatch_; i++)
    submatch_[i] = absl::string_view();

  // Allocate scratch space.
  int nvisited = prog_->list_count() * static_cast<int>(text.size()+1);
  nvisited = (nvisited + kVisitedBits-1) / kVisitedBits;
  visited_ = PODArray<uint64_t>(nvisited);
  memset(visited_.data(), 0, nvisited*sizeof visited_[0]);

  int ncap = 2*nsubmatch;
  if (ncap < 2)
    ncap = 2;
  cap_ = PODArray<const char*>(ncap);
  memset(cap_.data(), 0, ncap*sizeof cap_[0]);

  // When sizeof(Job) == 16, we start with a nice round 1KiB. :)
  job_ = PODArray<Job>(64);

  // Anchored search must start at text.begin().
  if (anchored_) {
    cap_[0] = text.data();
    return TrySearch(prog_->start(), text.data());
  }

  // Unanchored search, starting from each possible text position.
  // Notice that we have to try the empty string at the end of
  // the text, so the loop condition is p <= text.end(), not p < text.end().
  // This looks like it's quadratic in the size of the text,
  // but we are not clearing visited_ between calls to TrySearch,
  // so no work is duplicated and it ends up still being linear.
  const char* etext = text.data() + text.size();
  for (const char* p = text.data(); p <= etext; p++) {
    // Try to use prefix accel (e.g. memchr) to skip ahead.
    if (p < etext && prog_->can_prefix_accel()) {
      p = reinterpret_cast<const char*>(prog_->PrefixAccel(p, etext - p));
      if (p == NULL)
        p = etext;
    }

    cap_[0] = p;
    if (TrySearch(prog_->start(), p))  // Match must be leftmost; done.
      return true;
    // Avoid invoking undefined behavior (arithmetic on a null pointer)
    // by simply not continuing the loop.
    if (p == NULL)
      break;
  }
  return false;
}
```

`Search` 保存文本与上下文、处理起止锚点、初始化 `submatch_` 为空，随后计算 `nvisited = list_count * (text.size()+1)` 个字并分配清零的 `visited_`，按至少两个指针分配并清零 `cap_`，初始任务栈为 64 项。锚定搜索只把 `cap_[0]` 设为起点并调用一次 `TrySearch`；非锚定搜索从 `p = text.data()` 到 `p <= etext` 逐个起点尝试，包含文本末尾的空串位置，循环内可用 `PrefixAccel` 跳过不可能起点。源码注释专门解释：这看起来像文本长度的平方，但两次 `TrySearch` 之间不清空 `visited_`，所以不会重复工作，整体仍是线性。`p==NULL` 时提前跳出，避免空指针算术。

## 三、DFA 状态缓存与预算

### 11. DFA 构造时的内存扣减与最小状态数

原文件 `re2/dfa.cc` L420-467：
```cpp
DFA::DFA(Prog* prog, Prog::MatchKind kind, int64_t max_mem)
  : prog_(prog),
    kind_(kind),
    init_failed_(false),
    q0_(NULL),
    q1_(NULL),
    mem_budget_(max_mem) {
  if (ExtraDebug)
    absl::FPrintF(stderr, "\nkind %d\n%s\n", kind_, prog_->DumpUnanchored());
  int nmark = 0;
  if (kind_ == Prog::kLongestMatch)
    nmark = prog_->size();
  // See DFA::AddToQueue() for why this is so.
  int nstack = prog_->inst_count(kInstCapture) +
               prog_->inst_count(kInstEmptyWidth) +
               prog_->inst_count(kInstNop) +
               nmark + 1;  // + 1 for start inst

  // Account for space needed for DFA, q0, q1, stack.
  mem_budget_ -= sizeof(DFA);
  mem_budget_ -= (prog_->size() + nmark) *
                 (sizeof(int)+sizeof(int)) * 2;  // q0, q1
  mem_budget_ -= nstack * sizeof(int);  // stack
  if (mem_budget_ < 0) {
    init_failed_ = true;
    return;
  }

  state_budget_ = mem_budget_;

  // Make sure there is a reasonable amount of working room left.
  // At minimum, the search requires room for two states in order
  // to limp along, restarting frequently.  We'll get better performance
  // if there is room for a larger number of states, say 20.
  // Note that a state stores list heads only, so we use the program
  // list count for the upper bound, not the program size.
  int nnext = prog_->bytemap_range() + 1;  // + 1 for kByteEndText slot
  int64_t one_state = sizeof(State) + nnext*sizeof(std::atomic<State*>) +
                      (prog_->list_count()+nmark)*sizeof(int);
  if (state_budget_ < 20*one_state) {
    init_failed_ = true;
    return;
  }

  q0_ = new Workq(prog_->size(), nmark);
  q1_ = new Workq(prog_->size(), nmark);
  stack_ = PODArray<int>(nstack);
}
```

`DFA::DFA` 初始化 `mem_budget_` 后，先为 `kLongestMatch` 设定需要为每个程序位置额外保存标记的 `nmark = prog_->size()`，并计算显式栈 `nstack` 大小：Capture、EmptyWidth、Nop 三种指令数之和加 `nmark` 再加 1。随后从预算中依次扣除 `sizeof(DFA)`、`q0`/`q1` 两个队列（按 `(size+nmark)*2*sizeof(int)`）与 `stack` 的 `int` 数组；若余额为负，置 `init_failed_` 返回。接着以 `state_budget_` 保存剩余额度，并估算 `one_state = sizeof(State) + (bytemap_range()+1)*sizeof(atomic<State*>) + (list_count+nmark)*sizeof(int)`；若余额连 20 个状态都容纳不下，同样标记初始化失败。注释解释至少两个状态才能勉强运行，二十个才比较从容。

### 12. CachedState 的状态字典与缓存开销

原文件 `re2/dfa.cc` L746-800：
```cpp
DFA::State* DFA::CachedState(int* inst, int ninst, uint32_t flag) {
  //mutex_.AssertHeld();

  // Look in the cache for a pre-existing state.
  // We have to initialise the struct like this because otherwise
  // MSVC will complain about the flexible array member. :(
  State state;
  state.inst_ = inst;
  state.ninst_ = ninst;
  state.flag_ = flag;
  StateSet::iterator it = state_cache_.find(&state);
  if (it != state_cache_.end()) {
    if (ExtraDebug)
      absl::FPrintF(stderr, " -cached-> %s\n", DumpState(*it));
    return *it;
  }

  // Must have enough memory for new state.
  // In addition to what we're going to allocate,
  // the state cache hash table seems to incur about 18 bytes per
  // State*. Worst case for non-small sets is it being half full, where each
  // value present takes up 1 byte hash sample plus the pointer itself.
  const int kStateCacheOverhead = 18;
  int nnext = prog_->bytemap_range() + 1;  // + 1 for kByteEndText slot
  int mem = sizeof(State) + nnext*sizeof(std::atomic<State*>);
  int instmem = ninst*sizeof(int);
  if (mem_budget_ < mem + instmem + kStateCacheOverhead) {
    mem_budget_ = -1;
    return NULL;
  }
  mem_budget_ -= mem + instmem + kStateCacheOverhead;

  // Allocate new state along with room for next_ and inst_.
  // inst_ is stored separately since it's colder; this also
  // means that the States for a given DFA are the same size
  // class, so the allocator can hopefully pack them better.
  char* space = std::allocator<char>().allocate(mem);
  State* s = new (space) State;
  (void) new (s->next_) std::atomic<State*>[nnext];
  // Work around a unfortunate bug in older versions of libstdc++.
  // (https://gcc.gnu.org/bugzilla/show_bug.cgi?id=64658)
  for (int i = 0; i < nnext; i++)
    (void) new (s->next_ + i) std::atomic<State*>(NULL);
  s->inst_ = std::allocator<int>().allocate(ninst);
  (void) new (s->inst_) int[ninst];
  memmove(s->inst_, inst, instmem);
  s->ninst_ = ninst;
  s->flag_ = flag;
  if (ExtraDebug)
    absl::FPrintF(stderr, " -> %s\n", DumpState(s));

  // Put state in cache and return it.
  state_cache_.insert(s);
  return s;
}
```

`CachedState` 用当前的指令集合与标志构造临时 `State`，在 `state_cache_` 中查找；命中就直接返回。未命中时进行预算检查：源码按每个 `State*` 估算 18 字节哈希表开销 `kStateCacheOverhead`，再加上 `sizeof(State)`、`(bytemap_range()+1)` 个原子后续指针以及 `ninst*sizeof(int)` 的指令数组；如果 `mem_budget_` 不足，就把 `mem_budget_` 置为 -1 并返回 `NULL` 作为“内存耗尽”信号。足够时扣减预算，用 `allocator<char>` 分配状态内存并用 placement new 初始化原子指针，再单独分配 `inst_` 拷贝指令数组，最后插入 `state_cache_`。预算耗尽的 `-1` 会被上层识别并触发重置缓存或回退。

### 13. InlinedSearchLoop 起点状态与前缀加速

原文件 `re2/dfa.cc` L1348-1400：
```cpp
inline bool DFA::InlinedSearchLoop(SearchParams* params) {
  State* start = params->start;
  const uint8_t* bp = BytePtr(params->text.data());  // start of text
  const uint8_t* p = bp;                             // text scanning point
  const uint8_t* ep = BytePtr(params->text.data() +
                              params->text.size());  // end of text
  const uint8_t* resetp = NULL;                      // p at last cache reset
  if (!run_forward) {
    using std::swap;
    swap(p, ep);
  }

  const uint8_t* bytemap = prog_->bytemap();
  const uint8_t* lastmatch = NULL;   // most recent matching position in text
  bool matched = false;

  State* s = start;
  if (ExtraDebug)
    absl::FPrintF(stderr, "@stx: %s\n", DumpState(s));

  if (s->IsMatch()) {
    matched = true;
    lastmatch = p;
    if (ExtraDebug)
      absl::FPrintF(stderr, "match @stx! [%s]\n", DumpState(s));
    if (params->matches != NULL) {
      for (int i = s->ninst_ - 1; i >= 0; i--) {
        int id = s->inst_[i];
        if (id == MatchSep)
          break;
        params->matches->insert(id);
      }
    }
    if (want_earliest_match) {
      params->ep = reinterpret_cast<const char*>(lastmatch);
      return true;
    }
  }

  while (p != ep) {
    if (ExtraDebug)
      absl::FPrintF(stderr, "@%d: %s\n", p - bp, DumpState(s));

    if (can_prefix_accel && s == start) {
      // In start state, only way out is to find the prefix,
      // so we use prefix accel (e.g. memchr) to skip ahead.
      // If not found, we can skip to the end of the string.
      p = BytePtr(prog_->PrefixAccel(p, ep - p));
      if (p == NULL) {
        p = ep;
        break;
      }
    }
```

`InlinedSearchLoop` 根据 `run_forward` 决定扫描方向，初始化当前状态 `s = start`。若起始状态本身就是匹配状态，则记录 `matched` 与 `lastmatch`，当调用者传入 `matches` 集合时把状态里的匹配编号从后往前插入直到遇到分隔标记，并在只关心是否存在匹配（`want_earliest_match`）时直接返回 true。主循环在每一步检查 `can_prefix_accel && s == start`：在起始状态只有找到前缀才可能离开，因此调用 `prog_->PrefixAccel(p, ep-p)` 直接跳到下一个可能位置；返回空指针时把 `p` 设为末尾并退出循环。这个分支只对仍然停留在起始状态的扫描生效，一旦进入其它状态就不再尝试前缀跳过。

### 14. 状态缺失、DFA 失败判定与回退阈值

原文件 `re2/dfa.cc` L1426-1446：
```cpp
    State* ns = s->next_[bytemap[c]].load(std::memory_order_acquire);
    if (ns == NULL) {
      ns = RunStateOnByteUnlocked(s, c);
      if (ns == NULL) {
        // After we reset the cache, we hold cache_mutex exclusively,
        // so if resetp != NULL, it means we filled the DFA state
        // cache with this search alone (without any other threads).
        // Benchmarks show that doing a state computation on every
        // byte runs at about 0.2 MB/s, while the NFA (nfa.cc) can do the
        // same at about 2 MB/s.  Unless we're processing an average
        // of 10 bytes per state computation, fail so that RE2 can
        // fall back to the NFA.  However, RE2::Set cannot fall back,
        // so we just have to keep on keeping on in that case.
        if (dfa_should_bail_when_slow && resetp != NULL &&
            static_cast<size_t>(p - resetp) < 10*state_cache_.size() &&
            kind_ != Prog::kManyMatch) {
          params->failed = true;
          return false;
        }
        resetp = p;

```

循环从 `s->next_[bytemap[c]]` 以 acquire 语义读取下一状态；若为 `NULL` 则调用 `RunStateOnByteUnlocked` 计算。返回仍为 `NULL` 说明本次计算耗尽预算。注释把 `DeadState` 与 `NULL` 区分开：前者表示确定无匹配，后者表示尚未计算或计算时内存耗尽。此时如果开启 `dfa_should_bail_when_slow`、`resetp` 非空（表示在当前搜索独占缓存锁后重置过缓存）、自上次重置以来平均每计算一个状态所前进的字节数少于 `10*state_cache_.size()`，且匹配类型不是 `kManyMatch`，就令 `params->failed = true` 并返回 false。源码注释给出的基准是逐字节计算状态约 0.2 MB/s，而 NFA 约 2 MB/s，因此平均不足 10 字节/状态就让调用方回退到 NFA；但 `RE2::Set` 不能回退，所以 `kManyMatch` 被排除。

### 15. GetDFA 的预算切分

原文件 `re2/dfa.cc` L1801-1828：
```cpp
DFA* Prog::GetDFA(MatchKind kind) {
  // For a forward DFA, half the memory goes to each DFA.
  // However, if it is a "many match" DFA, then there is
  // no counterpart with which the memory must be shared.
  //
  // For a reverse DFA, all the memory goes to the
  // "longest match" DFA, because RE2 never does reverse
  // "first match" searches.
  if (kind == kFirstMatch) {
    absl::call_once(dfa_first_once_, [](Prog* prog) {
      prog->dfa_first_ = new DFA(prog, kFirstMatch, prog->dfa_mem_ / 2);
    }, this);
    return dfa_first_;
  } else if (kind == kManyMatch) {
    absl::call_once(dfa_first_once_, [](Prog* prog) {
      prog->dfa_first_ = new DFA(prog, kManyMatch, prog->dfa_mem_);
    }, this);
    return dfa_first_;
  } else {
    absl::call_once(dfa_longest_once_, [](Prog* prog) {
      if (!prog->reversed_)
        prog->dfa_longest_ = new DFA(prog, kLongestMatch, prog->dfa_mem_ / 2);
      else
        prog->dfa_longest_ = new DFA(prog, kLongestMatch, prog->dfa_mem_);
    }, this);
    return dfa_longest_;
  }
}
```

`Prog::GetDFA` 按匹配类型惰性创建 DFA 并缓存。源码注释说明正向 DFA 把一半内存分给 `first match`、一半分给 `longest match`，但 `many match` 没有共享对象，所以拿走全部 `dfa_mem_`；反向 DFA 只用于最长匹配，因为 RE2 不做反向的首匹配搜索，因此拿到全部预算。代码用 `absl::call_once` 分别构造 `dfa_first_` 与 `dfa_longest_`：`kFirstMatch` 传入 `dfa_mem_/2`，`kManyMatch` 传入 `dfa_mem_`；其余类型在正向程序上传入 `dfa_mem_/2`，在 `reversed_` 程序上传入全部。

### 16. SearchDFA 的锚点、匹配类型与结果回填

原文件 `re2/dfa.cc` L1844-1915：
```cpp
bool Prog::SearchDFA(absl::string_view text, absl::string_view context,
                     Anchor anchor, MatchKind kind, absl::string_view* match0,
                     bool* failed, SparseSet* matches) {
  *failed = false;

  if (context.data() == NULL)
    context = text;
  bool caret = anchor_start();
  bool dollar = anchor_end();
  if (reversed_) {
    using std::swap;
    swap(caret, dollar);
  }
  if (caret && BeginPtr(context) != BeginPtr(text))
    return false;
  if (dollar && EndPtr(context) != EndPtr(text))
    return false;

  // Handle full match by running an anchored longest match
  // and then checking if it covers all of text.
  bool anchored = anchor == kAnchored || anchor_start() || kind == kFullMatch;
  bool endmatch = false;
  if (kind == kManyMatch) {
    // This is split out in order to avoid clobbering kind.
  } else if (kind == kFullMatch || anchor_end()) {
    endmatch = true;
    kind = kLongestMatch;
  }

  // If the caller doesn't care where the match is (just whether one exists),
  // then we can stop at the very first match we find, the so-called
  // "earliest match".
  bool want_earliest_match = false;
  if (kind == kManyMatch) {
    // This is split out in order to avoid clobbering kind.
    if (matches == NULL) {
      want_earliest_match = true;
    }
  } else if (match0 == NULL && !endmatch) {
    want_earliest_match = true;
    kind = kLongestMatch;
  }

  DFA* dfa = GetDFA(kind);
  const char* ep;
  bool matched = dfa->Search(text, context, anchored,
                             want_earliest_match, !reversed_,
                             failed, &ep, matches);
  if (*failed) {
    hooks::GetDFASearchFailureHook()({
        // Nothing yet...
    });
    return false;
  }
  if (!matched)
    return false;
  if (endmatch && ep != (reversed_ ? text.data() : text.data() + text.size()))
    return false;

  // If caller cares, record the boundary of the match.
  // We only know where it ends, so use the boundary of text
  // as the beginning.
  if (match0) {
    if (reversed_)
      *match0 =
          absl::string_view(ep, static_cast<size_t>(text.data() + text.size() - ep));
    else
      *match0 =
          absl::string_view(text.data(), static_cast<size_t>(ep - text.data()));
  }
  return true;
}
```

`SearchDFA` 先把 `failed` 置为 false，若 `context` 为空则用 `text`；取出程序起止锚点，反向程序时交换二者，并检查锚点要求上下文与文本边界一致。内部把 `kFullMatch` 或带结束锚点的情况转成 `endmatch=true` 与 `kLongestMatch`；当调用者不关心匹配位置时设置 `want_earliest_match`。随后 `GetDFA(kind)` 并调用 `dfa->Search`，失败时触发 `GetDFASearchFailureHook` 并返回 false；若要求结束匹配但实际终点不等于文本端点则返回 false。最终按是否反向构造 `match0` 的区间并返回 true。注意 `match0` 只给出由 DFA 已知的一端与文本边界推导的区间，精确起点由调用方再跑反向 DFA 或 NFA 得出。

## 四、OnePass 单遍引擎

### 17. OnePass 的定义与例子

原文件 `re2/onepass.cc` L7-51：
```cpp
// Prog::SearchOnePass is an efficient implementation of
// regular expression search with submatch tracking for
// what I call "one-pass regular expressions".  (An alternate
// name might be "backtracking-free regular expressions".)
//
// One-pass regular expressions have the property that
// at each input byte during an anchored match, there may be
// multiple alternatives but only one can proceed for any
// given input byte.
//
// For example, the regexp /x*yx*/ is one-pass: you read
// x's until a y, then you read the y, then you keep reading x's.
// At no point do you have to guess what to do or back up
// and try a different guess.
//
// On the other hand, /x*x/ is not one-pass: when you're
// looking at an input "x", it's not clear whether you should
// use it to extend the x* or as the final x.
//
// More examples: /([^ ]*) (.*)/ is one-pass; /(.*) (.*)/ is not.
// /(\d+)-(\d+)/ is one-pass; /(\d+).(\d+)/ is not.
//
// A simple intuition for identifying one-pass regular expressions
// is that it's always immediately obvious when a repetition ends.
// It must also be immediately obvious which branch of an | to take:
//
// /x(y|z)/ is one-pass, but /(xy|xz)/ is not.
//
// The NFA-based search in nfa.cc does some bookkeeping to
// avoid the need for backtracking and its associated exponential blowup.
// But if we have a one-pass regular expression, there is no
// possibility of backtracking, so there is no need for the
// extra bookkeeping.  Hence, this code.
//
// On a one-pass regular expression, the NFA code in nfa.cc
// runs at about 1/20 of the backtracking-based PCRE speed.
// In contrast, the code in this file runs at about the same
// speed as PCRE.
//
// One-pass regular expressions get used a lot when RE is
// used for parsing simple strings, so it pays off to
// notice them and handle them efficiently.
//
// See also Anne Brüggemann-Klein and Derick Wood,
// "One-unambiguous regular languages", Information and Computation 142(2).
```

文件头把 one-pass 正则解释为“在锚定匹配中每个输入字节可能存在多个分支，但给定该字节只有一条能继续”的表达式；例子包括 `x*yx*`、`([^ ]*) (.*)`、`(\d+)-(\d+)` 与 `x(y|z)`，反例包括 `x*x`、`(.*) (.*)`、`(\d+).(\d+)` 与 `(xy|xz)`。注释给出的直觉是“重复何时结束必须一眼可见、`|` 选哪支也必须一眼可见”。与 NFA 需要维护线程和闭包不同，one-pass 无需额外汇总因而不需回溯；注释给出的性能对比是 NFA 在 one-pass 表达式上约为回溯 PCRE 的二十分之一速度，而本文件实现接近 PCRE，并引用 Brüggemann-Klein 与 Wood 的 one-unambiguous 论文。

### 18. OnePass 状态的位域布局

原文件 `re2/onepass.cc` L170-192：
```cpp
static const int    kIndexShift   = 16;  // number of bits below index
static const int    kEmptyShift   = 6;   // number of empty flags in prog.h
static const int    kRealCapShift = kEmptyShift + 1;
static const int    kRealMaxCap   = (kIndexShift - kRealCapShift) / 2 * 2;

// Parameters used to skip over cap[0], cap[1].
static const int    kCapShift     = kRealCapShift - 2;
static const int    kMaxCap       = kRealMaxCap + 2;

static const uint32_t kMatchWins  = 1 << kEmptyShift;
static const uint32_t kCapMask    = ((1 << kRealMaxCap) - 1) << kRealCapShift;

static const uint32_t kImpossible = kEmptyWordBoundary | kEmptyNonWordBoundary;

// Check, at compile time, that prog.h agrees with math above.
// This function is never called.
void OnePass_Checks() {
  static_assert((1<<kEmptyShift)-1 == kEmptyAllFlags,
                "kEmptyShift disagrees with kEmptyAllFlags");
  // kMaxCap counts pointers, kMaxOnePassCapture counts pairs.
  static_assert(kMaxCap == Prog::kMaxOnePassCapture*2,
                "kMaxCap disagrees with kMaxOnePassCapture");
}
```

常量给出单状态动作字的位划分：`kIndexShift = 16` 表示低 16 位用于条件和捕获位，状态索引放在高 16 位；`kEmptyShift = 6` 对应 6 个空宽标志；`kRealCapShift = 7` 在空宽位之上留出 1 位 `kMatchWins`；`kRealMaxCap = (16-7)/2*2 = 8` 表示实际可编码 8 个捕获寄存器位，`kCapShift = kRealCapShift-2` 用于跳过 `cap[0]`/`cap[1]`，`kMaxCap = kRealMaxCap+2 = 10`。`kMatchWins` 是单独的优先位，`kImpossible` 把词边界与非词边界同时置位作为哨兵。`OnePass_Checks` 用静态断言保证 `kEmptyShift` 与 `kEmptyAllFlags` 一致、`kMaxCap` 等于 `kMaxOnePassCapture*2`。

### 19. SearchOnePass 的前置条件与初始化

原文件 `re2/onepass.cc` L216-262：
```cpp
bool Prog::SearchOnePass(absl::string_view text, absl::string_view context,
                         Anchor anchor, MatchKind kind,
                         absl::string_view* match, int nmatch) {
  if (anchor != kAnchored && kind != kFullMatch) {
    ABSL_LOG(DFATAL) << "Cannot use SearchOnePass for unanchored matches.";
    return false;
  }

  // Make sure we have at least cap[1],
  // because we use it to tell if we matched.
  int ncap = 2*nmatch;
  if (ncap < 2)
    ncap = 2;

  const char* cap[kMaxCap];
  for (int i = 0; i < ncap; i++)
    cap[i] = NULL;

  const char* matchcap[kMaxCap];
  for (int i = 0; i < ncap; i++)
    matchcap[i] = NULL;

  if (context.data() == NULL)
    context = text;
  if (anchor_start() && BeginPtr(context) != BeginPtr(text))
    return false;
  if (anchor_end() && EndPtr(context) != EndPtr(text))
    return false;
  if (anchor_end())
    kind = kFullMatch;

  uint8_t* nodes = onepass_nodes_.data();
  int statesize = sizeof(OneState) + bytemap_range()*sizeof(uint32_t);
  // start() is always mapped to the zeroth OneState.
  OneState* state = IndexToNode(nodes, statesize, 0);
  uint8_t* bytemap = bytemap_;
  const char* bp = text.data();
  const char* ep = text.data() + text.size();
  const char* p;
  bool matched = false;
  matchcap[0] = bp;
  cap[0] = bp;
  uint32_t nextmatchcond = state->matchcond;
  for (p = bp; p < ep; p++) {
    int c = bytemap[*p & 0xFF];
    uint32_t matchcond = nextmatchcond;
    uint32_t cond = state->action[c];
```

`SearchOnePass` 开头检查调用合法性：若 `anchor != kAnchored` 且 `kind != kFullMatch`，记录 `DFATAL` 并返回 false，说明该引擎只支持锚定或完整匹配。它保证 `ncap` 至少为 2，以便用 `cap[1]` 判断是否匹配，并在固定长度 `kMaxCap` 的栈数组 `cap` 与 `matchcap` 中清零前 `ncap` 项。上下文为空时用文本自身；若程序有起止锚点而上下文与文本边界不一致则返回 false；程序带结束锚点还把 `kind` 升级为 `kFullMatch`。随后取 `onepass_nodes_` 的第 0 个节点作为起始状态，按字节映射推进，初始化 `matchcap[0]` 与 `cap[0]` 为文本起点。

### 20. IsOnePass 的预算借用与图遍历准备

原文件 `re2/onepass.cc` L383-420：
```cpp
bool Prog::IsOnePass() {
  if (did_onepass_)
    return onepass_nodes_.data() != NULL;
  did_onepass_ = true;

  if (start() == 0)  // no match
    return false;

  // Steal memory for the one-pass NFA from the overall DFA budget.
  // Willing to use at most 1/4 of the DFA budget (heuristic).
  // Limit max node count to 65000 as a conservative estimate to
  // avoid overflowing 16-bit node index in encoding.
  int maxnodes = 2 + inst_count(kInstByteRange);
  int statesize = sizeof(OneState) + bytemap_range()*sizeof(uint32_t);
  if (maxnodes >= 65000 || dfa_mem_ / 4 / statesize < maxnodes)
    return false;

  // Flood the graph starting at the start state, and check
  // that in each reachable state, each possible byte leads
  // to a unique next state.
  int stacksize = inst_count(kInstCapture) +
                  inst_count(kInstEmptyWidth) +
                  inst_count(kInstNop) + 1;  // + 1 for start inst
  absl::FixedArray<InstCond, 64> stack_storage(stacksize);
  InstCond* stack = stack_storage.data();

  int size = this->size();
  absl::FixedArray<int, 128> nodebyid_storage(size, -1);  // indexed by ip
  int* nodebyid = nodebyid_storage.data();

  // Originally, nodes was a uint8_t[maxnodes*statesize], but that was
  // unnecessarily optimistic: why allocate a large amount of memory
  // upfront for a large program when it is unlikely to be one-pass?
  absl::InlinedVector<uint8_t, 2048> nodes;

  Instq tovisit(size), workq(size);
  AddQ(&tovisit, start());
  nodebyid[start()] = 0;
```

`IsOnePass` 用 `did_onepass_` 缓存结论；`start()==0`（无匹配）直接判否。源码说明它从 DFA 总预算中借用 OnePass NFA 的内存，最多使用四分之一；`maxnodes = 2 + inst_count(kInstByteRange)`，若 `maxnodes >= 65000`（避免 16 位节点索引溢出）或 `dfa_mem_/4/statesize < maxnodes`，返回 false。随后按 Capture+EmptyWidth+Nop+1 分配 `InstCond` 显式栈，用 `FixedArray<int,128>` 建立以指令编号为下标的 `nodebyid`，以 `InlinedVector<uint8_t,2048>` 增建节点存储，再为待访问与工作表各建 `SparseSet` 队列，把起始指令加入并把节点 0 映射给它。

### 21. OnePass 节点扩展与字节冲突检测

原文件 `re2/onepass.cc` L460-500：
```cpp
        case kInstByteRange: {
          int nextindex = nodebyid[ip->out()];
          if (nextindex == -1) {
            if (nalloc >= maxnodes) {
              if (ExtraDebug)
                ABSL_LOG(ERROR) << absl::StrFormat(
                    "Not OnePass: hit node limit %d >= %d", nalloc, maxnodes);
              goto fail;
            }
            nextindex = nalloc;
            AddQ(&tovisit, ip->out());
            nodebyid[ip->out()] = nalloc;
            nalloc++;
            nodes.insert(nodes.end(), statesize, 0);
            // Update node because it might have been invalidated.
            node = IndexToNode(nodes.data(), statesize, nodeindex);
          }
          for (int c = ip->lo(); c <= ip->hi(); c++) {
            int b = bytemap_[c];
            // Skip any bytes immediately after c that are also in b.
            while (c < 256-1 && bytemap_[c+1] == b)
              c++;
            uint32_t act = node->action[b];
            uint32_t newact = (nextindex << kIndexShift) | cond;
            if (matched)
              newact |= kMatchWins;
            if ((act & kImpossible) == kImpossible) {
              node->action[b] = newact;
            } else if (act != newact) {
              if (ExtraDebug)
                ABSL_LOG(ERROR) << absl::StrFormat(
                    "Not OnePass: conflict on byte %#x at state %d", c, *it);
              goto fail;
            }
          }
          if (ip->foldcase()) {
            Rune lo = std::max<Rune>(ip->lo(), 'a') + 'A' - 'a';
            Rune hi = std::min<Rune>(ip->hi(), 'z') + 'A' - 'a';
            for (int c = lo; c <= hi; c++) {
              int b = bytemap_[c];
              // Skip any bytes immediately after c that are also in b.
```

处理 `kInstByteRange` 时，先看目标 `nodebyid[ip->out()]` 是否已分配；未分配且 `nalloc >= maxnodes` 则记日志并跳转到 `fail`；否则分配新节点编号，把出边指令加入 `tovisit`，扩展 `nodes` 数组并在插入后重新取 `node` 指针，避免容器扩容导致悬空引用。随后遍历 `lo..hi` 的每个字节，按 `bytemap_` 映射到字节类并跳过连续同类字节，构造 `newact = (nextindex << kIndexShift) | cond`，若源状态已匹配则加上 `kMatchWins`。目标动作字若是 `kImpossible` 则写入；若已有动作与新动作不同，则说明同一字节存在两条可行路径，记录冲突字节与状态并 `fail`。对 `foldcase` 的字节范围还额外遍历一次大写映射区间。

### 22. OnePass 成功保存与预算扣减

原文件 `re2/onepass.cc` L614-621：
```cpp
  dfa_mem_ -= nalloc*statesize;
  onepass_nodes_ = PODArray<uint8_t>(nalloc*statesize);
  memmove(onepass_nodes_.data(), nodes.data(), nalloc*statesize);
  return true;

fail:
  return false;
}
```

当图遍历完整结束且每一步的字节动作都唯一时，代码从 `dfa_mem_` 中减去 `nalloc*statesize`，分配 `onepass_nodes_` 并把构造好的节点字节整体拷贝进去，然后返回 true。若中途遇到节点数上限、字节冲突、多路径或重复匹配等任何失败条件，则跳转到文件末尾的 `fail:` 标签直接返回 false，不扣减预算也不保留半成品节点。因此 `IsOnePass` 既是一个静态结构判定，也会在首次调用时完成节点内存的预先分配；构造完成后上层 `RE2::Match` 只需检查 `is_one_pass_` 与捕获组数量即可决定是否使用该引擎。

## 静态观察与未执行声明

本篇 22 处节选覆盖了 NFA 的线程队列与两套匹配策略、BitState 的位图索引与捕获撤销、DFA 的预算扣减与缓存溢出回退、OnePass 的位域编码与冲突检测。可以看到各引擎共享同一套 `Prog` 指令与列表布局，但对内存、捕获语义和失败处理有不同取舍：NFA 用显式栈与线程引用计数保证不递归；BitState 以 `list_count × (text.size()+1)` 位图换取线性时间并只在 `list_heads_` 存在时可用；DFA 在预算耗尽时通过 `ResetCache` 重试，平均每状态不足 10 字节时回退 NFA，而 `kManyMatch` 例外；OnePass 最多从 DFA 预算借四分之一且要求单字节唯一后继。以上全部是固定提交源码的静态阅读，未安装 RE2 或任何依赖，未执行匹配、DFA 构建或测试，所有行为判断未执行、未实测。
