import os, subprocess
for f in ["_crawler_1.txt","_crawler_2.txt","_crawler_3.txt","_crawler_4.txt","_crawler_a.txt","_crawler_b.txt","_crawler_patch.py.gz.b64","r124_part1.txt","r124_part2.txt","r124_p1.txt","r124_p2.txt","r124_p3.txt","r124_p4.txt","r124_p5.txt"]:
    p = os.path.join("ops/payload", f)
    if os.path.exists(p): os.remove(p)
p = "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/lib/components/PortraitTile.svelte"
s = open(p, encoding="utf-8").read()
s = s.replace(".ptile-trailer{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:center;z-index:1;background:#000}", ".ptile-trailer{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;object-position:center;z-index:1;background:#000}")
open(p, "w", encoding="utf-8").write(s)
subprocess.run(["git", "config", "user.name", "pally-sync"], check=True)
subprocess.run(["git", "config", "user.email", "pally-sync@users.noreply.github.com"], check=True)
subprocess.run(["git", "add", "-A"], check=True)
r = subprocess.run(["git", "commit", "-m", "r124b: landscape trailer frame, remove temp payload files"])
if r.returncode == 0:
    subprocess.run(["git", "push", "origin", "HEAD:main"], check=True)
