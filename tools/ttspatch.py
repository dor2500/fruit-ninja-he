"""Replace selected in-game announcer/combo AudioClips with Hebrew TTS (FSB5 PCM16)."""
import asyncio
import os
import struct
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "tools", "tts_cache")

CLIPS = {
    "UIVOSenseiPositive01": "סם אלטמן AI: חיתוך מושלם!",
    "UIVOSenseiPositive02": "לאאא! הכרטיסי מסך שלי! בבקשה תפסיק!",
    "UIVOSenseiPositive03": "דיוק של תשעים ותשע אחוז!",
    "UIVOSenseiPositive04": "אוי לא, שברת עוד אר טי אקס!",
    "UICritical":           "פגיעה קריטית!",
    "UICombo3Fruit":        "שלישייה!",
    "UICombo4Fruit":        "קומבו ארבע!",
    "UICombo5Fruit":        "קומבו מטורף!",
    "UICombo6Fruit":        "שישה ברצף!",
    "UICombo7Fruit":        "שבעה ברצף! אלוף!",
    "UICombo8Fruit":        "שמונה! בלתי עציר!",
    "UICombo9Fruit":        "תשעה! מדהים!",
    "UICombo10FruitPlus":   "עשרה פלוס! מטורף!",
    "UIBlitz1":             "האצת AI! שלב ראשון!",
    "UIBlitz2":             "מודל מתקדם! פי שתיים מהירות!",
    "UIBlitz3":             "אובר-קלוק! ה-AI מתחמם!",
    "UIBlitz4":             "סופר אינטליגנציה! קצב מטורף!",
    "UIBlitz5":             "מצב AGI פעיל! אל תעצרו!",
    "UIBlitz6":             "סינגולריות! שיא עולמי!",
    "UIGameStart":          "פדיקור לסם אלטמן! קדימה!",
    "UIGameOver":           "המשחק נגמר! כל הכבוד!",
}


async def _gen_mp3s():
    import edge_tts
    os.makedirs(CACHE, exist_ok=True)
    for name, text in CLIPS.items():
        mp3 = os.path.join(CACHE, f"{name}.mp3")
        if not os.path.exists(mp3):
            comm = edge_tts.Communicate(text, "he-IL-AvriNeural", rate="+12%")
            await comm.save(mp3)


def ensure_pcm_cache():
    missing = [n for n in CLIPS if not os.path.exists(os.path.join(CACHE, f"{n}.pcm"))]
    if not missing:
        return
    asyncio.run(_gen_mp3s())
    for name in missing:
        mp3 = os.path.join(CACHE, f"{name}.mp3")
        pcm = os.path.join(CACHE, f"{name}.pcm")
        subprocess.run([
            "ffmpeg", "-y", "-i", mp3,
            "-af", "silenceremove=start_periods=1:start_threshold=-45dB",
            "-ar", "44100", "-ac", "1", "-f", "s16le", pcm
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def make_fsb5_pcm16(pcm_bytes: bytes, freq: int = 44100, channels: int = 1) -> tuple[bytes, float]:
    """Wrap raw s16le mono/stereo PCM into a valid FSB5 PCM16 container."""
    n_samples = len(pcm_bytes) // (2 * channels)
    pad = (-len(pcm_bytes)) % 16
    pcm_padded = pcm_bytes + b"\x00" * pad

    # FSB5 header (60 bytes): mode=2 (PCM16), freq_code=8 (44100 Hz)
    hdr = struct.pack(
        "<4sIIIIIIQ16sQ",
        b"FSB5",
        1,              # version
        1,              # numSamples
        8,              # sampleHeadersSize
        0,              # nameTableSize
        len(pcm_padded),# dataSize
        2,              # mode: FMOD_SOUND_FORMAT_PCM16
        0,              # zero
        b"\x00" * 16,   # hash
        0,              # dummy
    )
    freq_code = 8  # 44100 Hz
    ch_code = 0 if channels == 1 else 1
    sample_hdr = ((n_samples & 0x3FFFFFFF) << 34) | (ch_code << 5) | (freq_code << 1)
    return hdr + struct.pack("<Q", sample_hdr) + pcm_padded, n_samples / float(freq)


def apply(env, res_bytes: bytes, log=print) -> tuple[bytes, int]:
    ensure_pcm_cache()
    res_buf = bytearray(res_bytes)
    done = 0
    for o in env.objects:
        if o.type.name != "AudioClip":
            continue
        name = o.peek_name()
        if name not in CLIPS:
            continue
        pcm = open(os.path.join(CACHE, f"{name}.pcm"), "rb").read()
        fsb, dur = make_fsb5_pcm16(pcm, freq=44100, channels=1)
        # Align append offset to 16 bytes
        if len(res_buf) % 16:
            res_buf.extend(b"\x00" * (16 - len(res_buf) % 16))
        off = len(res_buf)
        res_buf.extend(fsb)

        tree = o.read_typetree()
        tree["m_CompressionFormat"] = 0  # PCM
        tree["m_BitsPerSample"] = 16
        tree["m_Channels"] = 1
        tree["m_Frequency"] = 44100
        tree["m_Length"] = float(dur)
        tree["m_Resource"]["m_Offset"] = off
        tree["m_Resource"]["m_Size"] = len(fsb)
        o.save_typetree(tree)
        done += 1
    log(f"ttspatch: {done} AudioClips replaced with Hebrew TTS")
    return bytes(res_buf), done
