// The admin password rules as the help words them, kept in one place: the server applies the same policy when an invited admin
// chooses the first password and when a signed-in admin changes it (apps/api/melorin/domain/password_policy.py, rules checked in
// this order), so «حساب من» and the invitation guide must not each carry their own copy that can drift apart.
export const PASSWORD_RULES_HEAD = ['قاعده', 'یعنی چه'];

/** The rules both screens share. «حساب من» adds one of its own: the new password must differ from the current one. */
export const PASSWORD_RULES_ROWS: string[][] = [
  ['طول', 'دست‌کم ۱۲ و حداکثر ۱۲۸ نویسه.'],
  ['تکراری نباشد', 'فقط تکرار یک یا دو نویسه مجاز نیست؛ مثل `aaaaaaaaaaaa` یا `121212121212`.'],
  [
    'ایمیل در آن نباشد',
    'اگر بخش قبل از @ ایمیل‌تان دست‌کم ۴ نویسه است، رمز نباید آن را (با هر حرف‌بزرگ و کوچکی) داشته باشد.',
  ],
  ['رایج نباشد', 'رمزهای بسیار رایج (مثل `password1234`) پذیرفته نمی‌شوند.'],
  ['ترکیب', 'دست‌کم سه نوع از این چهار نوع: حرف کوچک، حرف بزرگ، عدد، نماد.'],
];
