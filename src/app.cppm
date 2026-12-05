export module app;

import std;
import huxerui;
import app.resources;
import lychee.drawing;
import lychee.canvas;

using namespace huxerui;

struct PaintColor {
  Color value;
  StringVariant label;
};

const std::array<PaintColor, 6> palette{{
    {Color::Rgb(31, 35, 40), app::strings::color_ink},
    {Color::Rgb(205, 54, 71), app::strings::color_coral},
    {Color::Rgb(156, 99, 0), app::strings::color_amber},
    {Color::Rgb(35, 122, 77), app::strings::color_leaf},
    {Color::Rgb(37, 99, 210), app::strings::color_blue},
    {Color::Rgb(124, 65, 185), app::strings::color_violet},
}};

[[huxerui::composable]]
View HistoryControls(State<lychee::Drawing> drawing, ViewHandle canvas_focus) {
  const ThemeSpec& theme = UseTheme();
  return Row {
    Button(app::strings::action_undo)
        .OnClick([drawing, canvas_focus] {
          drawing.Update([](lychee::Drawing& value) { value.Undo(); });
          canvas_focus.RequestFocus();
        })
        .With(Enabled(drawing->CanUndo())),
    Button(app::strings::action_redo)
        .OnClick([drawing, canvas_focus] {
          drawing.Update([](lychee::Drawing& value) { value.Redo(); });
          canvas_focus.RequestFocus();
        })
        .With(Enabled(drawing->CanRedo())),
    Button(app::strings::action_clear)
        .OnClick([drawing, canvas_focus] {
          drawing.Update([](lychee::Drawing& value) { value.Clear(); });
          canvas_focus.RequestFocus();
        })
        .With(Enabled(drawing->Active() == nullptr && drawing->StrokeCount() != 0)),
  }.With(Spacing(theme.spacing.small), CrossAlign(CrossAxisAlignment::Center));
}

[[huxerui::composable]]
View PaintingSurface(State<lychee::Drawing> drawing, State<Color> color, State<float> width, ViewHandle focus) {
  const ThemeSpec& theme = UseTheme();
  const bool active = drawing->Active() != nullptr;
  const Color outline = theme.colors.outline;
  return Canvas([drawing, outline](PaintContext& paint, Size size) {
    lychee::PaintDrawing(paint, size, drawing, outline);
  }).With(
      Grow(1.0F),
      Frame{.min_height = 120.0F},
      Background(theme.colors.surface_container_highest),
      CornerRadius(theme.shapes.medium),
      Focusable(true),
      focus,
      PointerCursor(PointerCursorKind::Crosshair),
      Semantics{.label = app::strings::canvas_label, .hint = app::strings::canvas_hint,
                .identifier = "painting-canvas", .busy = active},
      lychee::DrawingInput{drawing, color, width, focus}
  );
}

[[huxerui::composable]]
View DocumentStatus(State<lychee::Drawing> drawing) {
  const ThemeSpec& theme = UseTheme();
  return Flow {
    Text::Format(app::strings::stroke_count, drawing->StrokeCount()),
    Text("1200 × 800"),
    Text(app::strings::session_notice),
  }.With(Spacing(theme.spacing.medium), Foreground(theme.colors.on_surface_variant));
}

bool HandleHistoryKey(State<lychee::Drawing> drawing, const KeyEvent& event) {
  if (event.type != KeyEventType::Down) return false;
  if (event.key == Key::Escape && drawing->Active() != nullptr) {
    drawing.Update([](lychee::Drawing& value) { value.Cancel(); });
    return true;
  }
  if (!(event.modifiers.control || event.modifiers.meta) || event.modifiers.alt) return false;
  if (event.key == Key::Z && !event.modifiers.shift && drawing->CanUndo()) {
    drawing.Update([](lychee::Drawing& value) { value.Undo(); });
    return true;
  }
  if (((event.key == Key::Z && event.modifiers.shift) || event.key == Key::Y) && drawing->CanRedo()) {
    drawing.Update([](lychee::Drawing& value) { value.Redo(); });
    return true;
  }
  return false;
}

[[huxerui::composable]]
View Workspace() {
  const ThemeSpec& theme = UseTheme();
  auto drawing = UseState(lychee::Drawing{});
  auto color = UseState(palette.front().value);
  auto width = UseState(6.0F);
  auto canvas_focus = UseViewHandle();
  const Color selected_color = color;
  const float brush_width = width;

  return Column {
    Text(app::strings::app_title, TextRole::Title),
    Text(app::strings::app_subtitle),
    Flow {
      Text(app::strings::tool_pen),
      ForEach(palette, [color, selected_color](const PaintColor& choice) {
        return Chip(choice.label, selected_color == choice.value)
            .OnChanged([color, value = choice.value](bool selected) { if (selected) color = value; })
            .With(Foreground(choice.value));
      }),
    }.With(Spacing(theme.spacing.small), CrossAlign(CrossAxisAlignment::Center)),
    Flow {
      Row {
        Text::Format(app::strings::brush_width, static_cast<int>(brush_width)),
        Slider(brush_width)
            .Range(1.0F, 40.0F)
            .Step(1.0F)
            .OnChanged([width](float value) { width = value; })
            .With(Frame{.width = 180.0F}, Semantics{.label = app::strings::brush_width_label}),
      }.With(Spacing(theme.spacing.small), CrossAlign(CrossAxisAlignment::Center)),
      HistoryControls(drawing, canvas_focus),
    }.With(Spacing(theme.spacing.medium), CrossAlign(CrossAxisAlignment::Center)),
    PaintingSurface(drawing, color, width, canvas_focus),
    Text(app::strings::canvas_hint).With(Foreground(theme.colors.on_surface_variant)),
    DocumentStatus(drawing),
  }.With(
      Padding(theme.spacing.large),
      Spacing(theme.spacing.small),
      CrossAlign(CrossAxisAlignment::Stretch),
      Background(theme.colors.background)
  ).On<ViewEvents::KeyIntercept>([drawing](const KeyEvent& event) {
    return HandleHistoryKey(drawing, event);
  });
}

View App() {
  return MaterialTheme { Workspace() };
}

// Not exported: nothing needs to name it. Its constructor runs at static
// initialisation, which is what registers the application.
const Application application{
    App,
    {.window = {.title = "Lychee", .initial_size = {1024.0F, 760.0F}}},
};
