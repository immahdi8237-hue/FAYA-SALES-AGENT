"""Mobile app builder: a Flutter skeleton plus a browser-runnable PWA of the same screens.

The Flutter project is real, compilable-shaped Dart generated from the screens named in the brief, and
the PWA mirror lets the client and the reviewer see the flow immediately on any machine without the
Android/iOS toolchains. Store listings, icons and legal texts are left as declared placeholders.
"""
from __future__ import annotations

import json
from string import Template

from app.faya_agent.blueprints import common
from app.faya_agent.requirements import BuildContext, _slug

PUBSPEC_T = Template('''name: $bundle
description: $title — اپلیکیشن $brand
publish_to: "none"
version: 1.0.0+1

environment:
  sdk: ">=3.3.0 <4.0.0"

dependencies:
  flutter:
    sdk: flutter
  http: ^1.2.0

dev_dependencies:
  flutter_test:
    sdk: flutter
  flutter_lints: ^4.0.0

flutter:
  uses-material-design: true
''')

MAIN_T = Template('''import 'package:flutter/material.dart';
$screen_imports

void main() {
  runApp(const FayaApp());
}

class FayaApp extends StatelessWidget {
  const FayaApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: '$title',
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: const Color($color)),
        useMaterial3: true,
      ),
      home: const $first_screen(),
    );
  }
}
''')

SCREEN_T = Template('''import 'package:flutter/material.dart';

/// صفحه $label — بخشی از اقلام تحویل پروژه $title.
class $class_name extends StatefulWidget {
  const $class_name({super.key});

  @override
  State<$class_name> createState() => _${class_name}State();
}

class _${class_name}State extends State<$class_name> {
  final List<String> items = <String>[];

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('$label')),
      body: items.isEmpty
          ? const Center(child: Text('موردی ثبت نشده است'))
          : ListView.builder(
              itemCount: items.length,
              itemBuilder: (context, index) => ListTile(title: Text(items[index])),
            ),
$next_action
    );
  }
}
''')

PWA_INDEX_T = Template('''<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="$primary">
<title>$title</title>
<link rel="stylesheet" href="styles.css">
</head>
<body>
<div class="phone">
  <header class="app-bar"><span id="screen-title">$first_label</span></header>
  <main id="view" class="view"></main>
  <nav class="tab-bar" id="tabs"></nav>
</div>
<script src="app.js"></script>
</body>
</html>
''')

PWA_JS_T = Template('''const SCREENS = $screens_json;
const titles = document.getElementById("tabs");
const view = document.getElementById("view");
const header = document.getElementById("screen-title");
let current = SCREENS[0];

SCREENS.forEach((s) => {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.textContent = s.label;
  btn.addEventListener("click", () => open(s));
  titles.appendChild(btn);
});

function open(screen) {
  current = screen;
  header.textContent = screen.label;
  view.innerHTML = "";
  const note = document.createElement("p");
  note.className = "note";
  note.textContent = "پیش‌نمایش ساختار صفحه — داده واقعی از API پروژه بارگذاری می‌شود.";
  const list = document.createElement("ul");
  (screen.actions || []).forEach((a) => {
    const li = document.createElement("li");
    li.textContent = a;
    list.appendChild(li);
  });
  view.appendChild(note);
  view.appendChild(list);
}

open(current);
''')

PWA_CSS_T = Template('''* { box-sizing: border-box; }
body { margin: 0; background: #0e1116; font-family: Vazirmatn, Tahoma, sans-serif; display: grid; place-items: center; min-height: 100vh; }
.phone { width: min(94vw, 390px); height: min(90vh, 780px); background: #fff; border-radius: 28px; overflow: hidden; display: flex; flex-direction: column; box-shadow: 0 18px 50px rgba(0,0,0,.4); }
.app-bar { background: $primary; color: #fff; padding: 16px; font-weight: 700; }
.view { flex: 1; padding: 16px; overflow: auto; }
.note { color: #667; font-size: 14px; }
.tab-bar { display: flex; border-top: 1px solid #e6e8ec; background: #fbfbfd; }
.tab-bar button { flex: 1; border: 0; background: none; padding: 12px 4px; font: inherit; cursor: pointer; color: #566; }
''')


def build(ctx: BuildContext) -> dict[str, str]:
    brand = ctx.value("brand_name")
    screens = _screens(ctx)
    bundle = ctx.optional("app_bundle") or f"com.fayatech.{_slug(ctx.project_title).replace('-', '')}"[:60]
    color = _argb(ctx)
    primary = _hex(ctx)

    screen_imports = "\n".join(f"import 'screens/{s['file']}';" for s in screens)
    files: dict[str, str] = {
        "pubspec.yaml": PUBSPEC_T.substitute(bundle=bundle, title=ctx.project_title, brand=brand),
        "lib/main.dart": MAIN_T.substitute(
            screen_imports=screen_imports, title=ctx.project_title, color=color,
            first_screen=screens[0]["class_name"],
        ),
        "lib/theme.dart": _theme(ctx, primary),
        "pwa/index.html": PWA_INDEX_T.substitute(title=ctx.project_title, primary=primary,
                                                first_label=screens[0]["label"]),
        "pwa/app.js": PWA_JS_T.substitute(screens_json=json.dumps(
            [{"label": s["label"], "actions": s["actions"]} for s in screens], ensure_ascii=False)),
        "pwa/styles.css": PWA_CSS_T.substitute(primary=primary),
        "docs/build-android.md": _build_android(bundle),
        "docs/build-ios.md": _build_ios(),
        "docs/api-contract.md": _api_contract(ctx, screens),
        "docs/store-listing.md": _store_listing(ctx, brand),
    }
    for i, s in enumerate(screens):
        nxt = ""
        if i + 1 < len(screens):
            nxt = (f"      floatingActionButton: FloatingActionButton(\n"
                   f"        onPressed: () => Navigator.of(context).push(MaterialPageRoute(\n"
                   f"          builder: (_) => const {screens[i + 1]['class_name']}(),\n"
                   f"        )),\n"
                   f"        child: const Icon(Icons.arrow_forward),\n"
                   f"      ),")
        files[f"lib/screens/{s['file']}"] = SCREEN_T.substitute(
            label=s["label"], title=ctx.project_title, class_name=s["class_name"], next_action=nxt,
        )

    files["README.md"] = common.readme(ctx, [
        "Flutter نصب باشد (flutter --version)",
        "flutter pub get",
        "flutter run  (پیش‌نمایش سریع: pwa/index.html را در مرورگر باز کنید)",
        "برای خروجی اندروید: flutter build apk --release",
    ], [
        ("lib/main.dart", "ورودی اپ و تم"),
        ("lib/screens/", f"{len(screens)} صفحه مطابق اقلام تحویل"),
        ("pwa/", "پیش‌نمایش مرورگری همان اسکرین‌ها برای بازبینی کارفرما"),
        ("docs/", "راهنمای بیلد، قرارداد API و متن فروشگاه"),
        ("PARAMS.md", "پارامترهای منتظر تأیید کارفرما"),
    ])
    files["docs/BRIEF.md"] = common.brief_md(ctx)
    files["PARAMS.md"] = common.params_md(ctx)
    files["DELIVERY.md"] = common.delivery_md(ctx)
    files[".gitignore"] = common.gitignore(ctx)
    return files


def _screens(ctx: BuildContext) -> list[dict]:
    raw = ctx.params.get("screens") or ctx.params.get("pages") or ""
    names = [n.strip() for n in raw.replace("|", "،").split("،") if n.strip()] or ["خانه", "لیست", "جزئیات", "پروفایل"]
    out: list[dict] = []
    for i, label in enumerate(names[:8], 1):
        slug_name = _slug(label)
        ident = "".join(p.capitalize() for p in slug_name.split("-") if p) or f"Screen{i}"
        if not ident[0].isalpha():
            ident = f"Screen{i}{ident}"
        out.append({
            "label": label,
            "file": f"{slug_name[:28] or 'screen'}_screen.dart",
            "class_name": f"{ident}Screen",
            "actions": [f"نمایش {label}", "بارگذاری داده از API پروژه", "مدیریت حالت خطا"],
        })
    return out


def _hex(ctx: BuildContext) -> str:
    from app.faya_agent.blueprints.webapp import _css_color

    return _css_color(ctx)


def _argb(ctx: BuildContext) -> str:
    hexv = _hex(ctx).lstrip("#")
    if len(hexv) == 3:
        hexv = "".join(c * 2 for c in hexv)
    return f"0xFF{hexv.upper()}" if len(hexv) == 6 else "0xFF1F6FEB"


def _theme(ctx: BuildContext, primary: str) -> str:
    return (
        "import 'package:flutter/material.dart';\n\n"
        "/// رنگ‌ها و فونت‌های مشترک.\n"
        f"const Color kPrimary = Color({ _argb(ctx) });\n"
        "const String kFontFamily = 'Vazirmatn';\n\n"
        "ThemeData buildTheme() {\n"
        "  return ThemeData(\n"
        "    useMaterial3: true,\n"
        "    colorScheme: ColorScheme.fromSeed(seedColor: kPrimary),\n"
        "    fontFamily: kFontFamily,\n"
        "  );\n"
        "}\n"
    )


def _build_android(bundle: str) -> str:
    return (
        "# بیلد اندروید\n\n"
        "```bash\nflutter build apk --release\n"
        "# خروجی: build/app/outputs/flutter-apk/app-release.apk\n```\n\n"
        f"- شناسه بسته: `{bundle}`\n"
        "- کیستور انتشار باید از کارفرما گرفته شود و در مخزن commit نشود.\n"
        "- پیش از بارگذاری در کافه‌بازار: مجوزها، آیکون، اسکرین‌شات و سیاست حریم خصوصی بازبینی شود.\n"
    )


def _build_ios() -> str:
    return (
        "# بیلد iOS\n\n"
        "روی macOS با Xcode نصب:\n\n"
        "```bash\nflutter build ios --release\n```\n\n"
        "- App Store Connect API Key و Team ID فقط از طریق متغیر محیطی وارد شوند.\n"
        "- اپ برای iOS تنها در صورت داشتن حساب توسعه‌دهنده کارفرما قابل انتشار است.\n"
    )


def _api_contract(ctx: BuildContext, screens: list[dict]) -> str:
    rows = "\n".join(f"| `{s['file']}` | {s['label']} | GET لیست، GET جزئیات، POST ثبت |" for s in screens)
    api = ctx.optional("backend_api") or "⟪مقدار لازم: آدرس سرور اپ⟫"
    return (
        f"# قرارداد API — {ctx.project_title}\n\n"
        f"نشانه سرور: {api}\n\n"
        "| صفحه | منظور | اندپوینت‌های لازم |\n|---|---|---|\n" + rows + "\n\n"
        "## قواعد\n"
        "- پاسخ‌ها JSON با `items` و `error` هستند.\n"
        "- توکن کاربر در هدر `Authorization` ارسال می‌شود و در کد hard-code نمی‌شود.\n"
        "- در نبود شبکه، اپ پیام واضح نشان می‌دهد نه داده ساختگی.\n"
    )


def _store_listing(ctx: BuildContext, brand: str) -> str:
    return (
        f"# متن فروشگاه — {ctx.project_title}\n\n"
        f"- نام کوتاه: {ctx.project_title}\n"
        f"- توضیح کوتاه (۸۰ نویسه): {ctx.params.get('key_message') or '⟪مقدار لازم: پیام اصلی⟫'}\n"
        "- توضیح کامل: ⟪مقدار لازم: ویژگی‌های نسخه اول از دید کارفرما⟫\n"
        "- کلمات کلیدی: ⟪مقدار لازم: کلمات کلیدی فروشگاه⟫\n"
        f"- پشتیبانی: {ctx.value('contact_channel')} | برند: {brand}\n\n"
        "> تا زمانی که داده واقعی نیامده، هیچ امتیاز، تعداد نصب یا نمونه‌کاری در متن فروشگاه درج نشود.\n"
    )
