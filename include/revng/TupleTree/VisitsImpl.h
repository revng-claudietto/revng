#pragma once

//
// This file is distributed under the MIT License. See LICENSE.md for details.
//

#include "revng/TupleTree/TupleTreeDiff.h"
#include "revng/TupleTree/Visits.h"

//
// getByPath
//
namespace tupletree::detail {

template<typename ExpectedType>
struct GetByPathVisitor {
  ExpectedType *Result = nullptr;

  template<typename, size_t>
  void visitTupleElement(ExpectedType &Element) {
    Result = &Element;
  }
  template<typename, size_t, typename AnyOtherType>
  void visitTupleElement(AnyOtherType &) {
    Result = nullptr;
  }

  template<TraitedTupleLike T, size_t I, typename Kind>
  void visitPolymorphicElement(Kind, ExpectedType &Element) {
    Result = &Element;
  }
  template<TraitedTupleLike T, size_t I, typename Kind, typename AnyOtherType>
  void visitPolymorphicElement(Kind, AnyOtherType &) {
    Result = nullptr;
  }

  template<typename T, typename KeyT>
  void visitContainerElement(KeyT, ExpectedType &Element) {
    Result = &Element;
  }
  template<typename T, typename KeyT, typename AnyOtherType>
  void visitContainerElement(KeyT, AnyOtherType &) {
    Result = nullptr;
  }
};

} // namespace tupletree::detail

template<typename ResultT, typename RootT>
tupletree::detail::getByPathRV<ResultT, RootT> *
getByPath(const TupleTreePath &Path, RootT &M) {
  using namespace tupletree::detail;
  GetByPathVisitor<getByPathRV<ResultT, RootT>> GBPV;
  if (not callByPath(GBPV, Path, M)) {
    return nullptr;
  }

  return GBPV.Result;
}

//
// setByPath
//
namespace tupletree::detail {

template<typename RootT>
struct SetByPathVisitor {
  using ValueType = AllowedTupleTreeTypes<RootT>;
  void *Destination = nullptr;
  bool (*Assign)(void *, const ValueType &) = nullptr;

  template<typename T>
  void visit(T &Element) {
    Destination = &Element;
    Assign = [](void *Destination, const ValueType &Value) {
      if (const auto *ActualValue = std::get_if<T>(&Value)) {
        *static_cast<T *>(Destination) = *ActualValue;
        return true;
      }
      return false;
    };
  }

  template<typename, size_t, typename T>
  void visitTupleElement(T &Element) {
    visit(Element);
  }

  template<TraitedTupleLike, size_t, typename Kind, typename T>
  void visitPolymorphicElement(Kind, T &Element) {
    visit(Element);
  }

  template<typename, typename KeyT, typename T>
  void visitContainerElement(KeyT, T &Element) {
    visit(Element);
  }
};

} // namespace tupletree::detail

template<typename RootT>
bool setByPath(const TupleTreePath &Path,
               RootT &M,
               const AllowedTupleTreeTypes<RootT> &Value) {
  // Dispatch on the destination type so the traversal is instantiated only
  // once, rather than once for every alternative in Value.
  tupletree::detail::SetByPathVisitor<RootT> Visitor;
  if (not callByPath(Visitor, Path, M) or Visitor.Destination == nullptr)
    return false;

  // Only modify the destination after the whole path has been validated.
  return Visitor.Assign(Visitor.Destination, Value);
}

//
// stringAsPath
//
template<typename T>
std::optional<TupleTreePath> stringAsPath(llvm::StringRef Path) {
  if (Path.empty())
    return std::nullopt;

  auto Result = PathMatcher::create<T>(Path);
  if (not Result.has_value())
    return std::nullopt;

  return Result->path();
}

//
// PathMatcher
//
template<typename T>
std::optional<PathMatcher> PathMatcher::create(llvm::StringRef Path) {
  PathMatcher Result;

  revng_assert(Path.startswith("/"));
  if (visitTupleTreeNode<T>(Path.substr(1), Result))
    return Result;
  else
    return {};
}

template<typename T>
std::optional<std::string> pathAsString(const TupleTreePath &Path) {
  std::string Result;
  {
    tupletree::detail::DumpPathVisitor PV(Result);
    if (not callOnPathSteps<T>(PV, Path.toArrayRef())) {
      return {};
    }
  }
  return Result;
}
