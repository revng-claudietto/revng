#pragma once

//
// This file is distributed under the MIT License. See LICENSE.md for details.
//

#include <array>
#include <cstdint>
#include <map>
#include <string>
#include <variant>
#include <vector>

class TupleTreePath;

namespace model {
class Binary;
}

namespace revng {

enum class DependencyKeyKind {
  Hash,
  Path
};

DependencyKeyKind dependencyKeyKind();

using DependencyHash = std::array<uint8_t, 16>;
using DependencyKey = std::variant<DependencyHash, std::string>;

/// Key is either a 16-byte digest or a TupleTreePath string, selected for the
/// whole process. Mask uses only the low 63 bits so it fits SQLite INTEGER.
struct ModelDependency {
public:
  DependencyKey Key = DependencyHash{};
  uint64_t Mask = 0;

public:
  bool operator==(const ModelDependency &) const = default;
};

ModelDependency encodeDependencyPath(const TupleTreePath &Path,
                                     DependencyKeyKind Kind);

std::vector<ModelDependency> collectDependencies(const model::Binary &Binary);

/// A collector sink shared by tracked reads, manual paths and model diffs.
class DependencyCollector {
private:
  DependencyKeyKind Kind = DependencyKeyKind::Hash;
  std::map<DependencyKey, uint64_t> Masks;

public:
  explicit DependencyCollector(DependencyKeyKind Kind = dependencyKeyKind());

public:
  void read(const TupleTreePath &Path);
  void exact(const TupleTreePath &Path);
  std::vector<ModelDependency> take();
};

} // namespace revng
