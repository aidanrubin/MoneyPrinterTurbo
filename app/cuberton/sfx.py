"""The Cuberton sound-effect library (Paste 8 Step D, plus the research audit's extras).

Write-once files in assets/cuberton/sfx/. If Aidan supplies a file with the
same name it is used as is; otherwise it is synthesized here with ffmpeg and
recorded in build_manifest.json as sfx-synthesized. No music. No chant.

The research audit found top shorts use more sound effects than Cuberton's
first pastes did, so the library covers the common gag beats: impacts, pops,
whooshes, a dog bark, a whistle, door slams, bubbles, a record-scratch style
stop, and a room-tone bed so cuts never drop into digital silence.
"""

import json
import os
import subprocess

from app.cuberton import assets

# name -> ffmpeg lavfi source + filters (48 kHz mono). Deterministic: same file every build.
RECIPES = {
    # Paste 8 (Episode 6 / 7): tick is loopable, usable slowed down, overlaps across heads.
    "tick": "aevalsrc='0.9*sin(2*PI*2600*t)*exp(-t*90)+0.5*sin(2*PI*5200*t)*exp(-t*160)':d=0.06:s=48000",
    "bing": "aevalsrc='0.6*sin(2*PI*1568*t)*exp(-t*5)+0.35*sin(2*PI*2349*t)*exp(-t*7)+0.2*sin(2*PI*3136*t)*exp(-t*9)':d=0.9:s=48000",
    "poof": "anoisesrc=d=0.6:c=pink:a=0.8:r=48000,bandpass=f=900:width_type=h:w=1400,"
            "afade=t=in:d=0.02,afade=t=out:st=0.08:d=0.52",
    "bonk": "aevalsrc='0.9*sin(2*PI*(220-120*t)*t)*exp(-t*14)+0.3*sin(2*PI*90*t)*exp(-t*20)':d=0.35:s=48000",
    # Research extras.
    "pop": "aevalsrc='0.8*sin(2*PI*(500+2400*t)*t)*exp(-t*45)':d=0.09:s=48000",
    "thud": "anoisesrc=d=0.25:c=brown:a=0.9:r=48000,lowpass=f=180,afade=t=out:st=0.01:d=0.24",
    "whoosh": "anoisesrc=d=0.45:c=pink:a=0.6:r=48000,bandpass=f=1200:width_type=h:w=1800,"
              "afade=t=in:d=0.2,afade=t=out:st=0.2:d=0.25",
    "stamp": "anoisesrc=d=0.12:c=white:a=0.9:r=48000,lowpass=f=1500,afade=t=out:st=0.005:d=0.115",
    "ding": "aevalsrc='0.7*sin(2*PI*1320*t)*exp(-t*4)':d=0.6:s=48000",
    "bark": "aevalsrc='0.8*sin(2*PI*(520-260*t)*t+2*sin(2*PI*90*t))*exp(-t*9)*(1-exp(-t*300))':d=0.22:s=48000,"
            "lowpass=f=2500",
    "whistle": "aevalsrc='0.5*sin(2*PI*(2900+120*sin(2*PI*28*t))*t)*(1-exp(-t*60))*exp(-max(0,t-0.45)*20)':d=0.6:s=48000",
    "snip": "aevalsrc='0.7*sin(2*PI*4200*t)*exp(-t*120)':d=0.05:s=48000",
    "door": "anoisesrc=d=0.3:c=brown:a=1.0:r=48000,lowpass=f=300,afade=t=out:st=0.02:d=0.28",
    "boing": "aevalsrc='0.7*sin(2*PI*(180+140*sin(2*PI*9*t))*t)*exp(-t*4)':d=0.7:s=48000",
    "sizzle": "anoisesrc=d=1.2:c=white:a=0.25:r=48000,highpass=f=3000,tremolo=f=11:d=0.6",
    "bubble": "aevalsrc='0.6*sin(2*PI*(300+900*t*t*40)*t)*exp(-t*25)':d=0.12:s=48000",
    "deflate": "aevalsrc='0.4*sin(2*PI*(420-300*t)*t)*(1-t/0.8)':d=0.8:s=48000,"
               "lowpass=f=1200",
    "scratch": "anoisesrc=d=0.35:c=white:a=0.6:r=48000,bandpass=f=2000:width_type=h:w=2500,"
               "afade=t=out:st=0.05:d=0.3,vibrato=f=18:d=0.8",
    "click": "aevalsrc='0.8*sin(2*PI*1800*t)*exp(-t*200)':d=0.03:s=48000",
    "slam": "anoisesrc=d=0.4:c=brown:a=1.0:r=48000,lowpass=f=220,afade=t=out:st=0.01:d=0.39",
    "chime": "aevalsrc='0.4*sin(2*PI*1046*t)*exp(-t*2)+0.3*sin(2*PI*1318*t)*exp(-t*2.5)':d=1.6:s=48000",
    # Common sheet cues (Dec 4): every name the prompt importer maps to has a recipe here.
    "paper": "anoisesrc=d=0.3:c=white:a=0.5:r=48000,bandpass=f=4000:width_type=h:w=3000,tremolo=f=30:d=0.7,"
             "afade=t=out:st=0.05:d=0.25",
    "rip": "anoisesrc=d=0.4:c=white:a=0.7:r=48000,bandpass=f=3000:width_type=h:w=3500,tremolo=f=60:d=0.9,"
           "afade=t=out:st=0.25:d=0.15",
    "creak": "aevalsrc='0.5*sin(2*PI*(140+40*sin(2*PI*3*t))*t)*(0.6+0.4*sin(2*PI*35*t))':d=0.7:s=48000,"
             "afade=t=in:d=0.05,afade=t=out:st=0.5:d=0.2",
    "hum": "aevalsrc='0.25*sin(2*PI*110*t)+0.1*sin(2*PI*220*t)':d=1.5:s=48000,afade=t=in:d=0.2,afade=t=out:st=1.2:d=0.3",
    "sniff": "anoisesrc=d=0.25:c=pink:a=0.5:r=48000,bandpass=f=2500:width_type=h:w=2000,afade=t=in:d=0.1,"
             "afade=t=out:st=0.15:d=0.1",
    "steps": "aevalsrc='0.8*sin(2*PI*120*t)*exp(-mod(t,0.3)*40)':d=1.2:s=48000,lowpass=f=600",
    "wind": "anoisesrc=d=2:c=pink:a=0.35:r=48000,bandpass=f=500:width_type=h:w=600,tremolo=f=0.7:d=0.5,"
            "afade=t=in:d=0.4,afade=t=out:st=1.5:d=0.5",
    "murmur": "anoisesrc=d=2:c=brown:a=0.5:r=48000,bandpass=f=350:width_type=h:w=400,tremolo=f=4:d=0.6,"
              "afade=t=in:d=0.3,afade=t=out:st=1.5:d=0.5",
    "gasp": "anoisesrc=d=0.35:c=pink:a=0.7:r=48000,bandpass=f=1800:width_type=h:w=2000,afade=t=in:d=0.05,"
            "afade=t=out:st=0.15:d=0.2",
    "ahem": "aevalsrc='0.6*sin(2*PI*(180-40*t)*t)*exp(-mod(t,0.22)*12)':d=0.45:s=48000,lowpass=f=1200",
    "zipper": "anoisesrc=d=0.4:c=white:a=0.6:r=48000,highpass=f=2000,tremolo=f=80:d=1.0,afade=t=out:st=0.3:d=0.1",
    "splash": "anoisesrc=d=0.6:c=white:a=0.8:r=48000,bandpass=f=1500:width_type=h:w=3000,afade=t=out:st=0.05:d=0.55",
    "drip": "aevalsrc='0.7*sin(2*PI*(900+1600*t)*t)*exp(-t*50)':d=0.08:s=48000",
    "reel": "aevalsrc='0.6*sin(2*PI*2200*t)*exp(-mod(t,0.04)*90)':d=0.8:s=48000",
    "crack": "anoisesrc=d=0.15:c=white:a=1.0:r=48000,highpass=f=800,afade=t=out:st=0.005:d=0.145",
    "coin": "aevalsrc='0.5*sin(2*PI*2637*t)*exp(-t*12)+0.3*sin(2*PI*3951*t)*exp(-t*15)':d=0.4:s=48000",
    "heartbeat": "aevalsrc='0.9*sin(2*PI*55*t)*(exp(-mod(t,0.8)*25)+exp(-mod(t-0.22,0.8)*25)*0.7)':d=1.6:s=48000,"
                 "lowpass=f=200",
    "snore": "anoisesrc=d=1.6:c=brown:a=0.6:r=48000,lowpass=f=400,tremolo=f=0.6:d=0.95",
    "jingle": "aevalsrc='0.3*sin(2*PI*3500*t)*exp(-mod(t,0.12)*30)+0.2*sin(2*PI*4700*t)*exp(-mod(t,0.09)*30)':d=0.6:s=48000",
    "engine": "aevalsrc='0.4*sin(2*PI*60*t+3*sin(2*PI*30*t))':d=1.5:s=48000,lowpass=f=500,afade=t=in:d=0.3,"
              "afade=t=out:st=1.1:d=0.4",
    "munch": "anoisesrc=d=0.6:c=brown:a=0.8:r=48000,lowpass=f=900,tremolo=f=6:d=1.0",
    "hiss": "anoisesrc=d=0.5:c=white:a=0.4:r=48000,highpass=f=4000,afade=t=in:d=0.05,afade=t=out:st=0.3:d=0.2",
    "clack": "aevalsrc='0.8*sin(2*PI*900*t)*exp(-t*90)':d=0.06:s=48000,highpass=f=300",
    # Guest part 2 (reviewer audit 3, Dec 8): part 1 skipped these cues. All synthesized here, original.
    "clock_bong": "aevalsrc='0.6*sin(2*PI*196*t)*exp(-t*1.1)+0.3*sin(2*PI*392*t)*exp(-t*1.6)"
                  "+0.18*sin(2*PI*523*t)*exp(-t*2.2)+0.12*sin(2*PI*741*t)*exp(-t*3)':d=2.4:s=48000",
    "low_bong": "aevalsrc='0.7*sin(2*PI*98*t)*exp(-t*1.4)+0.25*sin(2*PI*196*t)*exp(-t*2)':d=1.8:s=48000",
    "paw_taps": "aevalsrc='0.7*sin(2*PI*700*t)*(exp(-mod(t,0.11)*70))*lt(t,0.44)':d=0.5:s=48000,lowpass=f=2200",
    "whine": "aevalsrc='0.35*sin(2*PI*(900+180*sin(2*PI*1.6*t))*t)*(1-exp(-t*20))*exp(-max(0,t-0.5)*5)':d=0.9:s=48000,"
             "lowpass=f=2500",
    "boings_bg": "aevalsrc='0.22*sin(2*PI*(170+120*sin(2*PI*9*mod(t,0.37)))*t)*exp(-mod(t,0.37)*6)"
                 "+0.16*sin(2*PI*(230+150*sin(2*PI*8*mod(t+0.19,0.53)))*t)*exp(-mod(t+0.19,0.53)*6)':d=2.0:s=48000,"
                 "lowpass=f=1800,afade=t=out:st=1.4:d=0.6",
    # Room tone: a very quiet bed (about -50 LUFS after the mix) under every non-black frame.
    "room_tone": "anoisesrc=d=8:c=brown:a=0.02:r=48000,lowpass=f=600,highpass=f=60",
}

PASTE8_SFX = ("tick", "bing", "poof", "bonk")
SFX_NAMES = tuple(RECIPES)


def sfx_dir() -> str:
    return os.path.join(assets.assets_root(), "sfx")


def sfx_path(name: str) -> str:
    name = os.path.splitext(os.path.basename(name))[0]
    return os.path.join(sfx_dir(), f"{name}.wav")


def sfx_files() -> list[str]:
    return [sfx_path(n) for n in SFX_NAMES]


def build_missing() -> list[str]:
    """Synthesize every missing sound; never overwrite an existing file."""
    os.makedirs(sfx_dir(), exist_ok=True)
    made = []
    for name, recipe in RECIPES.items():
        out = sfx_path(name)
        if os.path.exists(out):
            continue
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", recipe, "-ac", "1", "-ar", "48000",
                        "-c:a", "pcm_s16le", out], check=True)
        made.append(out)
    if made:
        path = assets.manifest_path()
        manifest = {}
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                manifest = json.load(f)
        for out in made:
            manifest.setdefault("sfxs", {})[os.path.basename(out)] = {"kind": "sfx-synthesized",
                                                                    "recipe": RECIPES[os.path.splitext(os.path.basename(out))[0]]}
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)
    return made


def resolve(name: str) -> str:
    """Path for an sfx cue's file name (tick.wav, tick, sfx/tick.wav, or a full path)."""
    if os.path.isabs(name) and os.path.isfile(name):
        return name
    path = sfx_path(name)
    if not os.path.isfile(path):
        build_missing()
    if not os.path.isfile(path):
        raise FileNotFoundError(f"sfx '{name}' not found and has no recipe (known: {', '.join(SFX_NAMES)})")
    return path
