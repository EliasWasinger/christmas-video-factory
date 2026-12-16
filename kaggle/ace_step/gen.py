"""Kaggle GPU job: sing a carol with ACE-Step 1.5 in "cover" mode over our own karaoke track,
so the melody, key and tempo come from the real score and only voice/arrangement are generated.
Inputs (Kaggle dataset): karaoke.wav, job.json. Outputs: /kaggle/working/*.wav + ace_log.txt."""
import glob
import json
import os
import subprocess
import sys

ACE_REPO = "https://github.com/ace-music/ace-step-1.5"
ACE_SHA = "2e59c9d00d62c86ddb3d3b779203a20663f001f7"   # pinned, MIT
HF_MAIN = ("ACE-Music/Ace-Step1.5", "19671f406d603126926c1b7e2adc169acbcade22")  # MIT weights
WORK, ACE = "/kaggle/working", "/tmp/ace"


def sh(cmd: str) -> None:
    print("+", cmd, flush=True)
    subprocess.run(cmd, shell=True, check=True)


src = glob.glob("/kaggle/input/**/karaoke.wav", recursive=True)[0]
job = json.load(open(glob.glob("/kaggle/input/**/job.json", recursive=True)[0]))
sh("nvidia-smi --query-gpu=name,memory.total --format=csv")
sh(f"git clone -q {ACE_REPO} {ACE} && git -C {ACE} checkout -q {ACE_SHA}")
# The T4 is pre-Ampere: ACE-Step hardcodes float16 there, which overflows into NaN latents.
# At this commit ACESTEP_DTYPE is only mentioned in an error hint, so force float32 in the source.
orch = f"{ACE}/acestep/core/generation/handler/init_service_orchestrator.py"
code = open(orch).read()
assert code.count("self.dtype = torch.float16\n") == 1, "dtype line moved; re-check the patch"
open(orch, "w").write(code.replace("self.dtype = torch.float16\n", "self.dtype = torch.float32\n"))
sh(f"pip install -q uv && cd {ACE} && uv sync -q")
sh(f"cd {ACE} && .venv/bin/python -c \"from huggingface_hub import snapshot_download as d; "
   f"d('{HF_MAIN[0]}', revision='{HF_MAIN[1]}', local_dir='checkpoints')\"")

runner = f"""
import json, shutil, sys
sys.path.insert(0, {ACE!r})
from acestep.handler import AceStepHandler
from acestep.llm_inference import LLMHandler
from acestep.inference import GenerationParams, GenerationConfig, generate_music
job = json.loads({json.dumps(json.dumps(job))})
dit, llm = AceStepHandler(), LLMHandler()
dit.initialize_service(project_root={ACE!r}, config_path="acestep-v15-turbo", device="cuda", offload_to_cpu=True)
llm.initialize(checkpoint_dir={ACE!r} + "/checkpoints", lm_model_path="acestep-5Hz-lm-1.7B", backend="pt", device="cuda", offload_to_cpu=True)
for s in job["strengths"]:
    p = GenerationParams(task_type="cover", src_audio={src!r}, caption=job["caption"], lyrics=job["lyrics"],
                         audio_cover_strength=s, vocal_language=job["language"], bpm=job["bpm"],
                         keyscale=job["key"], duration=job["duration"], inference_steps=8, shift=3.0, seed=job.get("seed", 42))
    r = generate_music(dit, llm, p, GenerationConfig(batch_size=1, audio_format="wav"), save_dir={WORK!r} + "/raw")
    if not r.success:
        print("[ace] FAILED", s, r.error, flush=True)
        continue
    for i, a in enumerate(r.audios):
        out = f"{WORK}/ace_s{{int(s * 100)}}_{{i}}.wav"
        shutil.copy(a["path"], out)
        print("[ace] wrote", out, "seed", a["params"].get("seed"), flush=True)
"""
open(f"{ACE}/run_job.py", "w").write(runner)
sh(f"cd {ACE} && .venv/bin/python run_job.py 2>&1 | tee {WORK}/ace_log.txt")
sh(f"rm -rf {WORK}/raw; ls -la {WORK}")
