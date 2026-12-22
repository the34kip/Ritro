#!/usr/bin/env python3
"""Release 116 fix-up: draw_library needs &mut egui::Ui for the search field's ui.put."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(ROOT, "Launcher", "src", "main.rs")


def main():
    s = open(MAIN, encoding="utf-8").read()
    old = "    fn draw_library(&mut self, ui: &egui::Ui, content: Rect) {"
    new = "    fn draw_library(&mut self, ui: &mut egui::Ui, content: Rect) {"
    if new in s:
        print("draw_library already &mut")
        return
    if s.count(old) != 1:
        print("PATCH_LAUNCHER_MUT_FAIL: signature anchor count %d" % s.count(old), file=sys.stderr)
        sys.exit(1)
    s = s.replace(old, new, 1)
    open(MAIN, "w", encoding="utf-8").write(s)
    print("draw_library signature made &mut")


if __name__ == "__main__":
    main()
