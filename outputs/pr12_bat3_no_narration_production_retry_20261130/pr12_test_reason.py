import sys, tempfile, json
from pathlib import Path
D=Path(r'C:\Users\Administrator\AppData\Local\Temp\opencode\pr12-bat3-no-narration-run-20261130')
sys.path.insert(0,str(D/'src')); sys.path.insert(0,str(D/'tests'))
import test_micro_visual_summary_and_cli as T
from wechat_video.micro_visual_pipeline import run_literature_micro_visual
for name, override in [('plain',None),('override',T.TITLE_A)]:
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        T._write_summary_run(root)
        deps,calls=T._make_deps(root)
        if override:
            deps['load_config']=lambda _r: {**T.FLOW_CONFIG,'draft_title_override':override}
        res=run_literature_micro_visual(root,deps=deps,run_id='run-001')
        print(name,json.dumps({k:res.get(k) for k in ['state','reason','job_id','draft_title']},ensure_ascii=False)[:1200])
