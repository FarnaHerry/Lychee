import std;
import huxerui;
import lychee.canvas;
import mcpplibs.mtest;

using namespace huxerui;
using namespace lychee;
using namespace mcpplibs::mtest;

UTest letterboxing{"paper keeps its aspect ratio in wide and tall windows", [] {
  const auto wide = FitCanvas({1600.0F, 832.0F});
  expect(eq(wide.scale, 1.0F));
  expect(eq(wide.paper, Rect{200.0F, 16.0F, 1200.0F, 800.0F}));
  expect(eq(wide.ToDocument({800.0F, 416.0F}), Point{600.0F, 400.0F}));

  const auto tall = FitCanvas({1232.0F, 1200.0F});
  expect(eq(tall.scale, 1.0F));
  expect(eq(tall.paper, Rect{16.0F, 200.0F, 1200.0F, 800.0F}));
  expect(eq(tall.ToDocument({616.0F, 600.0F}), Point{600.0F, 400.0F}));
}};

UTest resizing{"resizing preserves document coordinates and relative brush scale", [] {
  const auto small = FitCanvas({632.0F, 432.0F});
  const auto large = FitCanvas({2432.0F, 1632.0F});
  expect(eq(small.scale, 0.5F));
  expect(eq(large.scale, 2.0F));
  expect(eq(small.ToDocument({166.0F, 116.0F}), Point{300.0F, 200.0F}));
  expect(eq(large.ToDocument({616.0F, 416.0F}), Point{300.0F, 200.0F}));
}};

UTest outside{"captured outside samples are not clamped into lines along the paper edge", [] {
  const auto viewport = FitCanvas({1232.0F, 832.0F});
  expect(eq(viewport.ToDocument({6.0F, 416.0F}), Point{-10.0F, 400.0F}));
  expect(eq(viewport.ToDocument({1226.0F, 826.0F}), Point{1210.0F, 810.0F}));
  expect(!viewport.paper.Contains({6.0F, 416.0F}));
}};

UTest collapsed{"a collapsed window has no drawable or hittable paper", [] {
  for (const Size size : {Size{0.0F, 0.0F}, Size{32.0F, 800.0F}, Size{1200.0F, 24.0F}}) {
    const auto viewport = FitCanvas(size);
    expect(eq(viewport.scale, 0.0F));
    expect(viewport.paper.IsEmpty());
  }
}};
