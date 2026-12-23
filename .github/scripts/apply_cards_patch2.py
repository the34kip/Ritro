#!/usr/bin/env python3
from pathlib import Path
import runpy

src = Path('.github/scripts/apply_cards_patch.py').read_text(encoding='utf-8')
old = "rep('        let _ = std::fs::remove_file(&path);\\n    }\\n}', new_test)"
assert src.count(old) == 1, src.count(old)
new = (
    "assert s.rstrip().endswith('}')\n"
    "body = new_test.split('    #[test]', 1)[1]\n"
    "body = '    #[test]' + body.rsplit('}', 1)[0].rstrip() + '\\n'\n"
    "s = s.rstrip()[:-1].rstrip() + '\\n\\n' + body + '}\\n'\n"
)
src = src.replace(old, new, 1)
tmp = Path('.github/scripts/_cards_patch_run.py')
tmp.write_text(src, encoding='utf-8')
runpy.run_path(str(tmp), run_name='__main__')
