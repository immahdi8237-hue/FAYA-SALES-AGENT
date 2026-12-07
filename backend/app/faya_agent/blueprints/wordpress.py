"""WordPress builder: emits an installable custom theme plus the content plan for the agreed pages.

The output is a real theme scaffold (style.css header, template hierarchy, enqueues, a hero template
part, and an mu-plugin for site basics). Client-specific copy, images and plugin choices stay as
declared placeholders instead of being invented, and the install doc lists what a human must verify in
wp-admin.

PHP uses `$variable` syntax, so these templates are rendered with `@@token@@` substitution rather than
`string.Template` — otherwise every PHP variable would look like a placeholder to the renderer.
"""
from __future__ import annotations

from app.faya_agent.blueprints import common
from app.faya_agent.requirements import BuildContext, _slug


def _t(src: str, **kw: object) -> str:
    out = src
    for key, value in kw.items():
        out = out.replace("@@" + key + "@@", str(value))
    return out


STYLE_T = '''/*
Theme Name: @@theme_name@@
Theme URI: @@site_url@@
Description: قالب اختصاصی @@brand@@ — ساخته‌شده توسط فایاتک برای پروژه @@title@@.
Version: 1.0.0
Requires at least: 6.4
Text Domain: @@slug@@
License: GNU General Public License v2 or later
*/

:root {
  --brand: @@primary@@;
  --ink: #14202e;
  --muted: #66707a;
  --paper: #ffffff;
}
* { box-sizing: border-box; }
body { margin: 0; font-family: Vazirmatn, Tahoma, sans-serif; color: var(--ink); background: #f7f8fa; }
.site-header { display: flex; justify-content: space-between; align-items: center; padding: 16px 24px; background: var(--paper); border-bottom: 1px solid #e6e9ee; }
.site-title a { color: var(--brand); text-decoration: none; font-weight: 800; font-size: 20px; }
.main-nav ul { display: flex; gap: 14px; list-style: none; margin: 0; padding: 0; }
.main-nav a { text-decoration: none; color: var(--muted); padding: 6px 2px; }
.main-nav a.current { color: var(--brand); border-bottom: 2px solid var(--brand); }
.faya-hero { background: var(--brand); color: #fff; padding: 64px 24px; text-align: center; }
.faya-hero h1 { margin: 0 0 14px; font-size: 34px; }
.faya-hero p { margin: 0 auto 26px; max-width: 640px; opacity: .94; }
.faya-btn { display: inline-block; background: #fff; color: var(--brand); padding: 12px 24px; border-radius: 10px; font-weight: 700; text-decoration: none; }
.faya-section { max-width: 1080px; margin: 0 auto; padding: 44px 24px; }
.faya-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 18px; }
.faya-card { background: var(--paper); border: 1px solid #e8ebef; border-radius: 14px; padding: 20px; }
.site-footer { padding: 28px 24px; text-align: center; color: var(--muted); }
@media (max-width: 640px) { .faya-hero { padding: 44px 18px; } .faya-hero h1 { font-size: 25px; } }
'''

FUNCTIONS_T = '''<?php
/**
 * @@theme_name@@ — توابع قالب.
 * ثبت استایل/اسکریپت، منو، تصویر شاخص و تنظیمات برند.
 */

if (!defined('ABSPATH')) {
    exit;
}

define('@@CONST@@_VERSION', '1.0.0');

function @@slug@@_setup() {
    load_theme_textdomain('@@slug@@', get_template_directory() . '/languages');
    add_theme_support('title-tag');
    add_theme_support('post-thumbnails');
    add_theme_support('custom-logo');
    add_theme_support('html5', array('search-form', 'gallery', 'caption', 'style', 'script'));
    register_nav_menus(array(
        'primary' => __('منوی اصلی', '@@slug@@'),
        'footer'  => __('منوی پایی', '@@slug@@'),
    ));
}
add_action('after_setup_theme', '@@slug@@_setup');

function @@slug@@_enqueue() {
    wp_enqueue_style('@@slug@@-style', get_stylesheet_uri(), array(), @@CONST@@_VERSION);
    wp_enqueue_script('@@slug@@-theme', get_template_directory_uri() . '/assets/theme.js', array(), @@CONST@@_VERSION, true);
}
add_action('wp_enqueue_scripts', '@@slug@@_enqueue');

function @@slug@@_brand_defaults() {
    // مقادیر برند باید از پیشخوان پر شوند؛ سازنده آن‌ها را اختراع نمی‌کند.
    return array(
        'brand'   => get_option('@@slug@@_brand', ''),
        'hero'    => get_option('@@slug@@_hero', ''),
        'hero_text' => get_option('@@slug@@_hero_text', ''),
        'cta'     => get_option('@@slug@@_cta', ''),
        'contact' => get_option('@@slug@@_contact', ''),
    );
}

require get_template_directory() . '/inc/custom-fields.php';
'''

FIELDS_T = '''<?php
/**
 * تنظیمات قالب در پیشخوان (مظهر → تنظیمات قالب).
 * هر خانه‌ای که خالی بماند در خروجی با برچسب «مقدار لازم» دیده می‌شود.
 */

if (!defined('ABSPATH')) {
    exit;
}

function @@slug@@_settings_init() {
    foreach (array('brand', 'hero', 'hero_text', 'cta', 'contact') as $field) {
        register_setting('@@slug@@_group', '@@slug@@_' . $field, array('sanitize_callback' => 'sanitize_text_field'));
    }
    add_theme_page(
        __('تنظیمات قالب فایاتک', '@@slug@@'),
        __('@@theme_name@@', '@@slug@@'),
        'manage_options',
        '@@slug@@-settings',
        '@@slug@@_settings_page'
    );
}
add_action('admin_menu', '@@slug@@_settings_init');

function @@slug@@_settings_page() {
    if (!current_user_can('manage_options')) {
        return;
    }
    $labels = array(
        'brand'     => __('نام برند', '@@slug@@'),
        'hero'      => __('تیتر اصلی', '@@slug@@'),
        'hero_text' => __('متن بخش اول', '@@slug@@'),
        'cta'       => __('متن دکمه اقدام', '@@slug@@'),
        'contact'   => __('راه ارتباطی', '@@slug@@'),
    );
    echo '<div class="wrap"><h1>' . esc_html__('تنظیمات قالب', '@@slug@@') . '</h1><form method="post" action="options.php">';
    settings_fields('@@slug@@_group');
    foreach ($labels as $key => $label) {
        $option = '@@slug@@_' . $key;
        printf(
            '<p><label for="%1$s">%2$s</label><br><input class="regular-text" type="text" id="%1$s" name="%1$s" value="%3$s"></p>',
            esc_attr($option),
            esc_html($label),
            esc_attr(get_option($option, ''))
        );
    }
    submit_button();
    echo '</form></div>';
}
'''

HEADER_T = '''<?php
/**
 * سربرگ قالب.
 */
if (!defined('ABSPATH')) {
    exit;
}
?><!doctype html>
<html <?php language_attributes(); ?>>
<head>
    <meta charset="<?php bloginfo('charset'); ?>">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <?php wp_head(); ?>
</head>
<body <?php body_class(); ?>>
<?php wp_body_open(); ?>
<header class="site-header">
    <div class="site-title">
        <a href="<?php echo esc_url(home_url('/')); ?>">
            <?php
            $brand = get_option('@@slug@@_brand', '');
            echo $brand !== '' ? esc_html($brand) : esc_html(get_bloginfo('name'));
            ?>
        </a>
    </div>
    <nav class="main-nav" aria-label="منوی اصلی">
        <?php
        wp_nav_menu(array(
            'theme_location' => 'primary',
            'container'      => false,
            'fallback_cb'    => false,
        ));
        ?>
    </nav>
</header>
<main class="site-main">
'''

FOOTER_T = '''</main>
<footer class="site-footer">
    <p>
        <?php
        $contact = get_option('@@slug@@_contact', '');
        echo $contact !== '' ? esc_html($contact) : '⟪مقدار لازم: راه ارتباطی⟫';
        ?>
    </p>
    <p>طراحی و توسعه: فایاتک</p>
</footer>
<?php wp_footer(); ?>
</body>
</html>
'''

INDEX_T = '''<?php
/**
 * قالب پیش‌فرض فهرست نوشته‌ها/برگه‌ها.
 */
if (!defined('ABSPATH')) {
    exit;
}
get_header();
?>
<div class="faya-section">
    <?php if (have_posts()) : ?>
        <?php while (have_posts()) : the_post(); ?>
            <article <?php post_class('faya-card'); ?>>
                <h2><a href="<?php the_permalink(); ?>"><?php the_title(); ?></a></h2>
                <?php if (has_post_thumbnail()) : ?>
                    <?php the_post_thumbnail('large'); ?>
                <?php endif; ?>
                <div class="entry"><?php the_excerpt(); ?></div>
            </article>
        <?php endwhile; ?>
        <?php the_posts_pagination(); ?>
    <?php else : ?>
        <p><?php esc_html_e('محتوایی یافت نشد.', '@@slug@@'); ?></p>
    <?php endif; ?>
</div>
<?php
get_footer();
'''

FRONT_T = '''<?php
/**
 * صفحه نخست.
 */
if (!defined('ABSPATH')) {
    exit;
}
get_header();
get_template_part('template-parts/hero');
?>
<div class="faya-section">
    <h2><?php esc_html_e('خدمات', '@@slug@@'); ?></h2>
    <div class="faya-grid">
        <?php
        $services = get_option('@@slug@@_services', array());
        if (!is_array($services) || !$services) {
            echo '<div class="faya-card">⟪مقدار لازم: فهرست خدمات⟫</div>';
        } else {
            foreach ($services as $service) {
                printf('<div class="faya-card">%s</div>', esc_html($service));
            }
        }
        ?>
    </div>
</div>
<?php
get_footer();
'''

HERO_T = '''<?php
/**
 * بخش قهرمان صفحه نخست.
 */
if (!defined('ABSPATH')) {
    exit;
}
$hero_title = get_option('@@slug@@_hero', '');
$hero_text  = get_option('@@slug@@_hero_text', '');
$cta        = get_option('@@slug@@_cta', '');
?>
<section class="faya-hero">
    <h1><?php echo $hero_title !== '' ? esc_html($hero_title) : '⟪مقدار لازم: تیتر اصلی⟫'; ?></h1>
    <p><?php echo $hero_text !== '' ? esc_html($hero_text) : '⟪مقدار لازم: متن بخش اول⟫'; ?></p>
    <a class="faya-btn" href="<?php echo esc_url(home_url('/contact')); ?>">
        <?php echo $cta !== '' ? esc_html($cta) : 'تماس با ما'; ?>
    </a>
</section>
'''

ASSET_JS_T = '''// رفتارهای سبک قالب @@theme_name@@
document.addEventListener("DOMContentLoaded", function () {
  var links = document.querySelectorAll(".main-nav a");
  links.forEach(function (link) {
    if (link.href === window.location.href) {
      link.classList.add("current");
    }
  });
  var hero = document.querySelector(".faya-hero");
  if (hero) {
    hero.setAttribute("data-ready", "1");
  }
});
'''

MUPLUG_T = '''<?php
/**
 * Plugin Name: FAYA Foundation
 * Description: تنظیمات پایه و اصلاحات کارآمدی سایت @@brand@@ (ساخته‌شده توسط فایاتک).
 * Version: 1.0.0
 * Author: FAYA TECH
 */

if (!defined('ABSPATH')) {
    exit;
}

add_filter('show_admin_bar', function ($show) {
    return current_user_can('edit_posts') ? $show : false;
});

add_action('init', function () {
    remove_action('wp_head', 'wp_generator');
    remove_action('wp_head', 'wlwmanifest_link');
    remove_action('wp_head', 'rsd_link');
});

register_activation_hook(__FILE__, function () {
    if (!get_option('@@slug@@_brand', '')) {
        update_option('@@slug@@_brand', '@@brand@@');
    }
});
'''

INSTALL_T = '''# راهنمای نصب و راه‌اندازی — @@title@@

۱. نسخه پشتیبان از سایت فعلی بگیرید.
۲. پوشه `wp-content/themes/@@theme_dir@@` را روی هاست آپلود کنید.
۳. در پیشخوان → نمایش → پوسته‌ها، قالب «@@theme_name@@» را فعال کنید.
۴. در نمایش → منوها، یک منو بسازید و به جایگاه «منوی اصلی» اختصاص دهید.
۵. در مظهر → تنظیمات قالب، نام برند، تیتر، متن، دکمه اقدام و راه ارتباطی را وارد کنید
   (این‌ها در بریف نبودند و باید از کارفرما گرفته شوند).
۶. برگه‌های فهرست‌شده در `content/pages/` را بسازید و متن‌ها را جای‌گذاری کنید.
۷. افزونه‌های لازم را از مخزن رسمی نصب و مجوزهایشان بازبینی شود.
۸. پیوندهای یکتا را روی «نام برگه» بگذارید و کش را پاک کنید.

## پیش از تحویل
- قالب روی موبایل و دسکتاپ بازدید شود.
- سرعت و امتیاز PageSpeed ثبت و برای کارفرما ارسال شود.
- به‌روزرسانی هسته، پوسته و افزونه‌ها انجام و سایت دوباره تست شود.
'''


def build(ctx: BuildContext) -> dict[str, str]:
    brand = ctx.value("brand_name")
    theme_name = ctx.optional("theme_slug") or f"{brand} — قالب اختصاصی"
    slug = _slug(ctx.optional("theme_slug") or brand)
    kw = dict(theme_name=theme_name, slug=slug, brand=brand, title=ctx.project_title,
              primary=_hex(ctx), site_url=ctx.optional("domain", ""), theme_dir=slug,
              const=slug.upper().replace("-", "_"))

    files = {
        f"wp-content/themes/{slug}/style.css": _t(STYLE_T, **kw),
        f"wp-content/themes/{slug}/functions.php": _t(FUNCTIONS_T, **kw),
        f"wp-content/themes/{slug}/inc/custom-fields.php": _t(FIELDS_T, **kw),
        f"wp-content/themes/{slug}/header.php": _t(HEADER_T, **kw),
        f"wp-content/themes/{slug}/footer.php": _t(FOOTER_T, **kw),
        f"wp-content/themes/{slug}/index.php": _t(INDEX_T, **kw),
        f"wp-content/themes/{slug}/front-page.php": _t(FRONT_T, **kw),
        f"wp-content/themes/{slug}/template-parts/hero.php": _t(HERO_T, **kw),
        f"wp-content/themes/{slug}/assets/theme.js": _t(ASSET_JS_T, **kw),
        "wp-content/mu-plugins/faya-foundation.php": _t(MUPLUG_T, **kw),
        "docs/install.md": _t(INSTALL_T, **kw),
        "docs/security-checklist.md": _security(),
        "screenshot-note.md": (
            "# تصویر نمایه\n\nپس از فعال‌سازی قالب، تصویر ۱۲۰۰×۹۰۰ از صفحه نخست گرفته و "
            "به‌عنوان `screenshot.png` در پوشه قالب قرار گیرد.\n"
        ),
    }
    for page_slug, label in _pages(ctx):
        files[f"content/pages/{page_slug}.md"] = _page_md(ctx, label)

    files["README.md"] = common.readme(ctx, [
        f"پوشه `wp-content/themes/{slug}` را به هاست منتقل کنید",
        "قالب را از پیشخوان وردپرس فعال کنید",
        "منوی اصلی را بسازید و به جایگاه «منوی اصلی» وصل کنید",
        "مظهر → تنظیمات قالب → مقادیر برند را از کارفرما وارد کنید",
    ], [
        ("functions.php", "پشتیبانی‌های قالب، ثبت استایل/اسکریپت و منوها"),
        ("inc/custom-fields.php", "تنظیمات برند در پیشخوان"),
        ("template-parts/hero.php", "بخش نخست صفحه اصلی"),
        ("mu-plugins/faya-foundation.php", "تنظیمات پایه و کارآمدی"),
        ("content/pages/", "متن برگه‌ها بر پایه اقلام تحویل"),
        ("docs/install.md", "مراحل نصب و موارد بازبینی"),
        ("PARAMS.md", "پارامترهای خوانده‌شده و پرسش‌های منتظر کارفرما"),
    ])
    files["docs/BRIEF.md"] = common.brief_md(ctx)
    files["PARAMS.md"] = common.params_md(ctx)
    files["DELIVERY.md"] = common.delivery_md(ctx)
    files[".gitignore"] = common.gitignore(ctx)
    return files


def _pages(ctx: BuildContext) -> list[tuple[str, str]]:
    raw = ctx.params.get("pages") or ""
    names = [n.strip() for n in raw.replace("|", "،").split("،") if n.strip()]
    if not names:
        names = ["خانه", "درباره ما", "تماس با ما"]
    out: list[tuple[str, str]] = []
    for i, label in enumerate(names[:10], 1):
        page_slug = _slug(label)
        if page_slug == "faya-project":
            page_slug = f"page-{i}"
        out.append((page_slug, label))
    return out


def _page_md(ctx: BuildContext, label: str) -> str:
    return (
        f"# {label}\n\n"
        f"برگی از پروژه «{ctx.project_title}» برای برند {ctx.value('brand_name')}.\n\n"
        "> متن این برگه باید از کارفرما گرفته شود؛ سازنده محتوای ساختگی نمی‌نویسد.\n\n"
        "## جای‌گاه محتوا\n"
        f"- مقدمه برگه: ⟪مقدار لازم: متن {label}⟫\n"
        "- نکته کلیدی: ⟪مقدار لازم: پیام اصلی این برگه⟫\n"
        f"- راه ارتباطی: {ctx.value('contact_channel')}\n"
    )


def _hex(ctx: BuildContext) -> str:
    from app.faya_agent.blueprints.webapp import _css_color

    return _css_color(ctx)


def _security() -> str:
    return (
        "# چک‌لیست امنیتی وردپرس\n\n"
        "- [ ] نام کاربری admin و دسترسی‌های تکراری حذف/محدود شود.\n"
        "- [ ] ورود دوعاملی برای مدیران فعال شود.\n"
        "- [ ] محدودیت تعداد تلاش ناموفق ورود فعال شود.\n"
        "- [ ] نسخه وردپرس، پوسته و افزونه‌ها به‌روز باشد.\n"
        "- [ ] فایل تنظیمات اصلی بیرون از ریشه و با سطح دسترسی مناسب باشد.\n"
        "- [ ] پشتیبان‌گیری خودکار روزانه روی فضای جدا تنظیم شود.\n"
        "- [ ] بررسی یکپارچگی فایل‌ها فعال باشد.\n"
    )
