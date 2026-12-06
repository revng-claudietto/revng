#pragma once

//
// This file is distributed under the MIT License. See LICENSE.md for details.
//

#include <optional>
#include <string>
#include <vector>

#include "llvm/Support/Error.h"

namespace revng {

/// Configure the same listeners used by --trace and --progress from an
/// embedder.
llvm::Error configureProgress(const std::string &Trace,
                              bool Progress,
                              bool ProgressPlain,
                              bool HighResolutionMemory,
                              std::optional<uint64_t> MemoryProfilerInterval);

/// Finish trace files before the embedding process exits or replaces itself.
void closeProgressTrace();

/// Propagate options to a native child; override its trace path to avoid
/// truncating the parent's trace when running a debugging subprocess.
std::vector<std::string>
progressArguments(std::optional<std::string> TracePath = std::nullopt);

} // namespace revng
