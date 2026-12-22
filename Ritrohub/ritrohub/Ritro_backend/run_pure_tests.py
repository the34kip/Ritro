import importlib.util, sys, tempfile, traceback, pathlib, types
ROOT = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT))
failures = 0
for name in sys.argv[2:]:
    path = (ROOT / 'tests' / name).resolve()
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as exc:
        print(f"IMPORT FAIL {name}: {type(exc).__name__}: {exc}")
        failures += 1
        continue
    for tname, fn in sorted(vars(mod).items()):
        if tname.startswith('test_') and callable(fn):
            try:
                if fn.__code__.co_argcount == 1:
                    with tempfile.TemporaryDirectory() as td:
                        fn(pathlib.Path(td))
                else:
                    fn()
                print(f"ok   {name}::{tname}")
            except Exception as exc:
                failures += 1
                print(f"FAIL {name}::{tname}: {type(exc).__name__}: {exc}")
                traceback.print_exc()
print("FAILURES:", failures)
sys.exit(1 if failures else 0)
