import re, time, urllib.request

html = urllib.request.urlopen('https://pypi.org/simple/pyyaml/', timeout=15).read().decode('utf-8', 'ignore')
hrefs = re.findall(r'href="([^"]+)"', html)
print('total hrefs', len(hrefs))
for h in hrefs[:3]:
    print('sample:', h[:140])
cands = [h for h in hrefs if 'win_amd64' in h and 'cp312' in h]
print('cp312 win:', len(cands))
if cands:
    target = urllib.request.urljoin('https://pypi.org/simple/pyyaml/', cands[-1])
    print('target:', target[:120])
    t = time.time()
    try:
        data = urllib.request.urlopen(target, timeout=25).read()
        print('ok', len(data), 'bytes in', round(time.time() - t, 1), 's')
    except Exception as e:
        print('FAILED', type(e).__name__, str(e)[:300])
