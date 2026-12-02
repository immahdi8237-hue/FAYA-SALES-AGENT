# FAYA Sales Agent — Frontend (فایاتک)

رابط کاربری پلتفرم فروش و سرنخ‌یابی خودکار فایاتک، ساخته‌شده با Next.js 14 (App Router)، TypeScript و Tailwind CSS. کاملاً فارسی و راست‌به‌چپ (RTL) با پشتیبانی از حالت روشن/تاریک.

## پیش‌نیازها

- Node.js نسخه ۱۸ یا بالاتر
- بک‌اند FastAPI در حال اجرا روی `http://localhost:8000`

## اجرا

```bash
# ۱) نصب وابستگی‌ها
npm install

# ۲) تنظیم متغیر محیطی (اختیاری — پیش‌فرض http://localhost:8000/api است)
copy .env.local.example .env.local   # در لینوکس/مک: cp

# ۳) اجرای حالت توسعه
npm run dev
```

سپس `http://localhost:3000` را باز کنید. با نام کاربری و رمز عبور مدیریت (تعریف‌شده در بک‌اند) وارد شوید.

## ساخت

```bash
npm run build   # ساخت نسخه پروداکشن
npm run start   # اجرای نسخه ساخته‌شده
npm run lint    # بررسی ESLint
```

## ساختار

- `lib/api.ts` — کلاینت تایپ‌شده API (توکن از localStorage، مدیریت خطای ۴۰۱ و پیام‌های فارسی `detail`)
- `lib/auth.tsx` — AuthProvider و هوک `useAuth`
- `lib/format.ts` — اعداد فارسی، تاریخ جلالی، قالب مبلغ ریال/تومان
- `lib/labels.ts` — برچسب‌های فارسی وضعیت‌ها، مراحل، نقش‌ها و…
- `components/` — سایدبار، تاپ‌بار، کارت آمار، جدول داده، کانوان، مودال، تست و…
- `app/` — صفحات: داشبورد، فرصت‌ها، مکالمات، منابع، کمپین‌ها، پایپلاین، گزارش‌ها، اعلان‌ها، عملیات، مدیریت، کاربران

## نقش‌ها

`admin`، `sales_manager`، `employee`، `technical_reviewer`، `readonly` — منوی «مدیریت» فقط برای نقش admin نمایش داده می‌شود و عملیات نوشتن بر اساس نقش محدود است.
