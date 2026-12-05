import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "platform/ios/Scripts/package_mcpp_core.py"
SPEC = importlib.util.spec_from_file_location("package_mcpp_core", SCRIPT)
CORE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(CORE)


class LinkClosureTests(unittest.TestCase):
    @unittest.skipUnless(all(shutil.which(tool) for tool in ("ninja", "cc", "ar")), "needs Ninja, cc and ar")
    def test_current_link_closure_can_be_relinked_with_the_shell_entry(self):
        with tempfile.TemporaryDirectory(prefix="lychee ios core ") as temporary:
            build = Path(temporary).resolve()
            sources = {
                "current/layout": "int current(void) { return 40; }",
                "stale/layout": "int current(void) { return -999; }",
                "other/main": "int other(void) { return 2; }",
                "ios/main": "int main(void) { return 0; }",
                "runtime/value": "int runtime(void) { return 3; }",
            }
            entries = []
            for name, text in sources.items():
                source = build / "src" / f"{name}.c"
                obj = build / "obj" / f"{name}.o"
                source.parent.mkdir(parents=True, exist_ok=True)
                obj.parent.mkdir(parents=True, exist_ok=True)
                source.write_text(text, encoding="utf-8")
                arguments = [shutil.which("cc"), "-c", str(source), "-o", str(obj)]
                subprocess.run(arguments, check=True, capture_output=True)
                entries.append({"directory": str(build), "file": str(source), "arguments": arguments})
            subprocess.run(["ar", "rcs", str(build / "obj/runtime.a"), str(build / "obj/runtime/value.o")],
                           check=True, capture_output=True)
            (build / "bin").mkdir()
            (build / "build.ninja").write_text(
                "rule link\n  command = cc $in obj/runtime.a -o $out\n"
                "build bin/Lychee: link obj/current/layout.o obj/other/main.o obj/ios/main.o"
                " | obj/runtime.a || obj/stale/layout.o\n", encoding="utf-8")
            compile_db = build / "compile_commands.json"
            compile_db.write_text(json.dumps(entries), encoding="utf-8")
            subprocess.run(["ninja", "-C", str(build), "bin/Lychee"], check=True, capture_output=True)

            inputs = CORE._query_inputs(shutil.which("ninja"), build, "bin/Lychee")
            entry = CORE._entry_object(compile_db, build / "src/ios/main.c")
            members = CORE.select_link_members(inputs, build, entry)
            caller = build / "shell.c"
            caller.write_text(
                "#include <stdio.h>\nint current(void); int other(void); int runtime(void);\n"
                "int main(void) { printf(\"%d\\n\", current() + other() + runtime()); return 0; }\n",
                encoding="utf-8")
            executable = build / "shell"
            subprocess.run(["cc", str(caller), *map(str, members), "-o", str(executable)],
                           check=True, capture_output=True)
            result = subprocess.run([str(executable)], check=True, capture_output=True, text=True)
            self.assertEqual(result.stdout, "45\n")

    def test_repeated_direct_link_input_fails_closed(self):
        build = Path("/build").resolve()
        with self.assertRaisesRegex(ValueError, "repeats input"):
            CORE.select_link_members(["obj/layout.o", "obj/layout.o"], build, build / "entry.o")

    def test_entry_mapping_must_belong_to_the_current_link_edge(self):
        build = Path("/build").resolve()
        with self.assertRaisesRegex(ValueError, "does not contain the shell entry"):
            CORE.select_link_members(["obj/layout.o"], build, build / "obj/old-entry.o")

    def test_ambiguous_entry_compile_commands_fail_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary).resolve()
            source = build / "main.mm"
            database = build / "compile_commands.json"
            database.write_text(json.dumps([
                {"directory": str(build), "file": str(source), "arguments": ["cc", "-o", output]}
                for output in ("obj/current/main.o", "obj/other-context/main.o")
            ]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "got 2"):
                CORE._entry_object(database, source)


if __name__ == "__main__":
    unittest.main()
