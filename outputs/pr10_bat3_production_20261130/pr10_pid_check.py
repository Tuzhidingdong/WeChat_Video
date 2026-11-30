import json, subprocess
from pathlib import Path
out=[]
for pid in [20220,22452,14072]:
    r=subprocess.run(['powershell','-NoProfile','-Command',
        "Get-CimInstance Win32_Process -Filter 'ProcessId=%d' | Select-Object ProcessId,Name | ConvertTo-Json -Compress" % pid],
        capture_output=True,text=True,encoding='utf-8',errors='replace')
    out.append('PID %d -> %s' % (pid, r.stdout.strip() or 'NOT_FOUND'))
sp=Path(r'C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1\runtime\browser\Edge_Flow_Session.json')
if sp.is_file():
    o=json.loads(sp.read_text(encoding='utf-8'))
    out.append('FLOW_SESSION pid=%s port=%s' % (o.get('edge_pid'),o.get('remote_debugging_port')))
r=subprocess.run(['powershell','-NoProfile','-Command',
    "Get-Process sspnetCore -ErrorAction SilentlyContinue | Select-Object Id,StartTime | ConvertTo-Json -Compress"],
    capture_output=True,text=True,encoding='utf-8',errors='replace')
out.append('SSPNETCORE='+r.stdout.strip())
print('\n'.join(out))
