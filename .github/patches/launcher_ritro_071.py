from pathlib import Path

p = Path('LauncherQt/ritro_launcher/ritro_layer.py')
s = p.read_text(encoding='utf-8')
old = 'result.message = "بازی استیم دست نخورد؛ لایه ریترو روی بازی استیم اعمال نمیشود."'
new = 'result.message = "بازی ریترو دست نخورد؛ لایه ریترو روی بازی ریترو اعمال نمیشود."'
assert old in s, 'steam-game message not found'
s = s.replace(old, new, 1)
p.write_text(s, encoding='utf-8')

v = Path('LauncherQt/ritro_launcher/__init__.py')
t = v.read_text(encoding='utf-8')
assert 'APP_VERSION = "0.4.0"' in t, 'version 0.4.0 not found'
v.write_text(t.replace('APP_VERSION = "0.4.0"', 'APP_VERSION = "0.4.1"', 1), encoding='utf-8')

import ast, re
bad = []
for f in sorted(Path('LauncherQt/ritro_launcher').rglob('*.py')):
    tree = ast.parse(f.read_text(encoding='utf-8'))
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str):
                docs.add(id(node.body[0].value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            if re.search(r'استیم|Стим|стим', node.value):
                bad.append((str(f), node.value))
assert not bad, bad
print('launcher patch applied: message renamed, version 0.4.1')
