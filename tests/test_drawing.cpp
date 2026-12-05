import std;
import mcpplibs.mtest;
import huxerui;
import lychee.drawing;

using namespace mcpplibs::mtest;
using lychee::Drawing;
using lychee::Stroke;
using huxerui::Color;
using huxerui::Point;

static_assert(!std::is_copy_constructible_v<Drawing>);
static_assert(!std::is_copy_assignable_v<Drawing>);
static_assert(std::is_move_constructible_v<Drawing>);
static_assert(std::is_move_assignable_v<Drawing>);

void DrawStroke(Drawing& drawing, Point first, Point last, Color color, float width) {
  drawing.Begin(first, color, width);
  drawing.Finish(last);
}

UTest dot_history{"a duplicate-only stroke remains an undoable dot", [] {
  Drawing drawing;
  const Point point{12.0F, 27.0F};
  const Color color = Color::Rgb(21, 143, 229, 0.75F);

  drawing.Begin(point, color, 5.5F);
  drawing.Append(point);
  drawing.Append(point);
  expect(drawing.StrokeCount() == 0);
  expect(drawing.Active() != nullptr);
  drawing.Finish(point);

  expect(drawing.StrokeCount() == 1);
  const Stroke& committed = drawing.Strokes().front();
  expect(committed.color == color);
  expect(committed.width == 5.5F);
  expect(committed.first == point);
  expect(committed.last == point);
  expect(committed.path.IsEmpty());
  expect(committed.path.Bounds() == huxerui::Rect{});

  drawing.Undo();
  expect(drawing.StrokeCount() == 0);
  expect(drawing.CanRedo());
  drawing.Redo();
  expect(drawing.StrokeCount() == 1);
  const Stroke& restored = drawing.Strokes().front();
  expect(restored.color == color);
  expect(restored.width == 5.5F);
  expect(restored.first == point);
  expect(restored.last == point);
  expect(restored.path.IsEmpty());
}};

UTest final_release{"finish records the release point and path bounds", [] {
  Drawing drawing;
  const Point first{2.0F, 7.0F};
  const Point sample{5.0F, 11.0F};
  const Point release{13.0F, 4.0F};
  const Color color = Color::Rgb(204, 76, 31);

  drawing.Begin(first, color, 3.0F);
  drawing.Append(sample);
  drawing.Finish(release);

  expect(drawing.StrokeCount() == 1);
  const Stroke& stroke = drawing.Strokes().front();
  expect(stroke.first == first);
  expect(stroke.last == release);
  expect(!stroke.path.IsEmpty());
  const huxerui::Rect bounds = stroke.path.Bounds();
  expect(bounds.x == 2.0F);
  expect(bounds.y == 4.0F);
  expect(bounds.width == 11.0F);
  expect(bounds.height == 7.0F);
}};

UTest canceled_redo{"cancel and finish-after-cancel preserve redo", [] {
  Drawing drawing;
  const Color color = Color::Rgb(80, 120, 200);
  const Point first{1.0F, 2.0F};
  const Point last{9.0F, 8.0F};
  DrawStroke(drawing, first, last, color, 4.0F);
  drawing.Undo();
  expect(drawing.CanRedo());

  drawing.Begin({20.0F, 30.0F}, Color::White(), 8.0F);
  drawing.Append({24.0F, 35.0F});
  drawing.Cancel();
  drawing.Finish({40.0F, 50.0F});

  expect(drawing.Active() == nullptr);
  expect(drawing.StrokeCount() == 0);
  expect(drawing.CanRedo());
  drawing.Redo();
  expect(drawing.StrokeCount() == 1);
  expect(drawing.Strokes().front().first == first);
  expect(drawing.Strokes().front().last == last);
  expect(drawing.Strokes().front().color == color);
  expect(drawing.Strokes().front().width == 4.0F);
}};

UTest new_edit_branch{"a committed stroke replaces only the redo branch", [] {
  Drawing drawing;
  const Color first_color = Color::Rgb(220, 40, 70);
  const Color second_color = Color::Rgb(40, 180, 90);
  const Point first{1.0F, 1.0F};
  const Point second{3.0F, 4.0F};
  const Point replacement{8.0F, 12.0F};
  DrawStroke(drawing, first, {2.0F, 2.0F}, first_color, 2.0F);
  DrawStroke(drawing, second, {5.0F, 7.0F}, Color::White(), 3.0F);
  drawing.Undo();
  expect(drawing.StrokeCount() == 1);
  expect(drawing.CanRedo());

  DrawStroke(drawing, replacement, {14.0F, 10.0F}, second_color, 6.0F);
  expect(drawing.StrokeCount() == 2);
  expect(!drawing.CanRedo());
  expect(drawing.Strokes()[0].first == first);
  expect(drawing.Strokes()[0].color == first_color);
  expect(drawing.Strokes()[0].width == 2.0F);
  expect(drawing.Strokes()[1].first == replacement);
  expect(drawing.Strokes()[1].color == second_color);
  expect(drawing.Strokes()[1].width == 6.0F);
  drawing.Undo();
  expect(drawing.StrokeCount() == 1);
  expect(drawing.Strokes().front().first == first);
}};

UTest clear_history{"clear is one undoable edit preserving stroke order", [] {
  Drawing drawing;
  const Color red = Color::Rgb(200, 20, 30);
  const Color blue = Color::Rgb(15, 80, 220);
  const Color green = Color::Rgb(30, 170, 60);
  const Point first{4.0F, 5.0F};
  const Point second{40.0F, 50.0F};
  const Point third{70.0F, 90.0F};
  DrawStroke(drawing, first, {8.0F, 9.0F}, red, 1.5F);
  DrawStroke(drawing, second, {43.0F, 55.0F}, blue, 4.0F);
  DrawStroke(drawing, third, {75.0F, 96.0F}, green, 7.0F);

  drawing.Clear();
  expect(drawing.StrokeCount() == 0);
  expect(drawing.CanUndo());
  drawing.Undo();
  expect(drawing.StrokeCount() == 3);
  expect(drawing.Strokes()[0].first == first);
  expect(drawing.Strokes()[0].color == red);
  expect(drawing.Strokes()[0].width == 1.5F);
  expect(drawing.Strokes()[1].first == second);
  expect(drawing.Strokes()[1].color == blue);
  expect(drawing.Strokes()[1].width == 4.0F);
  expect(drawing.Strokes()[2].first == third);
  expect(drawing.Strokes()[2].color == green);
  expect(drawing.Strokes()[2].width == 7.0F);
  drawing.Redo();
  expect(drawing.StrokeCount() == 0);
  drawing.Undo();
  expect(drawing.Strokes()[0].first == first);
  expect(drawing.Strokes()[1].first == second);
  expect(drawing.Strokes()[2].first == third);
}};

UTest clear_empty{"clearing an empty drawing keeps redo available", [] {
  Drawing drawing;
  const Point first{6.0F, 7.0F};
  DrawStroke(drawing, first, {9.0F, 11.0F}, Color::Black(), 2.0F);
  drawing.Undo();
  expect(drawing.CanRedo());

  drawing.Clear();
  expect(drawing.StrokeCount() == 0);
  expect(drawing.CanRedo());
  drawing.Redo();
  expect(drawing.StrokeCount() == 1);
  expect(drawing.Strokes().front().first == first);
}};

UTest history_bounds{"undo and redo stop at history bounds", [] {
  Drawing drawing;
  drawing.Undo();
  drawing.Undo();
  expect(drawing.StrokeCount() == 0);
  expect(!drawing.CanUndo());

  const Point first{10.0F, 20.0F};
  DrawStroke(drawing, first, {15.0F, 25.0F}, Color::Rgb(100, 70, 180), 3.0F);
  drawing.Undo();
  drawing.Undo();
  expect(drawing.StrokeCount() == 0);
  expect(!drawing.CanUndo());
  expect(drawing.CanRedo());
  drawing.Redo();
  drawing.Redo();
  expect(drawing.StrokeCount() == 1);
  expect(drawing.Strokes().front().first == first);
  expect(!drawing.CanRedo());
}};

UTest active_history{"history edits are inert during an active stroke", [] {
  Drawing drawing;
  const Point completed{2.0F, 3.0F};
  DrawStroke(drawing, completed, {6.0F, 9.0F}, Color::Rgb(10, 30, 50), 2.0F);
  DrawStroke(drawing, {20.0F, 30.0F}, {26.0F, 39.0F}, Color::White(), 4.0F);
  drawing.Undo();
  expect(drawing.StrokeCount() == 1);
  expect(drawing.CanRedo());

  const Point active_first{100.0F, 120.0F};
  drawing.Begin(active_first, Color::Rgb(250, 100, 15), 9.0F);
  const Stroke* active = drawing.Active();
  expect(active != nullptr);
  drawing.Append({105.0F, 130.0F});
  drawing.Undo();
  drawing.Redo();
  drawing.Clear();

  expect(drawing.Active() == active);
  expect(drawing.Active()->first == active_first);
  expect(drawing.Active()->last == Point{105.0F, 130.0F});
  expect(drawing.StrokeCount() == 1);
  expect(drawing.Strokes().front().first == completed);
  expect(!drawing.CanUndo());
  expect(!drawing.CanRedo());
  drawing.Finish({110.0F, 140.0F});
  expect(drawing.StrokeCount() == 2);
  expect(drawing.Strokes()[1].last == Point{110.0F, 140.0F});
}};

UTest retained_brush{"each stroke retains its begin-time brush", [] {
  Drawing drawing;
  const Color first_color = Color::Rgb(255, 40, 20, 0.6F);
  const Color second_color = Color::Rgb(20, 60, 240, 0.9F);
  const Point first{10.0F, 15.0F};
  const Point second{30.0F, 45.0F};

  drawing.Begin(first, first_color, 2.25F);
  drawing.Finish({14.0F, 19.0F});
  drawing.Begin(second, second_color, 8.5F);
  drawing.Finish({38.0F, 55.0F});

  expect(drawing.StrokeCount() == 2);
  expect(drawing.Strokes()[0].color == first_color);
  expect(drawing.Strokes()[0].width == 2.25F);
  expect(drawing.Strokes()[0].first == first);
  expect(drawing.Strokes()[0].path.Bounds() == huxerui::Rect{10.0F, 15.0F, 4.0F, 4.0F});
  expect(drawing.Strokes()[1].color == second_color);
  expect(drawing.Strokes()[1].width == 8.5F);
  expect(drawing.Strokes()[1].first == second);
  expect(drawing.Strokes()[1].path.Bounds() == huxerui::Rect{30.0F, 45.0F, 8.0F, 10.0F});
}};
