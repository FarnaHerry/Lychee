export module lychee.canvas;

import std;
import huxerui;
import lychee.drawing;

export namespace lychee {

inline constexpr huxerui::Size PaperSize{1200.0F, 800.0F};

struct CanvasViewport {
  huxerui::Rect paper;
  float scale = 0.0F;

  huxerui::Point ToDocument(huxerui::Point point) const {
    return {(point.x - paper.x) / scale, (point.y - paper.y) / scale};
  }
};

CanvasViewport FitCanvas(huxerui::Size size) {
  constexpr float margin = 16.0F;
  const float width = size.width - 2.0F * margin;
  const float height = size.height - 2.0F * margin;
  if (width <= 0.0F || height <= 0.0F) return {};
  const float scale = std::min(width / PaperSize.width, height / PaperSize.height);
  const float paper_width = PaperSize.width * scale;
  const float paper_height = PaperSize.height * scale;
  return {{(size.width - paper_width) / 2.0F, (size.height - paper_height) / 2.0F,
           paper_width, paper_height}, scale};
}

void PaintDrawing(huxerui::PaintContext& paint, huxerui::Size size, const Drawing& drawing,
                  huxerui::Color outline) {
  using namespace huxerui;
  const auto viewport = FitCanvas(size);
  if (viewport.scale == 0.0F) return;

  paint.DrawRect(viewport.paper, Color::White());
  paint.PushClip(viewport.paper);
  paint.PushTransform({.m11 = viewport.scale, .m22 = viewport.scale,
                       .translate_x = viewport.paper.x, .translate_y = viewport.paper.y});
  const auto draw_stroke = [&paint](const Stroke& stroke) {
    if (stroke.path.IsEmpty()) {
      paint.DrawCircle(stroke.first, stroke.width / 2.0F, stroke.color);
    } else {
      paint.StrokePath(stroke.path, stroke.color,
                       {.width = stroke.width, .cap = StrokeCap::Round, .join = StrokeJoin::Round});
    }
  };
  for (const auto& stroke : drawing.Strokes()) draw_stroke(stroke);
  if (const auto* stroke = drawing.Active()) draw_stroke(*stroke);
  paint.PopTransform();
  paint.PopClip();
  paint.DrawBorder(viewport.paper, outline, {.width = 1.0F});
}

// A drawing owns the pointer from Down, including stationary dots and motion
// outside the paper. DragGesture only recognizes after Move, so it loses dots.
struct DrawingInput {
  class Extension;
  huxerui::State<Drawing> drawing;
  huxerui::State<huxerui::Color> color;
  huxerui::State<float> width;
  huxerui::ViewHandle focus;
};

class DrawingInput::Extension final : public huxerui::NodeExtension {
public:
  Extension(huxerui::ViewNode&, const DrawingInput& value) : value_(value) {}

  void Update(huxerui::ViewNode&, const DrawingInput& value) {
    value_ = value;
  }

  bool HitTest(huxerui::ViewNode& node, huxerui::Point point) const override {
    const auto bounds = node.Bounds();
    const auto viewport = FitCanvas({bounds.width, bounds.height});
    return viewport.scale > 0.0F && viewport.paper.Contains(point);
  }

  PointerResult OnPointer(huxerui::ViewNode& node, const huxerui::PointerEvent& event) override {
    using namespace huxerui;
    if (!pointer_.has_value()) {
      if (event.type != PointerEventType::Down || event.changed_button != PointerButton::Primary ||
          event.pressed_buttons != PointerButton::Primary) return PointerResult::Ignored;
      const auto bounds = node.Bounds();
      viewport_ = FitCanvas({bounds.width, bounds.height});
      if (viewport_.scale == 0.0F || !viewport_.paper.Contains(event.position)) return PointerResult::Ignored;
      pointer_ = event.pointer_id;
      value_.focus.RequestFocus();
      const Color color = value_.color;
      const float width = value_.width;
      value_.drawing.Update([&](Drawing& drawing) {
        drawing.Begin(viewport_.ToDocument(event.position), color, width);
      });
      return PointerResult::Capture;
    }
    if (event.pointer_id != *pointer_) return PointerResult::Ignored;

    if (event.type == PointerEventType::Cancel) {
      value_.drawing.Update([](Drawing& drawing) { drawing.Cancel(); });
      pointer_.reset();
      return PointerResult::Handled;
    }
    if (event.type == PointerEventType::Up && event.changed_button == PointerButton::Primary) {
      value_.drawing.Update([&](Drawing& drawing) { drawing.Finish(viewport_.ToDocument(event.position)); });
      pointer_.reset();
      return PointerResult::Handled;
    }
    if (event.pressed_buttons != PointerButton::Primary) {
      value_.drawing.Update([](Drawing& drawing) { drawing.Cancel(); });
    } else if (event.type == PointerEventType::Move) {
      value_.drawing.Update([&](Drawing& drawing) { drawing.Append(viewport_.ToDocument(event.position)); });
    }
    return PointerResult::Capture;
  }

private:
  DrawingInput value_;
  std::optional<std::int64_t> pointer_;
  CanvasViewport viewport_;
};

} // namespace lychee
