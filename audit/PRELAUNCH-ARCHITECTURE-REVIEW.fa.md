# ممیزی معماری و آمادگی انتشار Melorin

- تاریخ بررسی: 2026-11-29
- شاخه بررسی و اصلاح: `release/prelaunch-hardening`
- مبنای مقایسه: `main` در زمان ایجاد شاخه، commit `4ca529dc8d9db78ee9a5abc4802c06ddf9f53e5a`
- دامنه: معماری، مرزبندی ماژول‌ها، چرخه داده و مالی، امنیت، یکپارچه‌سازی‌ها، workerها، CI/CD، عملیات، تجربه توسعه و الزامات انتشار عمومی.
- وضعیت محصول طبق README و تاریخچه ممیزی: پیش از انتشار عمومی، بدون کاربران production.

## 1. حکم اجرایی

**ملورین به بازنویسی کامل نیاز ندارد؛ به تکمیل کنترل‌های انتشار و بستن چند ریسک باقی‌مانده نیاز دارد.** معماری فعلی یک Modular Monolith نسبتاً بالغ است. مرزهای Domain / Kernel / Core / Modules / Channels، قراردادهای import-linter، API مرکزی، OpenAPI تولیدشده، outbox تراکنشی، مدل مالی مبتنی بر ledger، ایزوله‌سازی StoreScope و استقرار کانتینری سخت‌سازی‌شده، انتخاب‌های درستی هستند.

پیشنهاد اصلی من حفظ Modular Monolith در نسخهٔ اول است؛ نه تجزیه به microservice. جداسازی سرویس‌ها در این مرحله هزینهٔ distributed transaction، observability، deployment و failure handling را بالا می‌برد، در حالی که هنوز شواهد عملیاتی providerها و محیط واقعی کامل نیست. ابتدا باید قراردادهای ماژول‌ها، حالت‌های پایدار تراکنش و شواهد staging را محکم کرد.

با این حال، «CI سبز» به‌تنهایی آمادگی انتشار نیست. در مخزن، گزارش نهایی ممیزی 2026-11-26 سبز بودن jobهای CI را ثبت می‌کند، اما هم‌زمان نبود محیط deploy واقعی و آزمایش نشدن providerهای واقعی را باز می‌گذارد. همچنین در snapshot فعلی، فایل مجوز انتشار نرم‌افزار و مسیر افشای آسیب‌پذیری امنیتی در ریشهٔ مخزن دیده نمی‌شود.

### وضعیت کلی

| حوزه | ارزیابی | تصمیم |
|---|---|---|
| سبک معماری و مرزهای ماژول | خوب و مناسب اندازهٔ فعلی | حفظ Modular Monolith؛ جلوگیری از import معکوس |
| دامنه و قواعد کسب‌وکار | تفکیک قابل‌قبول، اما بعضی دامنه‌ها بسیار پرمسئولیت‌اند | کنترل قراردادهای سرویس و eventها |
| مالی و ledger | کنترل‌های idempotency و concurrency قابل‌توجه؛ بررسی reconciliation/CHECKها هنوز باز است | پیش از دریافت پول واقعی، آزمون و تطبیق مالی تکمیل شود |
| Redis و وضعیت جریان‌های بیرونی | Redis برای coordination مناسب است، اما چند جریان bot به دوام state وابسته‌اند | state پایدار در PostgreSQL؛ Redis فقط lease/cache |
| Providerها | بیشتر شواهد خودکار با mock/fake است | sandbox/real-provider evidence اجباری |
| CI و merge gate | سه lane وجود دارد، اما فقط یک check تاریخی به‌عنوان required گزارش شده است | در این شاخه check پایانی `quality` به تجمیع‌کننده تبدیل شد |
| استقرار و DR | اسکریپت‌ها و Compose بالغ‌اند؛ target واقعی deploy حاضر نیست | staging و restore drill واقعی لازم است |
| انتشار عمومی | فاقد LICENSE و SECURITY.md در ریشه | انتخاب مجوز و مسیر گزارش امنیتی پیش از انتشار |
| نسخه‌بندی | مقدار نسخهٔ package و FastAPI یکی نیست | یک منبع واحد version و tag/release policy |
| مستندات | زیاد و عمیق، ولی آخرین مرور اسناد مرجع قدیمی‌تر از آخرین ممیزی است | همگام‌سازی evidence matrix پیش از release |

## 2. روش، شواهد و حدود بررسی

بررسی این شاخه از درخت Git، کدهای مرجع، workflowها، مستندات معماری/امنیت/عملیات، گزارش‌های ممیزی و رجیستری اشکال انجام شد. درخت بررسی‌شده حدود 1,284 فایل tracked داشت. گزارش baseline قبلی پروژه، کد را حدود 48 هزار خط Python، 82 جدول و 440 API operation توصیف می‌کند؛ دو React SPA، دو Telegram runner، worker، PostgreSQL، Redis و Docker Compose نیز اجزای اصلی‌اند.

گزارش نهایی ممیزی موجود در مخزن با تاریخ 2026-11-26 می‌گوید 46 PR ممیزی قبلی در main ادغام شده‌اند و CI اصلی، PostgreSQL و browser E2E سبز بوده‌اند. رجیستری قبلی BE/SEC/DB/INT/FE/WRK/OPS/QA نیز یافته‌های آن برنامه را Fixed ثبت کرده است. بنابراین این گزارش عمداً آن یافته‌های بسته‌شده را دوباره به‌عنوان defect معرفی نمی‌کند.

**حدود این نوبت:** دسترسی GitHub برای خواندن و نوشتن repository در دسترس بود؛ اما این نشست به secretهای deploy، حساب‌های واقعی درگاه، بات واقعی، پنل واقعی VPN، bucket واقعی S3 یا میزبان production دسترسی نداشت. اجرای مستقل کل تست‌ها روی ماشین محلی نیز از طریق اتصال GitHub انجام‌پذیر نیست. برای همین، مواردی که نیاز به محیط واقعی دارند «تأییدنشده» می‌مانند تا CI یا evidence collector نتیجهٔ واقعی ثبت کند. تغییر CI این شاخه پس از push به GitHub Actions سپرده شده و وضعیت آن در انتهای گزارش مشخص می‌شود.

سطوح اطمینان در گزارش:
- **تأییدشده از سورس/تنظیمات:** ساختار یا نقص مستقیماً در فایل فعلی قابل مشاهده است.
- **ثبت‌شده در ممیزی قبلی:** در گزارش ممیزی مخزن با شواهد/بازآزمایی ثبت شده، اما در این نشست با provider واقعی تکرار نشده است.
- **نیازمند محیط واقعی:** بدون sandbox، staging یا production قابل تأیید نیست.

## 3. آنچه معماری فعلی درست انجام داده است

### 3.1 Modular Monolith و لایه‌بندی

ساختار موجود به‌طور کلی منسجم است:

- `domain`: قواعد خالص و مستقل از زیرساخت.
- `kernel`: مدل‌های ORM و پایهٔ داده.
- `core`: تنظیمات، DB/UoW، امنیت، middleware، rate limit، observability و زیرساخت.
- `modules/*`: دامنه‌های کاربردی با ترتیب وابستگی کنترل‌شده.
- `channels/*`: adapterهای ورود/کانال، نه محل پیاده‌سازی business logic.
- `worker`: اجرای کارهای غیرهم‌زمان و outbox.
- `apps/*`: API، وب‌اپ‌ها و runnerهای Telegram که از Core استفاده می‌کنند.

وجود import-linter برای enforce کردن قراردادهای معماری ارزشمند است. این guard از تبدیل تدریجی ماژول‌ها به یک monolith درهم‌تنیده جلوگیری می‌کند. آن را به‌عنوان تست معماری حفظ کنید و برای هر ماژول، API عمومی/سرویس‌های قابل‌مصرف را روشن‌تر کنید.

### 3.2 امنیت tenant و StoreScope

الگوی `StoreContext` و `StoreScope` برای جداسازی مشتری و فروشگاه از نظر مفهومی درست است. مهم است که scope در query و حتی `SELECT FOR UPDATE` اعمال شود، نه فقط پس از خواندن رکورد. گزارش‌های قبلی اصلاح قفل تمدید، خرید، کوپن، wallet و رقابت‌های PostgreSQL را ثبت کرده‌اند. این الگو باید به هر use case جدید customer/reseller اجباری بماند.

### 3.3 مالی و idempotency

وجود ledger، ثبت رویدادهای مالی، عملیات refund به‌صورت workflow پایدار، idempotency key، قفل ردیف و تست‌های واقعی PostgreSQL نقطهٔ قوت جدی است. گزارش‌های قبلی race conditionهای متعددی را در wallet، coupon، loyalty، referral، refund و receipt اصلاح کرده‌اند.

اصل کلیدی باید این باشد: **پاسخ موفق به مشتری فقط زمانی صادر شود که وضعیت durable و قابل‌بازیابی ثبت شده باشد.** هیچ callback یا نتیجهٔ provider نباید به‌تنهایی مرجع ماندهٔ کیف پول شود؛ ledger و وضعیت داخلی سفارش باید منبع حقیقت باشند.

### 3.4 قرارداد API و frontend

OpenAPI snapshot، client تولیدشده و guardهای `gen_api_client.py --check` و تست typecheck مانع drift بخشی از قراردادهای API می‌شوند. دو وب‌اپ و runnerهای Telegram به‌عنوان clientهای Core باقی مانده‌اند؛ این جداسازی باید ادامه یابد. وب‌اپ یا بات نباید قواعد قیمت، تخفیف، موجودی، wallet یا مجوز را مستقلاً پیاده‌سازی کند.

### 3.5 عملیات و سخت‌سازی

Compose شامل سرویس مستقل migration، dependency بر healthcheck، محدودیت حافظه/CPU، read-only filesystem، حذف capabilityها، no-new-privileges، تفکیک secretهای runnerها و Redis با AOF/noeviction است. backup مبتنی بر age و restore drill script نیز وجود دارد. اینها پایهٔ خوبی‌اند؛ اما وجود اسکریپت و تست اسکریپت معادل موفقیت بازیابی از off-site storage نیست.

## 4. یافته‌های جدید و ریسک‌های باز

### PRE-001 — نبود LICENSE در ریشهٔ مخزن
- **شدت: بحرانی برای انتشار عمومی**
- **وضعیت: تصمیم مالک عمداً به تعویق افتاده؛ هیچ LICENSE در این شاخه اضافه نشده است**
- **شواهد:** در ریشهٔ مخزن فایل `LICENSE` یا `COPYING` وجود ندارد و در مسیرهای مخزن نیز فایل مجوزی پیدا نشد.
- **اثر:** انتشار public روی GitHub به‌خودی‌خود به معنی اعطای مجوز بازاستفاده، fork، توزیع یا استفادهٔ تجاری نیست. نبود license باعث می‌شود استفادهٔ دیگران از کد از نظر حقوقی مبهم/محدود باشد. این موضوع با انتخاب فنی قابل حل خودکار نیست.
- **اقدام لازم:** مالک باید نوع مجوز را آگاهانه تعیین کند (مثلاً MIT، Apache-2.0، GPL-3.0 یا مجوز اختصاصی). قبل از این تصمیم، LICENSE را از طرف مالک انتخاب یا جعل نمی‌کنم. اگر وابستگی‌ها، فونت‌ها، iconها یا assetهای ثالث مجوز متفاوتی دارند، فایل NOTICE/attribution نیز باید بررسی شود.
- **معیار بستن:** LICENSE معتبر در ریشه، عنوان/سال/دارندهٔ حق نشر صحیح، هماهنگی README و package metadata، و بازبینی مجوز دارایی‌های ثالث.

### PRE-002 — دروازهٔ اجباری CI فقط یک lane را پوشش می‌داد
- **شدت: بالا**
- **وضعیت: اصلاح در همین شاخه؛ منتظر CI**
- **شواهد:** workflow اصلی سه job با نام‌های `quality`، `web-e2e` و `postgres-lane` دارد. گزارش Git state قبلی پروژه می‌گوید فقط `quality` در branch protection required بوده و دو lane دیگر required نبوده‌اند. دسترسی فعلی integration اجازهٔ خواندن تنظیمات branch protection را نداد، پس این بخش از وضعیت branch protection بر مبنای گزارش ثبت‌شدهٔ قبلی است.
- **اثر:** در چنین تنظیمی یک merge ممکن است بدون موفقیت تست‌های مرورگر یا تست‌های PostgreSQL مجاز شود؛ این دو مسیر دقیقاً باگ‌های dialect/concurrency و integration UI را پیدا می‌کنند که SQLite یا تست‌های ساده پوشش نمی‌دهند.
- **اصلاح انجام‌شده:** job اصلی به `quality-suite` تغییر نام داده شد و یک job نهایی با نام ثابت `quality` اضافه شد. این job با `always()` اجرا می‌شود و نتیجهٔ `quality-suite`، `web-e2e` و `postgres-lane` را بررسی می‌کند. به این ترتیب، check context قدیمی `quality` نقش aggregate gate را نگه می‌دارد و اگر هر lane موفق نباشد، aggregate نیز fail می‌شود.
- **Guard:** `scripts/check_quality_config.py` نیز به‌روزرسانی شد تا حذف یا ناقص شدن aggregate در آینده شکست بخورد.
- **معیار بستن:** اجرای GitHub Actions روی همین شاخه باید هر سه lane و job نهایی `quality` را سبز کند؛ سپس تنظیم required check شاخهٔ اصلی باید همچنان context دقیق `quality` را الزام کند. اگر اسم/context واقعی متفاوت بود، branch protection باید با نتیجهٔ job هماهنگ شود.

### PRE-003 — عدم شواهد واقعی برای providerهای حیاتی
- **شدت: بحرانی برای عرضهٔ قابلیت‌های مربوط**
- **وضعیت: ثبت‌شده در ممیزی قبلی؛ نیازمند sandbox**
- **شواهد:** گزارش نهایی ممیزی 2026-11-26 می‌گوید providerهای Zarinpal، Sanaei، PasarGuard، Telegram، S3 و Google با محیط واقعی/ sandbox تأیید نشده‌اند و تست‌ها عمدتاً mock/fake هستند. سند release matrix نیز از تفکیک implemented، static-tested، runtime-tested و production-evidenced استفاده می‌کند.
- **اثر:** contract اشتباه، تفاوت نسخهٔ API، رفتار callback، TLS/DNS واقعی، rate limit provider، timeout، تغییر schema پنل و revoke/extend نادرست می‌تواند باعث دریافت پول بدون تحویل سرویس، تحویل دوباره، یا برگشت نادرست وضعیت مشتری شود.
- **اقدام لازم:** برای هر provider، یک evidence suite مجزا تعریف و خروجی timestamped ثبت شود. ابتدا sandbox، سپس staging با دادهٔ آزمایشی و در نهایت canary محدود. برای panel roundtrip عملیات create/read/extend/suspend/resume/revoke و تطبیق وضعیت پس از timeout باید سنجیده شود. برای payment، request/callback/status query/refund و callback تکراری یا دیررس باید پوشش داده شوند.
- **معیار بستن:** خروجی معتبر `scripts/runtime_evidence.py`، logهای ماسک‌شده و نتایج sandbox با شناسهٔ تراکنش آزمایشی. هیچ‌گاه از این گزارش به‌عنوان مدرک انجام تراکنش واقعی استفاده نشود.

### PRE-004 — مسیر Deploy هنوز به محیط واقعی متصل نیست
- **شدت: بالا**
- **وضعیت: ثبت‌شده در گزارش نهایی**
- **شواهد:** `deploy.yml` برای دسترسی SSH به secretهای `DEPLOY_HOST`، `DEPLOY_USER`، `DEPLOY_SSH_KEY` و `DEPLOY_KNOWN_HOSTS` نیاز دارد. گزارش نهایی audit آخرین failure را در SSH pre-check ثبت کرده و دلیل را نبود production target/secret می‌داند.
- **اثر:** مسیر deploy خودکار در repository تعریف شده اما قابلیت deploy عملیاتی اثبات نشده است. در صورت تنظیم ناقص secretها، push به main به انتشار منتهی نمی‌شود.
- **اقدام لازم:** یک staging مجزا با دامنه و secretهای مستقل، backup قبل از migration، نسخهٔ قابل rollback و smoke test تعریف شود. اول staging deploy، بعد تمرین rollback، سپس مجوز انتشار production. secretهای واقعی نباید در Git، issue، PR یا log قرار گیرند.
- **معیار بستن:** یک deploy کامل به staging از SHA دقیق CI، readiness، smoke خرید آزمایشی، rollback موفق و ثبت evidence. Deploy production خارج از این ممیزی و نیازمند تصمیم صریح مالک است.

### PRE-005 — دوام state در upstream-bot به Redis گره خورده است
- **شدت: بالا**
- **وضعیت: residual risk در گزارش integration**
- **شواهد:** گزارش integration موجود می‌گوید از دست رفتن persistence Redis می‌تواند idempotency و state جریان‌های upstream-bot را تضعیف کند. همان گزارش در چند PR قفل chat، lease، fencing و مالکیت state را اصلاح کرده، اما این اصلاح‌ها معادل durable database ledger برای کل state خرید نیستند.
- **اثر:** Redis restart/restore ناقص یا failover می‌تواند state مکالمه/خرید، مالک قفل یا نتیجهٔ درخواست upstream را مبهم کند. اگر flow مالی از این state برای تصمیم retry استفاده کند، احتمال purchase تکراری یا reconciliation دشوار ایجاد می‌شود.
- **طراحی پیشنهادی:** state machine خرید upstream باید در PostgreSQL durable باشد؛ حداقل شامل `operation_id`، `store_id`، `chat_id`، `customer_id`، `idempotency_key`، `provider_request_id`، `status`، `attempt`، `lease_owner`، `lease_until`، `fencing_token`، `last_error_code` و timestamps. Redis فقط برای lease سریع، cache و notification به کار رود. هر انتقال state باید با شرط وضعیت قبلی و fencing token در transaction انجام شود.
- **معیار بستن:** تست fault injection برای Redis flush/restart، worker kill پس از ارسال درخواست، provider timeout با نتیجهٔ نامعلوم، دو worker همزمان و retry پس از بازیابی؛ در تمام حالت‌ها یک پرداخت/خرید و یک نتیجهٔ قابل reconciliation باقی بماند.

### PRE-006 — reconciliation پرداخت‌های بدون callback هنوز خودکار نیست
- **شدت: بالا**
- **وضعیت: استعلام provider و job دوره‌ای `payment_inquiry_reconcile_job` در شاخه پیاده شد (backoff، needs_review، فقط verify اعتبار می‌دهد)؛ تست sandbox واقعی و alert پایش pending age هنوز باز است**
- **شواهد:** در کد اولیه `ZarinpalAdapter.query_payment_status` وضعیت محلی را برمی‌گرداند. در follow-up این شاخه، adapter به `POST /pg/v4/payment/inquiry.json` متصل شد و وضعیت‌های `VERIFIED`، `PAID`، `IN_BANK`، `FAILED` و `REVERSED` را پس از اعتبارسنجی پاسخ برمی‌گرداند. پاسخ فاقد وضعیت معتبر، authority مغایر، خطای HTTP و خطای provider fail-closed می‌شوند.
- **اثر باقی‌مانده:** callback ممکن است به‌دلیل قطعی شبکه یا misconfiguration نرسد؛ هرچند now inquiry واقعی از adapter در دسترس است، هیچ scheduled reconciliation job در مسیر فعلی این متد را فراخوانی نمی‌کند. بنابراین پرداخت قدیمی همچنان تا بررسی دستی pending می‌ماند.
- **قید مالی مهم:** inquiry فقط خواندنی است. `PAID` به معنی `VERIFIED` نیست و این متد هرگز wallet را credit یا وضعیت محلی را mutate نمی‌کند. تنها verify معتبر و مسیر مالی idempotent باید موجب credit شود.
- **اقدام بعدی:** job دوره‌ای با rate limit و backoff، انتخاب پرداخت‌های pending قدیمی، قفل/claim کوتاه در DB، ثبت پاسخ ماسک‌شده، بررسی amount/authority در صورت ارائهٔ provider و انتقال نتیجهٔ مبهم به `needs_review`. موفقیت inquiry نباید جایگزین verify شود.
- **معیار بستن:** تست sandbox برای callback گم‌شده/دیررس/تکراری، پاسخ `IN_BANK` و `PAID`، authority نامعتبر، timeout و رفتار پس از بازیابی؛ اثبات اینکه فقط verify یک‌بار به ledger اعتبار می‌دهد و inquiry هیچ اثر مالی ندارد؛ alert برای pending age.

### PRE-007 — ممیزی ledger و قیود سطح دیتابیس هنوز کامل اعلام نشده است
- **شدت: بالا**
- **وضعیت: قیدهای CHECK و trigger تراز تراکنش در baseline پیاده و روی PostgreSQL واقعی تست شد؛ reconciler فقط‌خواندنی ledger (`ledger_audit` + job روزانه) هم پیاده شد؛ تست snapshot ارتقایی و zero-difference روی دیتای synthetic حجیم باز است**
- **شواهد:** `audit/AUDIT-TRACKER.md` بررسی گسترده‌تر ledger reconciliation و CHECK constraintها را برای ادامهٔ کار باز می‌گذارد. گزارش database-finance همچنین اشاره می‌کند بعضی triggerها در migration ساخته می‌شوند و در schemaهای SQLite یا `create_all` تستی وجود ندارند.
- **اثر:** تست‌هایی که صرفاً با SQLite یا create_all اجرا می‌شوند نمی‌توانند enforcement واقعی PostgreSQL را اثبات کنند. ناسازگاری constraint/trigger بین محیط تست و production می‌تواند رفتار متفاوت، دادهٔ نامعتبر یا گزارش مالی غیرقابل تطبیق ایجاد کند.
- **اقدام لازم:**
  1. برای هر ledger، invariantهای debit/credit، currency، account ownership، reversal و idempotency به‌صورت رسمی و executable تعریف شوند.
  2. constraintهای لازم (positive amount، valid status transition، FK/index، unique idempotency) در PostgreSQL enforce شوند، نه فقط در application code.
  3. یک reconciler read-only برای تراز walletها با مجموع ledger، order/payment/refund و حساب‌های consolidated اجرا شود؛ مغایرت باید alert و manual review بسازد.
  4. تست migration واقعی روی PostgreSQL خالی و یک snapshot ارتقایی اجرا شود؛ تست SQLite فقط برای unit behavior بماند.
- **معیار بستن:** zero-difference ledger reconciliation روی دیتای synthetic، تست corruption که عمداً invariant را نقض کند و توسط DB رد شود، و تست duplicate/reversal/replay با چند session واقعی PostgreSQL.

### PRE-008 — تحویل پیام به سرویس بیرونی exactly-once نیست
- **شدت: متوسط**
- **وضعیت: محدودیت شناخته‌شدهٔ معماری توزیع‌شده**
- **شواهد:** گزارش workerها می‌گوید ارسال پیام و commit دیتابیس یک transaction توزیع‌شده نیست؛ اگر پیام ارسال شود و سپس commit شکست بخورد، retry می‌تواند پیام را دوباره بفرستد.
- **اثر:** اعلان تکراری برای مشتری یا admin، ایجاد تصور سفارش/پرداخت دوگانه یا ایجاد فشار پشتیبانی.
- **طراحی پیشنهادی:** semantics را صریحاً at-least-once تعریف کنید؛ برای هر side effect یک `delivery_id` ثابت نگه دارید، provider idempotency را در صورت پشتیبانی به کار ببرید، delivery ledger داشته باشید و duplicate را در مصرف‌کننده حذف کنید. متن اعلان باید order/payment reference یکتا داشته باشد تا پشتیبانی بتواند تکرار را تشخیص دهد. ادعای exactly-once end-to-end نکنید مگر provider آن را تضمین کند.
- **معیار بستن:** fault injection بین network send و DB commit، دو worker، timeout و retry؛ پیام شاید دوباره ارسال شود اما اثر مالی/دامنه‌ای نباید دو بار اعمال شود.

### PRE-009 — محدودیت منابع OCR و تصاویر فشرده
- **شدت: متوسط**
- **وضعیت: سقف ابعاد/پیکسل/فریم در شاخه اصلاح شد؛ محدودیت حافظهٔ per-process و آزمون محیط واقعی باز است**
- **شواهد:** پیش از این فقط سقف ۵ MiB برای فایل آپلودی و timeout برای Tesseract/vision اعمال می‌شد؛ ابعاد raster پیش از decode بررسی نمی‌شد.
- **اصلاح انجام‌شده:** `receipt_ocr.image_ocr_safety` بدون decode کردن raster، header فرمت‌های PNG/JPEG/WebP را parse می‌کند؛ side را به ۸۱۹۲ پیکسل، کل تصویر را به ۱۳ مگاپیکسل محدود و APNG/animated WebP را رد می‌کند. فایل خراب/بزرگ همچنان ذخیره و برای بررسی انسانی قابل دسترسی است؛ فقط OCR آن skip می‌شود و budget پولی vision مصرف نمی‌شود. Outbox قبل از اعمال نتیجه، شناسهٔ فایل رسید را دوباره زیر قفل بررسی می‌کند تا event قدیمی وضعیت فایل جدید را بازنویسی نکند.
- **اثر باقی‌مانده:** این pixel budget جایگزین محدودیت حافظهٔ جداگانه برای subprocess نیست. Container memory limit و semaphore فعلی guardهای مکمل‌اند؛ اما تعداد processهای worker/کانتینر و مصرف واقعی حافظه باید در staging سنجیده شود.
- **معیار بستن:** تست headerهای PNG/JPEG/WebP، ابعاد افراطی، APNG و animated WebP، header ناقص و اثبات skip شدن OCR/عدم مصرف بودجه؛ سپس fault/load test روی container واقعی و مشاهدهٔ memory peak و queue lag.

### PRE-010 — نسخهٔ API و نسخهٔ package یک منبع واحد ندارند
- **شدت: متوسط**
- **وضعیت: تأییدشده از سورس**
- **شواهد:** `apps/api/pyproject.toml` مقدار package version را `0.1.0` تعیین می‌کند، در حالی که `apps/api/melorin/app.py` مقدار FastAPI/OpenAPI version را `1.0.0` قرار داده است.
- **اثر:** گزارش خطا، client generation، release tag، telemetry و تشخیص نسخهٔ deployشده ممکن است دربارهٔ یک build نسخه‌های متفاوت نمایش دهند. برای نسخهٔ عمومی، این ابهام در bug report و compatibility مهم می‌شود.
- **اقدام لازم:** یک منبع canonical version انتخاب شود (مثلاً package metadata یا build-time environment). `app.version`، package version، image label، changelog و release tag باید از همان مقدار بیایند. یک CI guard ناسازگاری را رد کند.
- **معیار بستن:** تست واحد برابری نسخه‌ها و انتشار tag با همان version.

### PRE-011 — اسکریپت نصب README به شاخهٔ mutable main وابسته است
- **شدت: بالا برای نصب عمومی**
- **وضعیت: در شاخه اصلاح شد (workflow انتشار + checksum + README)؛ tag واقعی و تست نصب روی VM هنوز باز است**
- **شواهد:** دستور نصب در هر دو README از `raw.githubusercontent.com/.../main/get.sh` دریافت و بلافاصله اجرا می‌شود.
- **اثر:** نسخهٔ نصب‌شده قابل تکرار نیست؛ محتوای installer با هر commit روی main تغییر می‌کند، حتی اگر release مستقلی منتشر نشده باشد. کاربر نمی‌تواند بگوید دقیقاً کدام release را نصب کرده و checksum یا signature ثابت برای فایل ندارد.
- **اقدام لازم:** بعد از انتخاب versioning، installer باید از tag immutable یا Release asset نسخه‌دار دریافت شود. checksum و ترجیحاً signature/provenance برای اسکریپت و imageها منتشر شود. `latest` می‌تواند alias باشد، اما باید به یک release tag مشخص اشاره کند. اجرای `curl | bash` در نهایت یک اعتماد پرقدرت به زنجیرهٔ توزیع است؛ دست‌کم ابتدا دانلود، بررسی checksum/signature و سپس اجرا در مستندات توصیه شود.
- **معیار بستن:** نصب تازه از release tag روی VM disposable، تأیید checksum و ثبت version دقیق در `doctor`/diagnostics.

### PRE-012 — نبود کانال رسمی گزارش آسیب‌پذیری
- **شدت: متوسط برای انتشار عمومی**
- **وضعیت: در شاخهٔ `release/prelaunch-hardening` اصلاح شد؛ در main تا زمان ادغام باز می‌ماند**
- **شواهد:** در snapshot اولیه `SECURITY.md` در ریشهٔ مخزن وجود نداشت. این شاخه در commit `5cbc4d6` یک policy خصوصی گزارش آسیب‌پذیری اضافه می‌کند؛ فایل issue template یا policy جداگانهٔ disclosure هنوز تعریف نشده است.
- **اثر:** پژوهشگر امنیتی نمی‌داند چگونه آسیب‌پذیری را خصوصی گزارش کند؛ ممکن است پیش از patch، جزئیات exploit را عمومی کند. برای محصول شامل پرداخت، حساب کاربر، اطلاعات receipt و کنترل پنل remote، نبود مسیر افشای مسئولانه مناسب نیست.
- **اقدام لازم:** `SECURITY.md` با نسخه‌های تحت پشتیبانی، مسیر private reporting، زمان پاسخ اولیه، دامنهٔ مجاز تست و موارد خارج از scope افزوده شود. GitHub private vulnerability reporting در تنظیمات مخزن فعال شود، در صورت پشتیبانی plan/repository.
- **معیار بستن:** دستورالعمل قابل‌استفاده و یک مسیر خصوصی واقعی که مالک/مسئول آن مشخص باشد.

### PRE-013 — release matrix و اسناد جاری باید با وضعیت بعد از ممیزی نوامبر sync شوند
- **شدت: متوسط**
- **وضعیت: تأییدشده در سطح تاریخ مستندات**
- **شواهد:** اسناد مرجع معماری، امنیت، عملیات، کیفیت و roadmap در بالای فایل آخرین بازبینی 2026-11-16 را نشان می‌دهند؛ گزارش نهایی audit با تاریخ 2026-11-26 یافته‌ها و استثناهای جدیدتری دارد.
- **اثر:** مدیر release ممکن است به اعداد/وضعیت قدیمی اتکا کند یا تفاوت بین تست CI، تست Compose روی ماشین آزمایشی، sandbox واقعی و production evidence را اشتباه بفهمد.
- **اقدام لازم:** matrix انتشار فقط براساس evidence timestamped به‌روز شود. برای هر ردیف، commit SHA، محیط، نوع وابستگی واقعی/mock، نتیجه و لینک artifact درج شود. «کد پیاده‌سازی شده»، «تست mock»، «integration واقعی»، «staging»، «production» نباید یک status مشترک داشته باشند.
- **معیار بستن:** یک release review که هر سلول سبز را با artifact یا log قابل‌ردیابی پشتیبانی کند.

### PRE-014 — ریسک Dependabot و به‌روزرسانی زنجیرهٔ تأمین
- **شدت: متوسط**
- **وضعیت: ثبت‌شده در گزارش نهایی**
- **شواهد:** گزارش 2026-11-26 حدود 30 PR باز Dependabot، از جمله major upgradeهای ESLint، SQLAlchemy، Node، Python image و GitHub Actions را نیازمند بررسی سازگاری ثبت می‌کند.
- **اثر:** merge کورکورانه می‌تواند behavior/runtime و lockfileها را تغییر دهد؛ از طرف دیگر، عقب انداختن به‌روزرسانی امنیتی نیز ریسک دارد.
- **اقدام لازم:** PRهای security patch از major upgrade جدا شوند؛ هر major upgrade با compatibility matrix، build، PostgreSQL lane، migration و E2E بررسی شود. actionها باید SHA-pinned باقی بمانند و imageهای پایه با digest pin شوند.
- **معیار بستن:** صفر PR امنیتی critical/high بدون triage؛ major upgradeها یا ادغام با CI سبز یا دارای تصمیم ثبت‌شدهٔ defer.

## 5. معماری هدف پیشنهادی

این طراحی تغییر جهت معماری نیست؛ تکمیل و formalize کردن معماری موجود است.

```text
Web Store / Admin / Telegram Bots / Reseller API
                    |
              Typed API Client
                    |
          FastAPI Composition Root
                    |
      AuthN + AuthZ + StoreScope + UoW
                    |
       Application Use Cases (Modules)
          |         |          |
        Domain   Ports      Outbox Events
          |         |          |
   PostgreSQL     Adapters     Worker
   Ledger/State   |             |
   Migrations   Providers    Retry/Reconcile
          |        |             |
          +--------+-------------+
                   |
        External systems (payment, VPN panels,
           Telegram, SMTP, S3, OCR, webhooks)

Redis: bounded cache / rate limit / ephemeral lease only
PostgreSQL: source of truth for money, orders, idempotency,
            durable operation state, audit and outbox
```

### 5.1 قرارداد هر ماژول

هر ماژول باید حداقل این عناصر را داشته باشد:
1. مدل‌ها و invariantهای مالک همان ماژول.
2. command/query یا service API عمومی با ورودی/خروجی مشخص.
3. authorization و tenant scope در مرز use case، نه صرفاً router/UI.
4. transaction ownership روشن: چه کسی commit می‌کند و کجا.
5. eventهای versioned و outbox transactional برای اثرهای بین‌ماژولی.
6. تست‌های unit، PostgreSQL integration/concurrency و قرارداد API/adapter متناسب با ریسک.

ماژول‌های دیگر نباید به private helperها یا ORM مدل‌های داخلی یکدیگر وابسته شوند. اگر import-linter فقط ترتیب لایه‌ها را کنترل می‌کند، در قدم بعد قراردادهای public API و ممنوعیت query مستقیم روی جدول مالک ماژول دیگر را نیز با guard/architecture test enforce کنید.

### 5.2 سیاست consistency و تراکنش

- PostgreSQL تنها منبع حقیقت مالی و وضعیت durable باشد.
- هیچ network call در transaction طولانی یا در حالی که row lock نگه داشته شده انجام نشود.
- flow بیرونی به شکل prepare → call → persist result → reconcile پیاده شود؛ نتیجهٔ نامعلوم یک state مستقل است، نه شکست ساده.
- تمام commandهای اثرگذار مالی idempotency key و request fingerprint داشته باشند.
- تمام reversalها به posting اصلی reference دهند و reversal دوم با کلید دیگر نیز نتواند effect تکراری ایجاد کند.
- outbox ارسال at-least-once دارد؛ consumerها dedupe و state transition شرطی داشته باشند.
- Redis lease باید owner token و fencing token داشته باشد؛ durable state در DB نگهداری شود.

### 5.3 API و نسخه‌بندی

- OpenAPI تولیدشده مرجع قرارداد باشد؛ فایل تولیدشده دستی تغییر نکند.
- هر تغییر breaking در API با version/compatibility policy روشن، client generation و integration tests همراه باشد.
- `Idempotency-Key` semantics، error envelope، pagination، auth scope، rate limit و retry policy در سند API مشخص باشد.
- یک `MELORIN_VERSION` یا package metadata canonical داشته باشید و version آن در API، CLI، UI diagnostics، image labels و logs یکسان باشد.

### 5.4 کنترل عملیات و observability

برای هر request/job، `correlation_id`، `operation_id` و در جریان مالی `payment_id/order_id` قابل ردگیری باشد. معیارهای اصلی:
- payment pending age و failure reason؛
- reconciliation mismatch count؛
- order/provisioning stuck age؛
- outbox backlog age و retry count؛
- worker heartbeat جدا از backlog progress؛
- Redis lease loss و provider timeout؛
- backup age، آخرین restore verification و فضای دیسک؛
- API latency/error rate و DB pool saturation.

Alert باید owner، runbook، severity و recovery notification داشته باشد. Health endpoint صرفاً process liveness نباشد؛ readiness و dependency health از هم جدا بمانند.

## 6. اولویت‌بندی برنامهٔ اجرایی

### P0 — پیش از اعلام اولین release عمومی

1. **LICENSE (عمداً به تعویق افتاده):** مالک فعلاً تصمیم‌گیری را نخواسته و هیچ فایل مجوزی اضافه نشده است. hardening فنی ادامه می‌یابد؛ پیش از توزیع عمومی سورس باید تصمیم گرفته و attribution وابستگی‌ها بررسی شود.
2. **CI gate:** تأیید موفقیت job aggregate `quality` در این شاخه و تأیید required بودن همان context در main.
3. **نسخه‌بندی:** یکسان‌سازی package/API/image/tag version و تعریف SemVer/change policy.
4. **نصب reproducible:** installer از tag/Release immutable با checksum و نسخهٔ مشخص.
5. **SECURITY.md:** مسیر private vulnerability reporting و owner.
6. **Evidence matrix:** تازه‌سازی release matrix با SHA و artifact؛ هیچ mock-test به‌عنوان provider verification ثبت نشود.

### P1 — پیش از فعال کردن پول و مشتری واقعی

1. Zarinpal sandbox: request, callback, inquiry, duplicate, late callback, refund, mismatch.
2. Sanaei و PasarGuard sandbox: provisioning roundtrip، تمدید، suspend/resume، revoke، failure/retry و reconcile.
3. Telegram: getMe، long polling/webhook policy، ارسال/دریافت، rate limits، bot token rotation.
4. S3/off-site backup: encrypted upload، checksum، download، decrypt و restore در instance جدید.
5. Ledger reconciliation و DB CHECK/FK/trigger tests روی PostgreSQL واقعی.
6. upstream-bot durable state و Redis failure/restart tests.
7. OCR pixel/memory isolation.
8. deploy staging، smoke، backup، migration، rollback و alert delivery.

### P2 — سخت‌سازی و کیفیت پس از انتشار اولیه

1. جداسازی queue/concurrency pool برای outbox، webhook، OCR و provisioning تا کندی یک provider کل worker را اشغال نکند.
2. contract testهای provider نسخه‌دار و fixtureهای sanitized.
3. تست load واقعی برای مسیرهای پرترافیک، نه صرفاً health endpoint.
4. chaos/failure injection برای PostgreSQL failover، Redis flush، provider timeout، worker termination، disk full و backup restore.
5. branch hygiene و triage شاخه‌ها/PRهای باقی‌مانده.
6. runbook پشتیبانی، privacy/terms و SLA متناسب با بازار هدف.

## 7. تصمیم‌هایی که نباید بدون دلیل بگیریم

- **Microservices:** فعلاً نه. تا وقتی نیاز سازمانی/مقیاس مستقل/مالکیت تیمی/نیاز availability جدا اثبات نشده، هزینهٔ آن بیشتر از فایده است.
- **تعویض PostgreSQL یا Redis:** لازم نیست. PostgreSQL برای state و ledger و Redis برای coordination انتخاب معقولی است؛ باید مرز دوام آنها enforce شود.
- **بازنویسی همهٔ frontendها:** شواهد موجود چنین نیازی را نشان نمی‌دهد. ابتدا API contract و تست browser را در gate اجباری کنید.
- **بازنویسی baseline migration:** چون هنوز release نشده، اصلاح baseline ممکن است؛ اما بعد از اولین دیتابیس واقعی/پایدار، baseline باید immutable تلقی شود و فقط migrationهای forward جدید ساخته شوند.
- **ادعای exactly-once برای تمام integrationها:** از نظر distributed systems قابل تضمین عمومی نیست. به‌جای آن at-least-once + deduplication + reconciliation را طراحی کنید.

## 8. تغییرات اعمال‌شده در این شاخه

| Commit | فایل | تغییر | دلیل |
|---|---|---|---|
| `5cbc4d6` | `SECURITY.md` | دستورالعمل گزارش خصوصی آسیب‌پذیری، scope و disclosure اضافه شد | رفع شکاف افشای مسئولانه؛ بدون افشای عمومی exploit |
|---|---|---|---|
| `f8c95e1` | `.github/workflows/ci.yml` | job اصلی `quality` به `quality-suite` تغییر نام یافت؛ job نهایی ثابت `quality` سه lane را aggregate می‌کند | حفظ check context قدیمی و الزام موفقیت PostgreSQL و browser E2E |
| `30e069d` | `scripts/check_quality_config.py` | guard برای الزام ساختار aggregate اضافه شد | جلوگیری از regression در policy |
| `e7ef0b8` | `scripts/check_quality_config.py` | الگوی تطبیق guard اصلاح شد تا خطوط YAML را جداگانه assert کند | حذف false failure ناشی از تطبیق newline literal |

**وضعیت تست این commitها:** workflow جدید پس از push اجرا شده است؛ هنگام نگارش snapshot، runها در حالت `in_progress` بودند. تا پایان CI نباید این تغییر را «تأییدشده» اعلام کرد. لینک runهای ثبت‌شده:
- [CI run برای aggregate gate](https://github.com/archerhabibi/melorin-py/actions/runs/46286185823)
- [CI run قبلی روی commit اولیهٔ شاخه](https://github.com/archerhabibi/melorin-py/actions/runs/46285915400)

## 9. منابع داخل مخزن

- `docs/05-SYSTEM-ARCHITECTURE.md` — مرزبندی معماری
- `docs/06-ARCHITECTURE-DECISIONS.md` — ADRها و تصمیم‌های قبلی
- `docs/12-SECURITY-AUTHORIZATION.md` — مدل امنیت و مجوزها
- `docs/18-OPERATIONS-DEPLOYMENT-DR.md` — استقرار، backup و DR
- `docs/19-DATABASE-MIGRATIONS.md` — baseline و سیاست migration
- `docs/20-TESTING-QUALITY-RELEASE.md` — release evidence matrix
- `docs/21-ROADMAP-TECHNICAL-DEBT.md` — بدهی فنی
- `audit/FINAL-REPORT.md` — نتیجهٔ برنامهٔ ممیزی قبلی در 2026-11-26
- `audit/AUDIT-TRACKER.md` و `audit/BUG-REGISTRY.md` — موارد بسته‌شده و دامنه‌های باز

---

## جمع‌بندی نهایی

ملورین از نظر معماری پایه در نقطهٔ مناسبی قرار دارد و شروع یک بازنویسی کلان در این مرحله توجیه فنی ندارد. ریسک اصلی، پیچیدگی و سطح اتصال پروژه در برابر شواهد ناکافی محیط واقعی است: پرداخت، پنل VPN، Telegram، backup off-site و deploy. سه مورد انتشار عمومی نیز باید بسته شوند: مجوز قانونی، مسیر گزارش امنیتی و نسخه/installer قابل‌تکرار.

**توصیهٔ من: تا زمانی که P0 تکمیل و P1 برای هر قابلیت فعال‌شونده اثبات نشده، انتشار production انجام نشود.** قابلیت‌هایی که شواهد ندارند می‌توانند با feature flag خاموش بمانند؛ اما پول واقعی، provisioning واقعی و نصب عمومی نباید صرفاً بر اساس سبز بودن تست‌های mock فعال شوند.
