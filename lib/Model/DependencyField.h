#pragma once

//
// This file is distributed under the MIT License. See LICENSE.md for details.
//

#include <cstddef>
#include <cstdint>
#include <utility>

namespace revng::detail {

/// Return the first field of the mask word and the bit for this field.
constexpr std::pair<size_t, uint64_t> dependencyField(size_t Index) {
  return { Index - Index % 63, uint64_t(1) << (Index % 63) };
}

} // namespace revng::detail
