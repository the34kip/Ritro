#!/usr/bin/env python3
"""Site batch 2: listing hero Steam logo visibility + landscape 16:9 trailer strip on posters."""
import os

def rd(p): return open(p, encoding='utf-8').read()
def wr(p, s): open(p, 'w', encoding='utf-8').write(s)

def edit(root):
    FE = os.path.join(root, 'Ritrohub/ritrohub/RitroHUB.ir/frontend')

    p = os.path.join(FE, 'src/lib/components/ListingPage.svelte'); s = rd(p)
    old = """  let logoIdx = $state(0);
  let logoShown = $state(false);
  let logoSrc = $derived(logoCandidates[logoIdx] || '');"""
    new = """  let logoIdx = $state(0);
  let logoShown = $state(false);
  // True once every logo candidate failed to load: the text title then stands in as before.
  let logoFailed = $state(false);
  let logoSrc = $derived(logoFailed ? '' : (logoCandidates[logoIdx] || ''));"""
    if old in s:
        s = s.replace(old, new)
    old = """    heroIdx = 0;
    logoIdx = 0;
    logoShown = false;
  });
  function nextHero() { if (heroIdx < heroCandidates.length - 1) heroIdx += 1; }
  function nextLogo() { logoShown = false; if (logoIdx < logoCandidates.length - 1) logoIdx += 1; }"""
    new = """    heroIdx = 0;
    logoIdx = 0;
    logoShown = false;
    logoFailed = false;
  });
  function nextHero() { if (heroIdx < heroCandidates.length - 1) heroIdx += 1; }
  function nextLogo() {
    logoShown = false;
    if (logoIdx < logoCandidates.length - 1) logoIdx += 1;
    else logoFailed = true;
  }"""
    if old in s:
        s = s.replace(old, new)
    old = """        {#if logoSrc && !logoShown}
          <img class="dl-hero-logo" src={logoSrc} alt={listing.title} loading="eager" decoding="async" onload={() => (logoShown = true)} onerror={nextLogo} />
        {/if}"""
    new = """        {#if logoSrc && !logoFailed}
          <img class="dl-hero-logo" src={logoSrc} alt={listing.title} loading="eager" decoding="async" onload={() => (logoShown = true)} onerror={nextLogo} />
        {/if}"""
    if old in s:
        s = s.replace(old, new)
    s = s.replace('class:sr-only={logoShown && Boolean(logoSrc)}', 'class:sr-only={logoShown && !logoFailed && Boolean(logoSrc)}')
    wr(p, s)

    p = os.path.join(FE, 'src/lib/components/PortraitTile.svelte'); s = rd(p)
    old = '  .ptile-trailer{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;object-position:center;z-index:1;background:#000}'
    new = '  /* Steam trailer: a 16:9 landscape strip centred on the poster after 3s of hover. */\n  .ptile-trailer{position:absolute;top:50%;left:0;width:100%;height:auto;aspect-ratio:16/9;transform:translateY(-50%);object-fit:cover;object-position:center;z-index:3;display:block;background:#000}'
    if old in s:
        s = s.replace(old, new)
    wr(p, s)

def push(root, message):
    import subprocess, time
    subprocess.run(["git", "config", "user.name", "pally-sync"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "pally-sync@users.noreply.github.com"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=root).returncode == 0:
        print("nothing to commit"); return
    subprocess.run(["git", "commit", "-m", message], cwd=root, check=True)
    for _ in range(5):
        if subprocess.run(["git", "pull", "--rebase", "origin", "main"], cwd=root).returncode == 0 \
                and subprocess.run(["git", "push", "origin", "HEAD:main"], cwd=root).returncode == 0:
            print("pushed"); return
        time.sleep(3)
    raise SystemExit("push failed")

if __name__ == '__main__':
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    edit(root)
    print('patch2 applied')
    push(root, "site: game page hero Steam logo shows and stays, landscape 16:9 trailer on posters")
