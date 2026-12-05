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
View AppearanceControls(State<std::optional<ThemeBrightness>> appearance, ViewHandle canvas_focus) {
  const ThemeSpec& theme = UseTheme();
  const std::optional<ThemeBrightness>& selected = appearance;
  return Row {
    Chip(app::strings::appearance_system, !selected.has_value())
        .OnChanged([appearance, canvas_focus](bool selected) {
          if (!selected) return;
          appearance = std::nullopt;
          canvas_focus.RequestFocus();
        }),
    Chip(app::strings::appearance_light, selected == ThemeBrightness::Light)
        .OnChanged([appearance, canvas_focus](bool selected) {
          if (!selected) return;
          appearance = ThemeBrightness::Light;
          canvas_focus.RequestFocus();
        }),
    Chip(app::strings::appearance_dark, selected == ThemeBrightness::Dark)
        .OnChanged([appearance, canvas_focus](bool selected) {
          if (!selected) return;
          appearance = ThemeBrightness::Dark;
          canvas_focus.RequestFocus();
        }),
  }.With(Spacing(theme.spacing.small), Semantics{.label = app::strings::appearance_label});
}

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
      Grow(3.0F),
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
View DocumentStatus(State<lychee::Drawing> drawing, bool compact) {
  const ThemeSpec& theme = UseTheme();
  return Flow {
    Text::Format(app::strings::stroke_count, drawing->StrokeCount()),
    Text("1200 × 800"),
    Text(app::strings::session_notice_compact).With(Semantics{.hint = app::strings::session_notice}),
  }.With(Spacing(compact ? theme.spacing.small : theme.spacing.medium),
         Foreground(theme.colors.on_surface_variant));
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
View BrushControls(State<lychee::Drawing> drawing, State<Color> color, State<float> width, ViewHandle canvas_focus) {
  const ThemeSpec& theme = UseTheme();
  const Color selected_color = color;
  const float brush_width = width;
  return Column {
    Flow {
      Text(app::strings::tool_pen),
      ForEach(palette, [color, selected_color](const PaintColor& choice) {
        return Column {
          Chip(choice.label, selected_color == choice.value)
              .OnChanged([color, value = choice.value](bool selected) { if (selected) color = value; }),
          Stack {}.With(Frame{.height = 3.0F}, Background(choice.value), CornerRadius(2.0F)),
        }.With(Spacing(2.0F), CrossAlign(CrossAxisAlignment::Stretch));
      }),
    }.With(Spacing(theme.spacing.small), CrossAlign(CrossAxisAlignment::Center)),
    Flow {
      Row {
        Text::Format(app::strings::brush_width, static_cast<int>(brush_width)),
        Slider(brush_width)
            .Range(1.0F, 40.0F)
            .Step(1.0F)
            .OnChanged([width](float value) { width = value; })
            .With(Grow(1.0F), Semantics{.label = app::strings::brush_width_label}),
      }.With(Frame{.max_width = 360.0F}, Grow(1.0F), Spacing(theme.spacing.small),
             CrossAlign(CrossAxisAlignment::Center)),
      HistoryControls(drawing, canvas_focus),
    }.With(Spacing(theme.spacing.medium), CrossAlign(CrossAxisAlignment::Center)),
  }.With(Spacing(theme.spacing.small), CrossAlign(CrossAxisAlignment::Stretch));
}

[[huxerui::composable]]
View Workspace(State<std::optional<ThemeBrightness>> appearance) {
  const ThemeSpec& theme = UseTheme();
  const bool compact = UseViewportClass() == ViewportClass::Compact;
  auto drawing = UseState(lychee::Drawing{});
  auto color = UseState(palette.front().value);
  auto width = UseState(6.0F);
  auto canvas_focus = UseViewHandle();

  return Column {
    Flow {
      Text(app::strings::app_title, TextRole::Title).With(Grow(1.0F)),
      AppearanceControls(appearance, canvas_focus),
    }.With(Spacing(theme.spacing.small), CrossAlign(CrossAxisAlignment::Center)),
    ScrollView(Column {
      BrushControls(drawing, color, width, canvas_focus),
      compact ? View{} : Column {
        Text(app::strings::app_subtitle),
        Text(app::strings::canvas_hint),
        Text(app::strings::session_notice),
      }.With(Spacing(theme.spacing.small), Foreground(theme.colors.on_surface_variant)),
    }.With(Spacing(theme.spacing.small), CrossAlign(CrossAxisAlignment::Stretch)))
        .With(Grow(1.0F), ScrollBar()),
    PaintingSurface(drawing, color, width, canvas_focus).Key("painting-surface"),
    DocumentStatus(drawing, compact),
  }.With(
      Padding(compact ? theme.spacing.medium : theme.spacing.large),
      Spacing(theme.spacing.small),
      CrossAlign(CrossAxisAlignment::Stretch),
      Background(theme.colors.background)
  ).On<ViewEvents::KeyIntercept>([drawing](const KeyEvent& event) {
    return HandleHistoryKey(drawing, event);
  });
}

View App() {
  auto appearance = UseState(std::optional<ThemeBrightness>{});
  const std::optional<ThemeBrightness>& selected = appearance;
  const ThemeBrightness brightness = selected ? *selected : UseSystemThemeBrightness();
  return MaterialTheme {
    brightness == ThemeBrightness::Dark ? MaterialDarkThemeSpec() : MaterialLightThemeSpec(),
    Workspace(appearance),
  };
}

// Not exported: nothing needs to name it. Its constructor runs at static
// initialisation, which is what registers the application.
const Application application{
    App,
    {.window = {.title = "Lychee", .initial_size = {1024.0F, 760.0F}}},
};
