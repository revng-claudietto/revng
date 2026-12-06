//
// This file is distributed under the MIT License. See LICENSE.md for details.
//

#include <array>
#include <tuple>

#include "llvm/Support/BLAKE3.h"
#include "llvm/Support/CommandLine.h"

#include "revng/Model/Binary.h"
#include "revng/Model/Dependencies.h"
#include "revng/Support/MetaAddress/ScalarHashTraits.h"
#include "revng/TupleTree/TrackingImpl.h"
#include "revng/TupleTree/Visits.h"

#include "DependencyField.h"

using namespace revng;

namespace {

using KeyOption = llvm::cl::opt<DependencyKeyKind>;

KeyOption DependencyKeys("dependency-keys",
                         llvm::cl::desc("Representation of model dependency "
                                        "keys"),
                         llvm::cl::values(clEnumValN(DependencyKeyKind::Hash,
                                                     "hash",
                                                     "Hash typed model paths"),
                                          clEnumValN(DependencyKeyKind::Path,
                                                     "path",
                                                     "Keep readable model "
                                                     "paths")),
                         llvm::cl::init(DependencyKeyKind::Hash));

/// Walk a typed path without formatting scalar keys in hash mode. Replacing
/// the final field with the first field of its word makes the key itself a
/// valid TupleTreePath, including for polymorphic structs.
class DependencyPathVisitor {
private:
  DependencyKeyKind Kind = DependencyKeyKind::Hash;
  size_t Remaining = 0;
  llvm::BLAKE3 Hasher;
  TupleTreePath PrintablePath;
  uint64_t Mask = 1;

public:
  DependencyPathVisitor(DependencyKeyKind Kind, size_t Size) :
    Kind(Kind), Remaining(Size) {}

public:
  template<typename T, size_t I>
  void visitTupleElement() {
    --Remaining;
    field<I>();
  }

  template<typename T, size_t I, typename K>
  void visitPolymorphicElement(K Variant) {
    Remaining -= 2;
    if (Kind == DependencyKeyKind::Path) {
      PrintablePath.push_back(Variant);
    } else {
      integer(1); // Polymorphic variant step.
      integer(uint64_t(Variant));
    }
    field<I>();
  }

  template<typename T, typename K>
  void visitContainerElement(const K &Key) {
    --Remaining;
    if (Kind == DependencyKeyKind::Path) {
      PrintablePath.push_back(Key);
    } else {
      integer(2); // Collection key step.
      key(Key);
    }
  }

  ModelDependency result() {
    revng_assert(Remaining == 0);
    if (Kind == DependencyKeyKind::Path)
      return { *pathAsString<model::Binary>(PrintablePath), Mask };
    return { Hasher.final<16>(), Mask };
  }

private:
  void integer(uint64_t Value) {
    std::array<uint8_t, 8> Bytes = {};
    for (size_t I = 0; I < Bytes.size(); ++I)
      Bytes[I] = uint8_t(Value >> (8 * I));
    Hasher.update(Bytes);
  }

  template<typename T>
  void key(const T &Value) {
    if constexpr (HasScalarHashTraits<T>) {
      integer(0);
      auto AddComponents = [&](IsIntegralOrEnum auto... Components) {
        (integer(uint64_t(Components)), ...);
      };
      std::apply(AddComponents, ScalarHashTraits<T>::toTuple(Value));
    } else if constexpr (std::is_integral_v<T> or std::is_enum_v<T>) {
      integer(1);
      integer(uint64_t(Value));
    } else if constexpr (std::same_as<T, std::string>) {
      integer(2);
      integer(Value.size());
      Hasher.update(llvm::StringRef(Value));
    } else if constexpr (TupleSizeCompatible<T>) {
      integer(3);
      integer(std::tuple_size_v<T>);
      std::apply([&](const auto &...Elements) { (key(Elements), ...); }, Value);
    } else {
      static_assert(type_always_false_v<T>, "Unsupported dependency key");
    }
  }

  template<size_t I>
  void field() {
    size_t Index = I;
    if (Remaining == 0)
      std::tie(Index, Mask) = revng::detail::dependencyField(I);
    if (Kind == DependencyKeyKind::Path) {
      PrintablePath.push_back(Index);
    } else {
      integer(0); // Field step.
      integer(Index);
    }
  }
};

static_assert(TrackingCollector<DependencyCollector>);

} // namespace

DependencyKeyKind revng::dependencyKeyKind() {
  return DependencyKeys;
}

ModelDependency revng::encodeDependencyPath(const TupleTreePath &Path,
                                            DependencyKeyKind Kind) {
  DependencyPathVisitor Visitor(Kind, Path.size());
  revng_check(callOnPathSteps<model::Binary>(Visitor, Path.toArrayRef()));
  return Visitor.result();
}

std::vector<ModelDependency>
revng::collectDependencies(const model::Binary &Binary) {
  DependencyCollector Collector;
  Tracking::collect(Binary, Collector);
  return Collector.take();
}

DependencyCollector::DependencyCollector(DependencyKeyKind Kind) : Kind(Kind) {
}

void DependencyCollector::read(const TupleTreePath &Path) {
  ModelDependency Dependency = encodeDependencyPath(Path, Kind);
  Masks[std::move(Dependency.Key)] |= Dependency.Mask;
}

void DependencyCollector::exact(const TupleTreePath &Path) {
  // Ordinary invalidation matches these observations identically.
  read(Path);
}

std::vector<ModelDependency> DependencyCollector::take() {
  std::vector<ModelDependency> Result;
  Result.reserve(Masks.size());
  for (auto &[Key, Mask] : Masks)
    Result.push_back({ Key, Mask });
  Masks.clear();
  return Result;
}
