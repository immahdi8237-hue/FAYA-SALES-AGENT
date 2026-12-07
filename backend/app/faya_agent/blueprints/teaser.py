"""Teaser/advertising builder: a playable HTML preview of the spot plus the production pack.

The agent does not pretend to have rendered a video it cannot render. It produces what is genuinely
producible offline — an animated HTML/CSS preview at the requested duration, the narration script,
headline variants, a shot-by-shot storyboard, timed caption cues, and the exact ffmpeg recipe an
operator runs to turn the preview into an MP4.
"""
from __future__ import annotations

from string import Template

from app.faya_agent.blueprints import common
from app.faya_agent.requirements import BuildContext

_HTML_T = Template('''<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>پیش‌نمایش تیزر — $brand</title>
<link rel="stylesheet" href="teaser.css">
</head>
<body>
<div class="stage" id="stage" data-duration="$seconds">
  <section class="scene is-active" data-scene="1">
    <p class="kicker">$channel</p>
    <h1 class="line">$hook</h1>
  </section>
  <section class="scene" data-scene="2">
    <h2 class="line">$message</h2>
  </section>
  <section class="scene" data-scene="3">
    <h2 class="line">$proof</h2>
    <p class="sub">$audience</p>
  </section>
  <section class="scene" data-scene="4">
    <p class="brandname">$brand</p>
    <a class="cta">$cta</a>
    <p class="contact">$contact</p>
  </section>
  <div class="progress"><span id="bar"></span></div>
  <button id="replay" class="replay" type="button">پخش دوباره</button>
</div>
<script src="teaser.js"></script>
</body>
</html>
''')

_CSS_T = Template(''':root { --brand: $primary; --ink: #0f1620; }
* { box-sizing: border-box; }
body { margin: 0; background: #000; font-family: Vazirmatn, Tahoma, sans-serif; }
.stage { position: relative; width: min(100vw, 1080px); aspect-ratio: 16 / 9; margin: 0 auto; overflow: hidden; background: linear-gradient(135deg, var(--brand), #0f1620); color: #fff; }
.scene { position: absolute; inset: 0; display: grid; place-content: center; text-align: center; padding: 6% 8%; opacity: 0; transform: translateY(18px) scale(.98); transition: opacity .5s ease, transform .5s ease; }
.scene.is-active { opacity: 1; transform: none; }
.kicker { letter-spacing: .12em; font-size: clamp(12px, 1.6vw, 18px); opacity: .8; margin: 0 0 12px; }
h1, h2 { margin: 0; font-size: clamp(22px, 4.4vw, 54px); line-height: 1.35; }
.sub, .contact { font-size: clamp(13px, 2vw, 22px); opacity: .88; }
.brandname { font-size: clamp(26px, 5vw, 64px); font-weight: 800; margin: 0 0 18px; }
.cta { display: inline-block; background: #fff; color: var(--brand); padding: 12px 26px; border-radius: 12px; font-weight: 800; font-size: clamp(14px, 2vw, 24px); }
.progress { position: absolute; inset-inline: 0; bottom: 0; height: 4px; background: rgba(255,255,255,.2); }
.progress span { display: block; height: 100%; width: 0; background: #fff; }
.replay { position: absolute; top: 12px; inset-inline-start: 12px; background: rgba(0,0,0,.35); color: #fff; border: 1px solid rgba(255,255,255,.4); border-radius: 10px; padding: 6px 12px; cursor: pointer; font: inherit; }
''')

_JS_T = Template('''// پخش‌کننده پیش‌نمایش: صحنه‌ها را در مدت $seconds ثانیه جابه‌جا می‌کند.
const scenes = [...document.querySelectorAll(".scene")];
const bar = document.getElementById("bar");
const stage = document.getElementById("stage");
const duration = (Number(stage.dataset.duration) || $seconds) * 1000;
let timer = null;

function play() {
  let index = 0;
  scenes.forEach((s, i) => s.classList.toggle("is-active", i === 0));
  const per = duration / scenes.length;
  const started = Date.now();
  clearInterval(timer);
  timer = setInterval(() => {
    const ratio = Math.min(1, (Date.now() - started) / duration);
    bar.style.width = (ratio * 100).toFixed(1) + "%";
    const next = Math.min(scenes.length - 1, Math.floor((Date.now() - started) / per));
    if (next !== index) {
      index = next;
      scenes.forEach((s, i) => s.classList.toggle("is-active", i === index));
    }
    if (ratio >= 1) {
      clearInterval(timer);
    }
  }, 60);
}

document.getElementById("replay").addEventListener("click", play);
play();
''')


def build(ctx: BuildContext) -> dict[str, str]:
    seconds = _seconds(ctx)
    brand = ctx.value("brand_name")
    primary = _hex(ctx)
    hook = ctx.params.get("hook") or _hook(ctx)
    message = ctx.value("key_message")
    cta = ctx.value("cta_text")
    audience = ctx.value("audience")
    channel = ctx.optional("channel", "کانال انتشار: ⟪مقدار لازم: کانال انتشار⟫")
    contact = ctx.value("contact_channel")
    sub = dict(brand=brand, seconds=seconds, hook=hook, message=message, cta=cta,
               audience=audience, channel=channel, contact=contact, primary=primary,
               proof=ctx.params.get("proof", ""))

    files = {
        "teaser/index.html": _HTML_T.substitute(hook=hook, message=message, audience=audience,
                                                cta=cta, brand=brand, contact=contact,
                                                channel=channel, seconds=seconds,
                                                proof=sub["proof"] or "—"),
        "teaser/teaser.css": _CSS_T.substitute(primary=primary),
        "teaser/teaser.js": _JS_T.substitute(seconds=seconds),
        "copy/script.md": _script(ctx, seconds),
        "copy/headlines.md": _headlines(ctx),
        "storyboard/storyboard.md": _storyboard(ctx, seconds),
        "captions/teaser.srt": _srt(ctx, seconds),
        "docs/render-guide.md": _render_guide(seconds),
        "docs/caption-policy.md": (
            "# زیرنویس و دسترس‌پذیری\n\n"
            "- همه جملات گفتار باید زیرنویس داشته باشند (بیشتر مخاطبان بی‌صدا می‌بینند).\n"
            "- کنتراست متن روی پس‌زمینه حداقل ۴.۵ باشد.\n"
            "- در نسخه ۹:۱۶، متن‌ها در حاشیه امن عمودی قرار گیرند.\n"
        ),
        "assets/brief.json": _brief_json(ctx, seconds),
    }
    files["README.md"] = common.readme(ctx, [
        "فایل `teaser/index.html` را در مرورگر باز کنید تا پیش‌نمایش متحرک را ببینید",
        "برای گرفتن خروجی ویدئو، دستورهای `docs/render-guide.md` را اجرا کنید",
        "متن‌ها را از `copy/script.md` و `copy/headlines.md` به صدا/تصویر نهایی منتقل کنید",
    ], [
        ("teaser/", "پیش‌نمایش متحرک وب در مدت درخواستی"),
        ("copy/script.md", "فیلم‌نامه و متن گوینده"),
        ("storyboard/storyboard.md", "استوری‌بورد صحنه‌به‌صحنه"),
        ("captions/teaser.srt", "زیرنویس زمان‌بندی‌شده"),
        ("docs/render-guide.md", "دستورهای تبدیل به MP4"),
        ("PARAMS.md", "پارامترهای منتظر تأیید کارفرما"),
    ])
    files["docs/BRIEF.md"] = common.brief_md(ctx)
    files["PARAMS.md"] = common.params_md(ctx)
    files["DELIVERY.md"] = common.delivery_md(ctx)
    files[".gitignore"] = common.gitignore(ctx)
    return files


def _seconds(ctx: BuildContext) -> int:
    raw = ctx.params.get("duration_seconds", "")
    digits = "".join(ch for ch in str(raw) if ch.isdigit())
    value = int(digits) if digits else 20
    return max(6, min(120, value))


def _hex(ctx: BuildContext) -> str:
    from app.faya_agent.blueprints.webapp import _css_color

    return _css_color(ctx)


def _hook(ctx: BuildContext) -> str:
    name = ctx.project_title.strip() or "پروژه شما"
    return f"{name}؛ درست، به‌موقع و قابل اتکا"


def _scenes(ctx: BuildContext, seconds: int) -> list[tuple[str, str, str]]:
    per = max(2, round(seconds / 4, 1))
    brand = ctx.value("brand_name")
    return [
        ("۱", f"هوک: {ctx.params.get('hook') or _hook(ctx)}", "تصویر باز، حرکت آرام به داخل"),
        ("۲", f"پیام اصلی: {ctx.value('key_message')}", "نمایش محصول/سرویس با کات‌های کوتاه"),
        ("۳", f"مخاطب: {ctx.value('audience')}", "نمونه کاربرد واقعی، چهره‌های مخاطب"),
        ("۴", f"دعوت به اقدام: {ctx.value('cta_text')} — {brand}", "لوگو + راه ارتباطی، فریز پایانی"),
    ], per


def _storyboard(ctx: BuildContext, seconds: int) -> str:
    scenes, per = _scenes(ctx, seconds)
    lines = [f"# استوری‌بورد تیزر — {ctx.project_title}", "",
             f"مدت: {seconds} ثانیه — نسبت تصویر پیشنهادی ۱۶:۹ و نسخه عمودی ۹:۱۶", ""]
    for i, (num, text, shot) in enumerate(scenes, 1):
        start = (i - 1) * per
        lines += [f"## صحنه {num} ({start:}s تا {round(start + per, 1)}s)", f"- تصویر: {shot}",
                  f"- صدا/متن: {text}", ""]
    lines += [
        "## یادداشت تولید",
        "- اگر تصویر/ویدئوی خام از کارفرما نرسیده، از placeholders استفاده شود و در DELIVERY ذکر شود.",
        "- موسیقی باید دارای مجز تجاری باشد؛ منبع موسیقی در مستندات ثبت شود.",
    ]
    return "\n".join(lines) + "\n"


def _script(ctx: BuildContext, seconds: int) -> str:
    scenes, _ = _scenes(ctx, seconds)
    lines = [f"# فیلم‌نامه تیزر — {ctx.project_title}", "",
             f"مدت: {seconds} ثانیه | لحن: {ctx.optional('tone', 'فناورانه و مطمئن')} | کانال: {ctx.optional('channel', '—')}", ""]
    for num, text, shot in scenes:
        lines += [f"### صحنه {num}", f"تصویر: {shot}", f"نریشن: {text}", ""]
    lines += [
        "## نسخه کوتاه (۶ ثانیه)",
        f"- {ctx.params.get('hook') or _hook(ctx)}",
        f"- {ctx.value('cta_text')}",
        "",
        "## نسخه بلند (۳۰ ثانیه)",
        "- صحنه‌های ۱ تا ۴ با یک صحنه شواهد/نمونه‌کار اضافه شود (فقط در صورت وجود مورد تأیید).",
    ]
    return "\n".join(lines) + "\n"


def _headlines(ctx: BuildContext) -> str:
    brand = ctx.value("brand_name")
    msg = ctx.value("key_message")
    rows = [
        ("تیتر اصلی", f"{brand} — {msg}"[:90]),
        ("تیتر پرسشی", f"به {msg} فکر می‌کنید؟"),
        ("تیتر عددی", "سه گام تا اجرای راهکار شما"),
        ("تیتر احساسی", f"وقت شما ارزشمندتر از آزمون‌وخطاست — {brand}"),
        ("کپشن اینستاگرام", f"{msg}\n🔗 لینک در بیو"),
        ("متن تلگرام", f"{brand} | {msg} — برای گفتگو پیام دهید."),
        ("بنر", f"{brand} | {ctx.value('cta_text')}"),
    ]
    lines = [f"# تیترها و متن‌های تبلیغاتی — {ctx.project_title}", ""]
    lines += [f"- **{k}**: {v}" for k, v in rows]
    lines += ["", "> هیچ آمار مشتری یا ادعای تأییدنشده‌ای در این متن‌ها درج نشده است.", ">"]
    return "\n".join(lines) + "\n"


def _srt(ctx: BuildContext, seconds: int) -> str:
    scenes, per = _scenes(ctx, seconds)
    out: list[str] = []

    def stamp(ms: float) -> str:
        total = int(ms)
        h, rem = divmod(total, 3600)
        m, s = divmod(rem, 60)
        return f"{h:02d}:{m:02d}:{s:02d},{int((ms - total) * 1000):03d}"

    for i, (_, text, _) in enumerate(scenes, 1):
        start = i * per
        end = start + per - 0.2
        out += [str(i), f"{stamp(start)} --> {stamp(end)}", text[:88], ""]
    return "\n".join(out) + "\n"


def _render_guide(seconds: int) -> str:
    return (
        "# تبدیل پیش‌نمایش به فایل ویدئو\n\n"
        "این فایل‌ها پیش‌نمایش وب هستند. برای گرفتن MP4 روی ماشین اجرایی:\n\n"
        "```bash\n"
        "# ۱) ضبط صفحه با مرورگر بدون سر\n"
        "ffmpeg -framerate 30 -f x11grab -video_size 1920x1080 -i :1 -t " + str(seconds) + " -c:v libx264 -preset fast raw.mp4\n"
        "# یا با puppeteer/chrome-headless برای ضبط دقیق صحنه‌ها\n\n"
        "# ۲) افزودن صدا و زیرنویس\n"
        "ffmpeg -i raw.mp4 -i voiceover.m4a -i captions/teaser.srt \\\n"
        "  -map 0:v -map 1:a -c:v libx264 -crf 20 -preset slow \\\n"
        "  -vf \"subtitles=captions/teaser.srt:force_style='FontName=Vazirmatn,Alignment=2'\" \\\n"
        "  -shortest teaser-final.mp4\n"
        "```\n\n"
        "نکات:\n"
        "- نسخه عمودی ۹:۱۶ برای ریلز: `-vf scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2`\n"
        "- صدا و موسیقی باید مجاز تجاری باشند و منبعشان ثبت شود.\n"
        "- خروجی نهایی پیش از انتشار توسط انسانی دیده و شنیده شود.\n"
    )


def _brief_json(ctx: BuildContext, seconds: int) -> str:
    import json

    return json.dumps({
        "project": ctx.project_title,
        "brand": ctx.value("brand_name"),
        "duration_seconds": seconds,
        "channel": ctx.optional("channel", ""),
        "audience": ctx.value("audience"),
        "key_message": ctx.value("key_message"),
        "cta": ctx.value("cta_text"),
        "contact": ctx.value("contact_channel"),
        "pending_parameters": [p["key"] for p in ctx.pending],
        "engine": "faya-local-builder",
    }, ensure_ascii=False, indent=2)
