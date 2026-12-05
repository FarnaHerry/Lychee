export module lychee.drawing;

import std;
import huxerui;

export namespace lychee {

struct Stroke {
  huxerui::Color color = huxerui::Color::Black();
  float width = 1.0F;
  huxerui::Point first{};
  huxerui::Point last{};
  huxerui::Path path{};
};

class Drawing {
public:
  Drawing() = default;
  Drawing(const Drawing&) = delete;
  Drawing& operator=(const Drawing&) = delete;
  Drawing(Drawing&&) noexcept = default;
  Drawing& operator=(Drawing&&) noexcept = default;

  void Begin(huxerui::Point point, huxerui::Color color, float width) {
    if (active_) {
      return;
    }

    active_.emplace();
    active_->color = color;
    active_->width = width;
    active_->first = point;
    active_->last = point;
    active_->path.MoveTo(point);
  }

  void Append(huxerui::Point point) {
    if (!active_ || point == active_->last) {
      return;
    }

    active_->path.LineTo(point);
    active_->last = point;
  }

  void Finish(huxerui::Point point) {
    if (!active_) {
      return;
    }

    Append(point);
    history_.resize(history_position_);
    history_.emplace_back(AddStroke{std::move(*active_)});
    auto& stroke = std::get<AddStroke>(history_.back()).stroke;
    strokes_.push_back(std::move(stroke));
    active_.reset();
    ++history_position_;
  }

  void Cancel() {
    active_.reset();
  }

  void Undo() {
    if (active_ || history_position_ == 0) {
      return;
    }

    Edit& edit = history_[history_position_ - 1];
    if (auto* added = std::get_if<AddStroke>(&edit)) {
      added->stroke = std::move(strokes_.back());
      strokes_.pop_back();
    } else {
      auto& cleared = std::get<ClearStrokes>(edit).strokes;
      strokes_ = std::move(cleared);
      cleared.clear();
    }
    --history_position_;
  }

  void Redo() {
    if (active_ || history_position_ == history_.size()) {
      return;
    }

    Edit& edit = history_[history_position_];
    if (auto* added = std::get_if<AddStroke>(&edit)) {
      strokes_.push_back(std::move(added->stroke));
    } else {
      auto& cleared = std::get<ClearStrokes>(edit).strokes;
      cleared = std::move(strokes_);
      strokes_.clear();
    }
    ++history_position_;
  }

  void Clear() {
    if (active_ || strokes_.empty()) {
      return;
    }

    history_.resize(history_position_);
    history_.emplace_back(ClearStrokes{std::move(strokes_)});
    strokes_.clear();
    ++history_position_;
  }

  [[nodiscard]] const std::vector<Stroke>& Strokes() const {
    return strokes_;
  }

  [[nodiscard]] const Stroke* Active() const {
    return active_ ? &*active_ : nullptr;
  }

  [[nodiscard]] bool CanUndo() const {
    return !active_ && history_position_ > 0;
  }

  [[nodiscard]] bool CanRedo() const {
    return !active_ && history_position_ < history_.size();
  }

  [[nodiscard]] std::size_t StrokeCount() const {
    return strokes_.size();
  }

private:
  struct AddStroke {
    Stroke stroke{};
  };

  struct ClearStrokes {
    std::vector<Stroke> strokes;
  };

  using Edit = std::variant<AddStroke, ClearStrokes>;

  std::vector<Stroke> strokes_;
  std::optional<Stroke> active_;
  std::vector<Edit> history_;
  std::size_t history_position_ = 0;
};

} // namespace lychee
